"""Comparaison locale lexical/BGE/RRF/reranker sur le corpus de staging."""
import argparse
from collections import Counter
import math
from pathlib import Path
from types import SimpleNamespace

from eval_l2_comparison import precision_at, recall_at, graded_ndcg_at
from l2_annotations import tokens
from l2_embeddings import encode, check_vector
from l2_retrieval import cosine
from l2_stage_io import put_json, read_json, report
from multimodal_search import fuse_ranked
from prepare_l2_dataset import read_jsonl
from roles import ROLES


def lexical(query, texts):
    q = tokens(query)
    bags = [Counter(tokens(t)) for t in texts]
    n = len(bags)
    avg = sum(sum(b.values()) for b in bags) / n if n else 1
    scores = []
    for bag in bags:
        score = 0.0
        for term in q:
            df = sum(term in b for b in bags)
            tf = bag[term]
            if tf:
                score += math.log(1 + (n - df + .5) / (df + .5)) * tf * 2.2 / (
                    tf + 1.2 * (.25 + .75 * sum(bag.values()) / (avg or 1)))
        scores.append(score)
    return scores


def measure(ranking, expected):
    return {"precision5": precision_at(ranking, expected), "recall5": recall_at(ranking, expected),
            "ndcg5": graded_ndcg_at(ranking, {k: 1 for k in expected}),
            "mrr10": next((1 / (i + 1) for i, k in enumerate(ranking[:10]) if k in expected), 0)}


def run(ingestion, dataset, out):
    corpus = read_json(ingestion)["chunks"]
    rows = read_jsonl(dataset)
    # Échantillon déterministe réparti sur les questions historiques.
    rows = rows[::max(1, len(rows) // 12)][:12]
    texts = [c["text"] for c in corpus] + [r["question"] for r in rows]
    vectors, timing = encode({"mode": "bge", "texts": texts})
    if len(vectors) != len(texts):
        raise ValueError("Nombre de vecteurs incorrect.")
    for v in vectors:
        check_vector(v, 1024)
    cv, qv = vectors[:len(corpus)], vectors[len(corpus):]
    out = Path(out)
    put_json(out / "vectors.json", {"model": "BAAI/bge-m3", "chunks": [
        {"id": c["id"], "vector": v} for c, v in zip(corpus, cv)], "questions": [
        {"id": r["id"], "vector": v} for r, v in zip(rows, qv)]})
    results, pending, pairs = [], [], []
    for row, query_vector in zip(rows, qv):
        role = ROLES.get(row.get("role"), 0)
        family = next((f for f in ("pompe", "compresseur") if f in row["question"].lower()), None)
        allowed = [(c, v) for c, v in zip(corpus, cv) if c["access"] in ROLES
                   and ROLES[c["access"]] <= role and (not family or c["family"] == family)]
        expected = {tuple(x) for x in row.get("source_annotation", {}).get("suggested_pages", [])}
        available = {(c["document"], c["page"]) for c, _ in allowed}
        if not expected or not expected.issubset(available):
            results.append({"id": row["id"], "status": "excluded", "reason": "référence hors filtre"})
            continue
        lex = lexical(row["question"], [c["text"] for c, _ in allowed])
        vec = [cosine(v, query_vector) for _, v in allowed]
        nodes = [SimpleNamespace(node_id=c["id"], metadata={}, record=c) for c, _ in allowed]
        def ranked(scores):
            return sorted(zip(nodes, scores), key=lambda p: (-p[1], p[0].node_id))
        lexical_rank = ranked(lex)
        vector_rank = ranked(vec)
        fused = fuse_ranked([lexical_rank, vector_rank], limit=12)
        rankings = {"lexical": lexical_rank, "vector": vector_rank, "hybrid": fused}
        entry = {"id": row["id"], "status": "measured", "metrics": {}, "citations": {}}
        results.append(entry)
        def pages(ranking):
            return list(dict.fromkeys((n.record["document"], n.record["page"]) for n, _ in ranking))
        for mode, ranking in rankings.items():
            keys = pages(ranking)
            entry["metrics"][mode] = measure(keys, expected)
            entry["citations"][mode] = keys[:5]
        pool = [n for n, _ in fused]
        pairs.extend([row["question"], n.record["text"]] for n in pool)
        pending.append((entry, pool, expected))
    scores, rt = encode({"mode": "rerank", "pairs": pairs}) if pairs else ([], None)
    offset = 0
    for entry, pool, expected in pending:
        local = scores[offset:offset + len(pool)]
        offset += len(pool)
        order = sorted(range(len(pool)), key=lambda i: (-local[i], i))
        keys = list(dict.fromkeys((pool[i].record["document"], pool[i].record["page"]) for i in order))
        entry["metrics"]["reranked"] = measure(keys, expected)
        entry["citations"]["reranked"] = keys[:5]
    summary = {mode: {metric: sum(r["metrics"][mode][metric] for r in results if r["status"] == "measured")
                     / len(pending) for metric in ("precision5", "recall5", "ndcg5", "mrr10")}
               for mode in ("lexical", "vector", "hybrid", "reranked")} if pending else {}
    result = {"status": "measured" if pending else "blocked", "n": len(pending),
              "summary": summary, "rows": results, "measurements": {"bge": timing, "reranker": rt},
              "limit": "Références historiques proposées, non validées indépendamment. Recherche de pages, "
                       "filtrage rôle et famille avant classement. Aucun appel à PostgreSQL."}
    report(out / "search", "Comparaison documentaire de staging", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ingestion", required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    run(a.ingestion, a.data, a.out)
