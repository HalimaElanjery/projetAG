"""Évalue la récupération sur les pages des documents de test synthétiques."""
import json
import argparse
from pathlib import Path

from l1_search import lexical, measure
from l2_embeddings import encode
from l2_retrieval import cosine
from l2_stage_io import ROOT, confined, file_hash, put_json
from multimodal_search import fuse_ranked
from types import SimpleNamespace


def main():
    import pymupdf
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default=str(ROOT / "experiments/dataset_grounded_01"))
    parser.add_argument("--out", default=str(ROOT / "experiments/evaluation_grounded_01.json"))
    args = parser.parse_args()
    folder = confined(ROOT, args.dataset)
    output = confined(ROOT, args.out)
    rows = [json.loads(s) for s in (folder / "exercises.jsonl").read_text(encoding="utf-8").splitlines()]
    test = [r for r in rows if r["split"] == "test"][:20]
    if not test:
        raise ValueError("Ensemble de test vide.")
    paths = list(Path("data/docs").glob("*.pdf")) + list(ROOT.rglob("*.pdf"))
    needed = {r["document_sha256"] for r in test}
    sources = {}
    for path in paths:
        sha = file_hash(path)
        if sha in needed:
            sources[sha] = path
    if set(sources) != needed:
        raise ValueError("Source manquante.")
    pages = {}
    for sha, path in sources.items():
        with pymupdf.open(path) as pdf:
            for i, page in enumerate(pdf, 1):
                text = page.get_text().strip()
                if text:
                    pages[(sha, i)] = text
    keys = sorted(pages)
    questions = [r["question"] for r in test]
    texts = [pages[k] for k in keys]
    vectors, timing = encode({"mode": "bge", "texts": texts + questions})
    nodes = [SimpleNamespace(node_id=str(i), metadata={}) for i in range(len(keys))]
    ranked_rows, pairs = [], []
    for i, r in enumerate(test):
        lex = lexical(questions[i], texts)
        vec = [cosine(vectors[j], vectors[len(texts)+i]) for j in range(len(texts))]
        def rank(scores):
            return sorted(zip(nodes, scores), key=lambda x: (-x[1], x[0].node_id))
        fused = fuse_ranked([rank(lex), rank(vec)], limit=10)
        order = [int(n.node_id) for n, _ in fused]
        ranked_rows.append((r, order))
        pairs.extend([questions[i], texts[j]] for j in order)
    initial, ti = encode({"mode": "rerank", "pairs": pairs})
    adapted, ta = encode({"mode": "rerank", "pairs": pairs, "adapted": str(ROOT / "experiments/reranker_auto_01")})
    if len(initial) != len(pairs) or len(adapted) != len(pairs):
        raise ValueError("Scores incomplets.")
    results, offset = [], 0
    for r, order in ranked_rows:
        target = {(r["document_sha256"], r["page"])}
        metrics = {"rrf": measure([keys[j] for j in order], target)}
        for name, scores in (("initial", initial), ("adapte", adapted)):
            idx = sorted(range(len(order)), key=lambda j: (-scores[offset+j], j))
            metrics[name] = measure([keys[order[j]] for j in idx], target)
        offset += len(order)
        results.append({"id": r["id"], "metrics": metrics})
    summary = {mode: {m: sum(r["metrics"][mode][m] for r in results)/len(results)
                      for m in ("ndcg5", "mrr10")} for mode in ("rrf", "initial", "adapte")}
    result = {"n": len(results), "pages": len(keys), "summary": summary, "rows": results,
              "timings": {"bge": timing, "initial": ti, "adapte": ta},
              "limit": "Exercices extractifs automatiques, une seule page cible ; recherche lexicale et BGE, sans CLIP. Pas une validation métier."}
    put_json(output, result)
    print(summary)


if __name__ == "__main__":
    main()
