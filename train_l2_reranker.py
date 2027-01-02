"""Adapte localement le cross-encoder sur des annotations L2 relues."""
import argparse
import hashlib
import json
import math
import random
from pathlib import Path

from prepare_l2_dataset import read_jsonl, validate_reviewed
from model_paths import local_model


def pairs_for(rows, split):
    """Les notes graduées deviennent des cibles souples 0, 0,5 et 1."""
    return [(r["question"], c["text"], c["relevance_grade"] / 2
             if "relevance_grade" in c else float(c["relevance"]))
            for r in rows if r["split"] == split for c in r["candidates"]]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", required=True)
    p.add_argument("--base", default="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
    p.add_argument("--output", required=True, help="Nouveau dossier de modèle local")
    p.add_argument("--epochs", type=int, default=1)
    p.add_argument("--batch-size", type=int, default=2)
    p.add_argument("--max-length", type=int, default=256)
    p.add_argument("--lr", type=float, default=2e-5)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    if min(args.epochs, args.batch_size, args.max_length) < 1 or args.lr <= 0:
        p.error("Paramètres d'entraînement invalides.")
    try:
        rows = validate_reviewed(read_jsonl(args.data), minimum=800)
    except ValueError as exc:
        p.error(str(exc))
    if len(rows) > 1500:
        p.error("Le jeu validé dépasse 1 500 questions.")
    train, validation, test = (pairs_for(rows, s) for s in ("train", "validation", "test"))
    if not all((train, validation, test)):
        p.error("Les trois splits doivent être renseignés.")
    output = Path(args.output)
    if output.exists():
        p.error("Le dossier de sortie existe déjà. Choisir une nouvelle version.")

    import torch
    from torch.utils.data import DataLoader
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    tokenizer = AutoTokenizer.from_pretrained(local_model(args.base), local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(local_model(args.base), local_files_only=True)
    if model.config.num_labels not in (1, 2):
        p.error("Le reranker doit produire un ou deux logits.")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
    loss_fn = torch.nn.BCEWithLogitsLoss()

    def collate(batch):
        q, text, labels = zip(*batch)
        tokens = tokenizer(list(q), list(text), padding=True, truncation=True,
                           max_length=args.max_length, return_tensors="pt")
        return tokens, torch.tensor(labels, dtype=torch.float32)

    def epoch(loader, training):
        model.train(training)
        total, count = 0.0, 0
        with torch.set_grad_enabled(training):
            for tokens, labels in loader:
                tokens = {k: v.to(device) for k, v in tokens.items()}
                labels = labels.to(device)
                logits = model(**tokens).logits
                scores = logits[:, 0] if logits.shape[-1] == 1 else logits[:, 1] - logits[:, 0]
                loss = loss_fn(scores, labels)
                if training:
                    optimizer.zero_grad()
                    loss.backward()
                    torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                    optimizer.step()
                total += loss.item() * len(labels)
                count += len(labels)
        return total / count

    generator = torch.Generator().manual_seed(args.seed)
    train_loader = DataLoader(train, batch_size=args.batch_size, shuffle=True,
                              generator=generator, collate_fn=collate)
    val_loader = DataLoader(validation, batch_size=args.batch_size, collate_fn=collate)
    output.mkdir(parents=True, exist_ok=False)
    best, history = float("inf"), []
    for i in range(args.epochs):
        train_loss = epoch(train_loader, True)
        val_loss = epoch(val_loader, False)
        if not math.isfinite(train_loss) or not math.isfinite(val_loss):
            raise ValueError("Perte non finie. Entraînement interrompu.")
        history.append({"epoch": i + 1, "train_loss": train_loss, "validation_loss": val_loss})
        print(history[-1], flush=True)
        if val_loss < best:
            best = val_loss
            model.save_pretrained(output)
            tokenizer.save_pretrained(output)
    metadata = {**vars(args), "device": str(device), "history": history,
                "dataset_sha256": hashlib.sha256(Path(args.data).read_bytes()).hexdigest(),
                "question_counts": {s: sum(r["split"] == s for r in rows)
                                    for s in ("train", "validation", "test")},
                "test_used_for_training": False, "torch_version": torch.__version__}
    (output / "training_run.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
