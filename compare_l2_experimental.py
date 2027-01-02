"""Compare trois classements sur le manuel de développement déjà consulté."""
import hashlib
from pathlib import Path

from l1_search import measure
from l2_embeddings import encode
from l2_stage_io import ROOT, put_json, read_json


def main():
    import pymupdf
    prior = read_json(ROOT / "runs/holdout_02/holdout.json")
    digest = prior["document_sha256"]
    pdf = next(p for p in ROOT.rglob("*.pdf") if p.name.startswith(digest))
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != digest:
        raise ValueError("Empreinte du manuel incorrecte.")
    with pymupdf.open(pdf) as doc:
        pages = {i+1: page.get_text() for i, page in enumerate(doc)}
    rows, pairs = [], []
    for row in prior["rows"]:
        ranking = row["rankings"]["hybrid"]
        if any(name != row["source"] or page not in pages for name, page in ranking):
            raise ValueError("Référence de classement invalide.")
        rows.append((row, ranking))
        pairs.extend([row["question"], pages[page]] for _, page in ranking)
    initial, ti = encode({"mode": "rerank", "pairs": pairs})
    adapted, ta = encode({"mode": "rerank", "pairs": pairs,
                          "adapted": str(ROOT / "experiments/reranker_auto_01")})
    if len(initial) != len(pairs) or len(adapted) != len(pairs):
        raise ValueError("Nombre de scores inattendu.")
    results, offset = [], 0
    for row, ranking in rows:
        n = len(ranking)
        expected = {(row["source"], row["page"])}
        base = [tuple(k) for k in ranking]
        metrics = {"sans_reranker": measure(base, expected)}
        for name, scores in (("initial", initial), ("adapte", adapted)):
            order = sorted(range(n), key=lambda j: (-scores[offset+j], j))
            metrics[name] = measure([base[j] for j in order], expected)
        results.append({"id": row["id"], "metrics": metrics})
        offset += n
    summary = {name: {m: sum(r["metrics"][name][m] for r in results)/len(results)
                      for m in ("ndcg5", "mrr10")} for name in ("sans_reranker", "initial", "adapte")}
    result = {"n": len(results), "summary": summary, "rows": results, "document_sha256": digest,
              "timings": {"initial": ti, "adapte": ta},
              "limit": "Manuel de développement déjà utilisé pour ajuster le vocabulaire ; références non validées par un technicien. Top 10 hybride conservé."}
    put_json(ROOT / "experiments/comparaison_reranker_01.json", result)
    print(summary)


if __name__ == "__main__":
    main()
