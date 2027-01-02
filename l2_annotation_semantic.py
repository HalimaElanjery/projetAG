"""Pseudo-annotations locales traçables. Les propositions restent à relire."""
import argparse
import csv
import io
import re
from collections import Counter, defaultdict
from pathlib import Path

from l2_annotations import tokens
from l2_embeddings import encode
from l2_retrieval import cosine
from l2_stage_io import file_hash, put_bytes, put_json, report
from prepare_l2_dataset import normalized, read_jsonl

EQUIPMENT = re.compile(r"\b[A-Z]{1,5}[- ]\d{2,}\b", re.I)


def equipment(text):
    return {re.sub(r"[ -]", "", x).upper() for x in EQUIPMENT.findall(text)}


def assess(question, candidate, semantic, rerank_score, lexical, catalog, page_texts):
    doc = catalog.get(candidate["document"])
    source = normalized(page_texts.get((candidate["document"], candidate["page"]), ""))
    passage = normalized(candidate["text"])
    verified_source = bool(doc and doc.get("access") == candidate.get("access")
                           and doc.get("version") == candidate.get("version")
                           and passage and passage in source)
    requested, found = equipment(question), equipment(candidate["text"])
    mismatch = bool(requested and found and not requested.intersection(found))
    unknown = bool(requested and not found)
    family = (doc or {}).get("family")
    family_words = {"pompe": r"\bpompe\b", "compresseur": r"\bcompresseur\b"}
    family_conflict = any(name != family and re.search(pattern, question, re.I)
                          for name, pattern in family_words.items()) if family in family_words else False
    coherent = verified_source and not mismatch and not family_conflict
    # Rangs et scores de modèles différents restent séparés. Seuils exploratoires.
    votes = (lexical >= .45, semantic >= .55, rerank_score >= 0)
    disagreement = len(set(votes)) > 1
    if not coherent:
        label, confidence = "uncertain", "needs_review"
    elif mismatch or unknown:
        label, confidence = "uncertain", "automatic_low_confidence"
    elif all(votes) and not disagreement:
        label, confidence = "relevant", "automatic_high_confidence"
    elif not any(votes):
        label, confidence = "not_relevant", "automatic_medium_confidence"
    else:
        label, confidence = "partially_relevant", "automatic_low_confidence"
    return {"label": label, "confidence": confidence, "lexical_score": lexical,
            "semantic_score": semantic, "reranker_score": rerank_score,
            "coherence": int(coherent), "source_metadata_consistent": verified_source,
            "equipment_mismatch": mismatch, "equipment_unconfirmed": unknown,
            "family_conflict": family_conflict, "method_disagreement": disagreement,
            "justification": "Métadonnées, références explicites et votes lexicaux/sémantiques ; preuve à relire."}


def split_components(rows):
    """Répartit des composantes documentaires entières, sans fuite entre ensembles."""
    parent = list(range(len(rows)))
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    seen = {}
    for i, row in enumerate(rows):
        keys = ["doc:" + c["document"].casefold() for c in row["candidates"]]
        keys += ["text:" + normalized(c["text"]) for c in row["candidates"]]
        keys += ["eq:" + e for e in equipment(row["question"])]
        for key in keys:
            if key in seen:
                parent[root(i)] = root(seen[key])
            else:
                seen[key] = i
    groups = defaultdict(list)
    for i in range(len(rows)):
        groups[root(i)].append(i)
    # Une composante géante ne peut fournir trois ensembles indépendants.
    ordered = sorted(groups.values(), key=lambda g: (-len(g), rows[g[0]]["id"]))
    splits, counts = {}, Counter()
    targets = {"train": .7, "validation": .15, "test": .15}
    for group in ordered:
        split = max(targets, key=lambda s: targets[s] * len(rows) - counts[s])
        for i in group:
            splits[i] = split
        counts[split] += len(group)
    return splits, dict(counts), len(ordered)


def csv_bytes(rows):
    if not rows:
        return b""
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(rows[0]))
    writer.writeheader()
    for row in rows:
        # Évite l'interprétation de contenu documentaire comme formule de tableur.
        writer.writerow({k: ("'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v)
                         for k, v in row.items()})
    return out.getvalue().encode("utf-8-sig")


def run(data, catalog_path, out):
    from l2_stage_io import read_json
    import pymupdf
    rows = read_jsonl(data)
    catalog = {r["file"]: r for r in read_json(catalog_path)}
    page_texts = {}
    root = Path(catalog_path).parent.resolve()
    for name in catalog:
        path = (root / name).resolve()
        if path.parent != root or not path.is_file():
            continue
        with pymupdf.open(path) as pdf:
            for i, page in enumerate(pdf, 1):
                page_texts[(name, i)] = page.get_text()
    questions = list(dict.fromkeys(r["question"] for r in rows))
    passages = list(dict.fromkeys(c["text"] for r in rows for c in r["candidates"]))
    texts = questions + passages
    vectors, timing_bge = encode({"mode": "bge", "texts": texts})
    if len(vectors) != len(texts):
        raise ValueError("Nombre d'embeddings inattendu.")
    vector_map = dict(zip(texts, vectors))
    pairs = [[r["question"], c["text"]] for r in rows for c in r["candidates"]]
    scores, timing_rank = encode({"mode": "rerank", "pairs": pairs})
    if len(scores) != len(pairs):
        raise ValueError("Nombre de scores reranker inattendu.")
    splits, split_counts, groups = split_components(rows)
    flat, review, enriched, offset = [], [], [], 0
    for i, row in enumerate(rows):
        candidates = []
        for c in row["candidates"]:
            qt, ct = tokens(row["question"]), tokens(c["text"])
            lex = len(qt & ct) / len(qt) if qt else 0.0
            sem = cosine(vector_map[row["question"]], vector_map[c["text"]])
            result = assess(row["question"], c, sem, scores[offset], lex, catalog, page_texts)
            offset += 1
            item = {"id": row["id"], "question": row["question"], "document": c["document"],
                    "page": c["page"], "passage": c["text"], "split": splits[i],
                    **result, "origin": "automatic", "validation": "pending"}
            flat.append(item)
            candidates.append(item)
        enriched.append({"id": row["id"], "question": row["question"], "split": splits[i],
                         "status": "pending", "candidates": candidates})
        priority = sum(c["method_disagreement"] + c["equipment_unconfirmed"]
                       + c["equipment_mismatch"] + (c["label"] == "uncertain") for c in candidates)
        if priority or any(c["confidence"] == "automatic_low_confidence" for c in candidates):
            review.append({"id": row["id"], "question": row["question"], "priority": priority,
                           "reason": "désaccord ou preuve à confirmer"})
    review.sort(key=lambda r: (-r["priority"], r["id"]))
    out = Path(out)
    put_json(out / "annotations_auto.json", enriched)
    put_bytes(out / "annotations_auto.csv", csv_bytes(flat))
    put_bytes(out / "annotations_a_revoir.csv", csv_bytes(review))
    for split in ("train", "validation", "test"):
        put_json(out / f"dataset_{split}_provisional.json", [r for r in enriched if r["split"] == split])
    counts = Counter(c["label"] for c in flat)
    metrics = {"status": "partial", "questions": len(rows), "candidates": len(flat),
               "labels": dict(counts), "review_questions": len(review), "human_validated": 0,
               "method_disagreements": sum(c["method_disagreement"] for c in flat),
               "equipment_mismatches": sum(c["equipment_mismatch"] for c in flat),
               "inconsistent_metadata": sum(not c["source_metadata_consistent"] for c in flat),
               "unique_documents": len({c["document"] for c in flat}),
               "unique_equipment": sorted(set().union(*(equipment(r["question"]) for r in rows))),
               "duplicate_questions": len(rows) - len(set(normalized(r["question"]) for r in rows)),
               "duplicate_candidates": sum(len(r["candidates"]) - len({(c["document"], c["page"])
                                                for c in r["candidates"]}) for r in rows),
               "split_counts": split_counts, "document_components": groups,
               "independent_splits_available": all(split_counts.get(s, 0) for s in ("train", "validation", "test")),
               "measurements": {"bge": timing_bge, "reranker": timing_rank},
               "thresholds": {"lexical": .45, "semantic": .55, "reranker": 0},
               "limit": "Seuils heuristiques non calibrés. Aucun label humain ni métrique de qualité réelle."}
    report(out / "annotation_metrics", "Mesures d’annotation automatique", metrics)
    put_json(out / "annotations_resume.json", metrics)
    put_json(out / "annotation_errors.json", [c for c in flat if not c["source_metadata_consistent"]
                                             or c["equipment_mismatch"]])
    put_json(out / "annotation_manifest.json", {"dataset_sha256": file_hash(data),
             "catalog_sha256": file_hash(catalog_path), "models": ["BAAI/bge-m3",
             "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"], "origin": "automatic",
             "split_policy": "Composantes connexes documents, textes et équipements",
             "training_authorized": False})
    return metrics


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", required=True)
    p.add_argument("--catalog", default="data/docs/catalog.json")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    run(a.data, a.catalog, Path(a.out))
