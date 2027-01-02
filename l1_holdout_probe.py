"""Évalue la recherche sur des questions liées à un manuel distinct du corpus historique."""
import argparse
from pathlib import Path
from types import SimpleNamespace

from l1_search import lexical, measure
from maintenance_terms import expand_query
from l2_embeddings import encode
from l2_retrieval import cosine
from l2_stage_io import confined, file_hash, read_json, report
from multimodal_search import fuse_ranked


def normalized(text):
    return " ".join(text.casefold().split())


def run(extraction, manifest, queries, catalog, out, bilingual=False):
    data, cases = read_json(extraction), read_json(queries)
    docs = [d for d in read_json(manifest)["documents"] if d.get("status") == "staged"]
    if len(docs) != 1:
        raise ValueError("Un seul manuel de référence est requis.")
    doc = docs[0]
    path = confined(Path(manifest).parent, doc["local_file"])
    if file_hash(path) != doc["sha256"]:
        raise ValueError("Empreinte du manuel différente.")
    catalog = Path(catalog).resolve()
    for entry in read_json(catalog):
        source = confined(catalog.parent, catalog.parent / entry["file"])
        if source.is_file() and file_hash(source) == doc["sha256"]:
            raise ValueError("Manuel présent dans le corpus historique.")
    chunks = data["texts"]
    if not chunks or any(c["document_sha256"] != doc["sha256"] or
                         c["access"] != "staging_only" for c in chunks):
        raise ValueError("Provenance de staging invalide.")
    for case in cases:
        page_text = " ".join(c["text"] for c in chunks if c["page"] == case["page"])
        if not case["quote"] or normalized(case["quote"]) not in normalized(page_text):
            raise ValueError("Citation de référence absente : " + case["id"])
    texts = [c["text"] for c in chunks]
    questions = [expand_query(c["question"]) if bilingual else c["question"] for c in cases]
    vectors, timing = encode({"mode": "bge", "texts": texts + questions})
    nodes = [SimpleNamespace(node_id=c["id"], metadata={}, record=c) for c in chunks]
    rows, pending, pairs = [], [], []
    for i, case in enumerate(cases):
        def ranked(scores):
            return sorted(zip(nodes, scores), key=lambda p: (-p[1], p[0].node_id))
        lex = ranked(lexical(questions[i], texts))
        vec = ranked([cosine(vectors[j], vectors[len(texts) + i]) for j in range(len(texts))])
        fused = fuse_ranked([lex, vec], limit=12)
        row = {"id": case["id"], "question": case["question"], "quote": case["quote"],
               "source": doc["name"], "page": case["page"], "metrics": {}, "rankings": {}}
        rows.append(row)
        if bilingual:
            row["expanded_question"] = questions[i]
        def record(mode, ranking):
            pages = list(dict.fromkeys((doc["name"], n.record["page"]) for n, _ in ranking))
            row["metrics"][mode] = measure(pages, {(doc["name"], case["page"])})
            row["rankings"][mode] = pages[:10]
        for mode, ranking in (("lexical", lex), ("vector", vec), ("hybrid", fused)):
            record(mode, ranking)
        pending.append((row, case, fused))
        pairs.extend([[questions[i], n.record["text"]] for n, _ in fused])
    scores, rank_time = encode({"mode": "rerank", "pairs": pairs})
    offset = 0
    for row, case, ranking in pending:
        local = scores[offset:offset + len(ranking)]
        offset += len(ranking)
        order = sorted(range(len(ranking)), key=lambda j: (-local[j], j))
        pages = list(dict.fromkeys((doc["name"], ranking[j][0].record["page"]) for j in order))
        row["metrics"]["reranked"] = measure(pages, {(doc["name"], case["page"])})
        row["rankings"]["reranked"] = pages[:10]
    summary = {mode: {metric: sum(r["metrics"][mode][metric] for r in rows) / len(rows)
                      for metric in ("ndcg5", "mrr10", "precision5", "recall5")}
               for mode in ("lexical", "vector", "hybrid", "reranked")}
    result = {"status": "measured", "bilingual": bilingual, "n": len(rows), "document_sha256": doc["sha256"],
              "queries_sha256": file_hash(queries), "summary": summary, "rows": rows,
              "measurements": {"bge": timing, "reranker": rank_time},
              "limit": "Un manuel hors corpus historique, questions et citations rédigées par l’assistant. "
                       "Absence de validation métier et de jugements exhaustifs."}
    report(Path(out) / "holdout", "Recherche sur manuel réservé", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("extraction", "manifest", "queries", "catalog", "out"):
        p.add_argument("--" + name, required=True)
    p.add_argument("--bilingual", action="store_true")
    a = p.parse_args()
    run(a.extraction, a.manifest, a.queries, a.catalog, a.out, a.bilingual)
