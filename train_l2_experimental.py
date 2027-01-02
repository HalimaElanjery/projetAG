"""Essai CPU sur pseudo-labels, sans validation indépendante ni promotion en production."""
import argparse
import hashlib
import json
import os
import random
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="staging_l2/review_800/auto_labels/labels_experimentaux.jsonl")
    parser.add_argument("--out", default="staging_l2/experiments/reranker_auto_01")
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false",
                      OMP_NUM_THREADS="2", MKL_NUM_THREADS="2")
    from l2_stage_io import ROOT, confined
    from model_paths import local_model
    source = Path(args.data).read_bytes()
    rows = [json.loads(line) for line in source.decode("utf-8-sig").splitlines() if line.strip()]
    pairs = [(r["question"], r["text"], r["automatic_relevance"]) for r in rows
             if r.get("status") == "experimental" and r.get("annotation_origin") == "automatic_rule"
             and type(r.get("automatic_relevance")) is int and r["automatic_relevance"] in (0, 1)]
    if len(set((q, t) for q, t, _ in pairs)) != len(pairs) or {y for _, _, y in pairs} != {0, 1}:
        raise ValueError("Paires uniques et deux classes requises.")
    out = confined(ROOT / "experiments", args.out)
    if out.exists():
        raise FileExistsError("Choisir un nouveau dossier de sortie.")
    model_path = local_model("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
    if not Path(model_path).is_dir():
        raise FileNotFoundError("Snapshot local du reranker absent.")
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    random.seed(42)
    torch.manual_seed(42)
    torch.set_num_threads(2)
    tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(model_path, local_files_only=True).to("cpu")
    if model.config.num_labels not in (1, 2):
        raise ValueError("Nombre de logits non pris en charge.")
    # Adaptation de la tête uniquement pour tenir en mémoire sur CPU.
    if not hasattr(model, "classifier"):
        raise ValueError("Tête de classification introuvable.")
    for parameter in model.parameters():
        parameter.requires_grad_(False)
    for parameter in model.classifier.parameters():
        parameter.requires_grad_(True)
    trainable = list(model.classifier.parameters())
    optimizer = torch.optim.AdamW(trainable, lr=2e-5)
    positives = sum(y for _, _, y in pairs)
    loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor((len(pairs)-positives)/positives))
    random.shuffle(pairs)
    model.eval()
    model.classifier.train()
    total = 0.0
    for i in range(0, len(pairs), 2):
        batch = pairs[i:i+2]
        q, t, labels = zip(*batch)
        tokens = tokenizer(list(q), list(t), padding=True, truncation=True, max_length=192, return_tensors="pt")
        logits = model(**tokens).logits
        scores = logits[:, 0] if logits.shape[-1] == 1 else logits[:, 1] - logits[:, 0]
        loss = loss_fn(scores, torch.tensor(labels, dtype=torch.float32))
        if not torch.isfinite(loss):
            raise ValueError("Perte non finie, entraînement interrompu.")
        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(trainable, 1.0)
        optimizer.step()
        total += loss.item() * len(batch)
        print(f"{min(i+2, len(pairs))}/{len(pairs)}", flush=True)
    out.mkdir(parents=True, exist_ok=False)
    model.save_pretrained(out)
    tokenizer.save_pretrained(out)
    result = {"status": "experimental_trained", "pairs": len(pairs), "positives": positives,
              "negatives": len(pairs)-positives, "epochs": 1, "seed": 42, "device": "cpu",
              "method": "classifier_head_only", "trainable_parameters": sum(p.numel() for p in trainable),
              "weighted_train_loss": total/len(pairs), "dataset_sha256": hashlib.sha256(source).hexdigest(),
              "independent_evaluation": False, "production_activated": False,
              "limit": "Pseudo-labels automatiques et corpus réduit ; aucune preuve de généralisation."}
    (out / "experiment.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
