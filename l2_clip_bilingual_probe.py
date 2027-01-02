"""Compare CLIP sur requêtes françaises et expansion lexicale en staging."""
import argparse
from pathlib import Path

from l2_embeddings import encode
from l2_stage_io import file_hash, read_json, report
from l2_visual_probe import rank_images
from maintenance_terms import expand_query


def run(embeddings, queries, out):
    data, cases = read_json(embeddings), read_json(queries)
    cases = [c for c in cases if c["query"] != expand_query(c["query"], visual=True)]
    if data.get("status") != "measured" or not cases:
        raise ValueError("Vecteurs et requêtes françaises requis.")
    ids = {i["record"]["id"] for i in data["image_vectors"]}
    if any(not c["targets"] or not set(c["targets"]) <= ids for c in cases):
        raise ValueError("Cible absente du staging.")
    texts = [q for c in cases for q in (c["query"], expand_query(c["query"], visual=True))]
    vectors, timing = encode({"mode": "clip", "texts": texts, "images": []})
    rows = []
    for i, case in enumerate(cases):
        row = {**case, "expanded": texts[2*i+1]}
        for name, vector in zip(("original", "expanded_rank"), vectors["texts"][2*i:2*i+2]):
            ranking = rank_images(data["image_vectors"], vector)
            row[name] = next((n for n, (ident, _) in enumerate(ranking, 1) if ident in case["targets"]), None)
        rows.append(row)
    result = {"status": "measured", "rows": rows, "encoding": timing,
              "embeddings_sha256": file_hash(embeddings), "queries_sha256": file_hash(queries),
              "limit": "Deux concepts d’un seul manuel, lexique ajusté sur ce domaine. Pas de validation indépendante."}
    report(Path(out) / "clip_bilingual", "Comparaison CLIP bilingue", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("embeddings", "queries", "out"):
        p.add_argument("--" + name, required=True)
    a = p.parse_args()
    run(a.embeddings, a.queries, a.out)
