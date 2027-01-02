"""Génère des exercices extractifs traçables en staging, sans validation humaine fictive."""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from l2_stage_io import ROOT, confined, file_hash, put_bytes, put_json


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:20]


def exercises(document, page, text, sha):
    # Conserver des extraits contigus et leur position exacte dans la page extraite.
    for match in re.finditer(r"[^.!?\n]{35,240}(?:[.!?]|$)", text):
        sentence = match.group().strip()
        for token in re.finditer(r"\b\d+(?:[,.]\d+)?\s*(?:bar|kW|mm/s|hours|minutes|psi|kPa|°C)\b|\b[A-Za-zÀ-ÿ]{8,}\b", sentence, re.I):
            answer = token.group()
            if answer.casefold() in (sentence[:token.start()] + sentence[token.end():]).casefold():
                continue
            masked = sentence[:token.start()] + "[…]" + sentence[token.end():]
            question = "Quel terme ou quelle valeur manque dans cet extrait documentaire ? « " + masked + " »"
            yield {"id": digest(f"{sha}:{page}:{sentence}:{token.start()}"), "question": question,
                   "answer": answer, "evidence": sentence, "document": document, "page": page,
                   "document_sha256": sha, "origin": "automatic_extractive", "review_status": "unreviewed"}


def main():
    import pymupdf
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", default=str(ROOT / "experiments/dataset_grounded_01"))
    p.add_argument("--limit", type=int, default=800)
    args = p.parse_args()
    if args.limit < 1:
        p.error("Limite positive requise.")
    out = confined(ROOT, args.out)
    catalog = json.loads(Path("data/docs/catalog.json").read_text(encoding="utf-8-sig"))
    paths = [(Path("data/docs") / c["file"], c.get("access")) for c in catalog
             if c.get("access") in {"public", "technicien", "responsable"}]
    manifest = ROOT / "runs/auto_02/documents/documents.json"
    if manifest.exists():
        for d in json.loads(manifest.read_text(encoding="utf-8"))["documents"]:
            if d.get("status") == "staged" and d.get("sha256") and d.get("local_file"):
                path = confined(manifest.parent, manifest.parent / d["local_file"])
                if file_hash(path) == d["sha256"]:
                    paths.append((path, "staging_only"))
    buckets, seen_docs, seen_questions = {}, set(), set()
    for path, access in paths:
        sha = file_hash(path)
        if sha in seen_docs:
            continue
        seen_docs.add(sha)
        items = []
        with pymupdf.open(path) as pdf:
            for page, content in enumerate(pdf, 1):
                for item in exercises(path.name, page, content.get_text(), sha):
                    key = " ".join(item["question"].casefold().split())
                    if key not in seen_questions:
                        seen_questions.add(key)
                        items.append({**item, "access": access})
                        if len(items) >= args.limit * 2:
                            break
                    if len(items) >= args.limit * 2:
                        break
                if len(items) >= args.limit * 2:
                    break
        if items:
            buckets[sha] = items
    # Répartition des documents entiers, sans partage de pages entre ensembles.
    counts, splits = Counter(), {}
    total = sum(map(len, buckets.values()))
    for sha, items in sorted(buckets.items(), key=lambda x: (-len(x[1]), x[0])):
        split = max(("train", "validation", "test"),
                    key=lambda s: total * {"train": .7, "validation": .15, "test": .15}[s] - counts[s])
        splits[sha] = split
        counts[split] += len(items)
    # Entrelacer les documents avant de limiter la sortie.
    chosen = []
    for i in range(max((len(v) for v in buckets.values()), default=0)):
        for sha, items in sorted(buckets.items()):
            if i < len(items) and len(chosen) < args.limit:
                chosen.append({**items[i], "split": splits[sha]})
        if len(chosen) >= args.limit:
            break
    put_bytes(out / "exercises.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in chosen).encode())
    summary = {"count": len(chosen), "documents": len({r['document_sha256'] for r in chosen}),
               "splits": dict(Counter(r["split"] for r in chosen)), "human_validated": 0,
               "type": "extractive_synthetic", "limit": "Présence exacte de la réponse vérifiée par construction ; pertinence métier non validée."}
    put_json(out / "summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
