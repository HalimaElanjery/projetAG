"""Évaluation multimodale sur le seul index vectoriel de staging."""
import argparse
import math
from types import SimpleNamespace
import time
from pathlib import Path

from eval_l2_comparison import precision_at, recall_at, graded_ndcg_at
from l2_embeddings import encode, RERANK
from l2_stage_io import read_json, report
from multimodal_search import fuse_ranked


def cosine(a, b):
    if len(a) != len(b) or not a:
        raise ValueError("Espaces vectoriels incompatibles.")
    den = math.sqrt(sum(x*x for x in a) * sum(x*x for x in b))
    if not den:
        raise ValueError("Vecteur nul.")
    return sum(x*y for x, y in zip(a, b)) / den


def page_key(record):
    return (record["document_sha256"], int(record["page"]))


def ranked_pages(items, vector):
    best = {}
    for item in items:
        record = item["record"]
        if record.get("access") != "staging_only":
            continue
        key, score = page_key(record), cosine(item["vector"], vector)
        if key not in best or score > best[key][1]:
            best[key] = (record, score)
    return sorted(best.items(), key=lambda x: (-x[1][1], x[0]))


def fuse(lists):
    nodes = []
    for ranked in lists:
        nodes.append([(SimpleNamespace(node_id=f"{key[0]}:{key[1]}", metadata={}), score)
                      for key, (_, score) in ranked])
    return [tuple([n.node_id.rsplit(":", 1)[0], int(n.node_id.rsplit(":", 1)[1])])
            for n, _ in fuse_ranked(nodes, limit=20)]


def metrics(ranking, relevant):
    return {"precision5": precision_at(ranking, relevant), "recall5": recall_at(ranking, relevant),
            "ndcg5": graded_ndcg_at(ranking, {k: 1 for k in relevant}, 5),
            "mrr10": next((1 / (i+1) for i, key in enumerate(ranking[:10]) if key in relevant), 0.0)}


def run(embedding_path, query_path, out):
    data, queries = read_json(embedding_path), read_json(query_path)
    if data["status"] != "measured" or not queries:
        result = {"status": "blocked", "reason": "Embeddings ou requêtes indisponibles."}
        report(out / "recherche", "Recherche multimodale de staging", result)
        return result
    vectors = {q["id"]: q for q in data["query_vectors"]}
    images = {i["record"]["id"]: i for i in data["image_vectors"]}
    texts = {}
    for item in data["text_vectors"]:
        texts.setdefault(page_key(item["record"]), []).append(item["record"]["text"])
    rows, pending = [], []
    for q in queries:
        start = time.perf_counter()
        v = vectors[q["id"]]
        text = ranked_pages(data["text_vectors"], v["bge"])
        clip_text = ranked_pages(data["image_vectors"], v["clip"])
        photo = images.get(q.get("image_id"))
        photo_vector = v.get("photo") or (photo["vector"] if photo else None)
        if not photo_vector:
            rows.append({"id": q["id"], "status": "blocked", "reason": "Image de requête absente."})
            continue
        visual = ranked_pages(data["image_vectors"], photo_vector)
        rankings = {"text": [k for k, _ in text], "visual": [k for k, _ in visual],
                    "combined": fuse([text, clip_text, visual])}
        expected = {tuple(k) for k in q["expected"]}
        row = {"id": q["id"], "origin": q["origin"], "status": "measured",
               "self_match": bool(q.get("image_id") and not v.get("photo")),
               "search_ms": round((time.perf_counter()-start)*1000, 3),
               "metrics": {}, "rankings": {}}
        for mode, ranking in rankings.items():
            row["metrics"][mode] = {"without": metrics(ranking, expected)}
            row["rankings"][mode] = ranking[:10]
            # Une légende générée par VLM ne remplace jamais le texte documentaire.
            keys = [key for key in ranking[:6] if key in texts]
            pairs = [[q["question"], " ".join(texts[key])] for key in keys]
            pending.append((row, mode, ranking, keys, pairs, expected))
        rows.append(row)
    pairs = [pair for _, _, _, _, batch, _ in pending for pair in batch]
    scores, timing = encode({"mode": "rerank", "pairs": pairs}) if pairs else ([], None)
    offset = 0
    for row, mode, ranking, keys, batch, expected in pending:
        local = scores[offset:offset+len(batch)]
        offset += len(batch)
        ordered = [keys[i] for i in sorted(range(len(keys)), key=lambda i: (-local[i], i))]
        ordered += [k for k in ranking if k not in keys]
        row["metrics"][mode]["initial"] = metrics(ordered, expected)
        row["rankings"][mode + "_reranked"] = ordered[:10]
    measured = [r for r in rows if r["status"] == "measured"]
    summary = {}
    if measured:
        for mode in ("text", "visual", "combined"):
            summary[mode] = {}
            for config in ("without", "initial"):
                summary[mode][config] = {metric: sum(r["metrics"][mode][config][metric] for r in measured)
                                         / len(measured) for metric in
                                         ("precision5", "recall5", "ndcg5", "mrr10")}
    result = {"status": "measured" if measured else "blocked", "n": len(measured),
              "models": {**data["models"], "reranker": RERANK}, "summary": summary,
              "rerank_measurement": timing, "rows": rows,
              "limit": "Les lignes self_match utilisent une image indexée comme requête. Elles mesurent uniquement le fonctionnement."}
    report(out / "recherche", "Recherche multimodale de staging", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--embeddings", required=True)
    p.add_argument("--queries", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    run(a.embeddings, a.queries, Path(a.out))
