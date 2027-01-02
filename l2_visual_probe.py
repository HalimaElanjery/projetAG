"""Sonde texte-image sur des cibles de figure explicitement examinées."""
import argparse
from pathlib import Path

from l2_embeddings import encode
from l2_retrieval import cosine
from l2_stage_io import file_hash, read_json, report


def rank_images(images, vector):
    return sorted(((item["record"]["id"], cosine(item["vector"], vector))
                   for item in images if item["record"].get("access") == "staging_only"),
                  key=lambda item: (-item[1], item[0]))


def run(embeddings, queries, out):
    data, cases = read_json(embeddings), read_json(queries)
    if data.get("status") != "measured" or not cases:
        raise ValueError("Embeddings mesurés et requêtes requis.")
    images = data["image_vectors"]
    ids = {item["record"]["id"] for item in images}
    for case in cases:
        if not case["targets"] or not set(case["targets"]) <= ids:
            raise ValueError("Cible absente de l’index de staging.")
    vectors, timing = encode({"mode": "clip", "texts": [c["query"] for c in cases], "images": []})
    if len(vectors["texts"]) != len(cases):
        raise ValueError("Nombre de vecteurs inattendu.")
    rows = []
    for case, vector in zip(cases, vectors["texts"]):
        ranking = rank_images(images, vector)
        positions = [i for i, (ident, _) in enumerate(ranking, 1) if ident in case["targets"]]
        rows.append({**case, "first_target_rank": min(positions) if positions else None,
                     "hit_at_5": any(p <= 5 for p in positions), "ranking": ranking})
    result = {"status": "measured", "embedding_sha256": file_hash(embeddings),
              "queries_sha256": file_hash(queries), "rows": rows, "encoding": timing,
              "limit": "Cibles visuellement examinées, jugements incomplets et non validés par un expert. "
                       "Les traductions d’un même concept ne sont pas des cas indépendants."}
    report(Path(out) / "visual_probe", "Sonde visuelle de staging", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--embeddings", required=True)
    p.add_argument("--queries", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    run(a.embeddings, a.queries, a.out)
