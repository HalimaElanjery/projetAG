"""Compare les rerankers sur les mêmes candidats du test humain tenu à l’écart."""
from pathlib import Path

from l2_embeddings import encode
from l2_retrieval import metrics
from l2_stage_io import report
from prepare_l2_dataset import read_jsonl, validate_reviewed


def evaluate(path, adapted, out):
    rows = validate_reviewed(read_jsonl(path), minimum=800)
    if any(r.get("annotation_origin") != "human_validated" for r in rows):
        raise ValueError("Origine humaine explicite requise.")
    test = [r for r in rows if r["split"] == "test"]
    if not test:
        raise ValueError("Ensemble de test absent.")
    pairs = [[r["question"], c["text"]] for r in test for c in r["candidates"]]
    initial, initial_time = encode({"mode": "rerank", "pairs": pairs})
    tuned, tuned_time = encode({"mode": "rerank", "pairs": pairs, "adapted": str(adapted)})
    result, offset = [], 0
    for r in test:
        candidates = r["candidates"]
        keys = [(c["document"], c["page"]) for c in candidates]
        relevant = {tuple(k) for k in r["expected_passages"]}
        n = len(keys)
        ranks = {"candidate_order": keys}
        for name, scores in (("initial", initial), ("adapted", tuned)):
            ranks[name] = [keys[i] for i in sorted(range(n), key=lambda i: -scores[offset+i])]
        result.append({"id": r["id"], "metrics": {name: metrics(rank, relevant)
                                                  for name, rank in ranks.items()}})
        offset += n
    summary = {name: {metric: sum(r["metrics"][name][metric] for r in result)/len(result)
                      for metric in ("precision5", "recall5", "ndcg5", "mrr10")}
               for name in ("candidate_order", "initial", "adapted")}
    data = {"n": len(result), "summary": summary, "rows": result,
            "measurements": {"initial": initial_time, "adapted": tuned_time},
            "baseline": "Ordre fourni des candidats, pas un classement de recherche mesuré."}
    report(Path(out) / "evaluation_adaptee", "Comparaison sur le test indépendant", data)
    return data
