"""Encode un lot borné de figures autorisées dans un index vectoriel de staging."""
import argparse
from pathlib import Path

from l2_embeddings import check_vector, encode
from l2_stage_io import confined, file_hash, read_json, report


def run(extraction, previous, out, limit=12):
    if not 1 <= limit <= 40:
        raise ValueError("Limite de figures invalide.")
    extraction = Path(extraction).resolve()
    old = {f["sha256"] for f in read_json(previous)["figures"]}
    figures = []
    for figure in read_json(extraction)["figures"]:
        if (figure.get("access") != "staging_only" or not figure.get("source_url")
                or not figure.get("license") or figure["sha256"] in old):
            continue
        path = confined(extraction.parent, figure["image"])
        if file_hash(path) != figure["sha256"]:
            raise ValueError("Empreinte de figure invalide.")
        figures.append((figure, str(path)))
        old.add(figure["sha256"])
        if len(figures) == limit:
            break
    if not figures:
        return {"status": "blocked", "reason": "Aucune nouvelle figure autorisée."}
    vectors, timing = encode({"mode": "clip", "texts": [], "images": [p for _, p in figures]})
    if len(vectors["images"]) != len(figures):
        raise ValueError("Nombre de vecteurs incorrect.")
    for vector in vectors["images"]:
        check_vector(vector, 512)
    result = {"status": "measured", "extraction_sha256": file_hash(extraction),
              "previous_sha256": file_hash(previous), "encoding": timing,
              "image_vectors": [{"record": f, "vector": v} for (f, _), v in zip(figures, vectors["images"])],
              "scope": "Index sérialisé de staging uniquement, sans écriture PostgreSQL."}
    report(Path(out) / "figure_index", "Index CLIP de staging", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("extraction", "previous", "out"):
        p.add_argument("--" + name, required=True)
    p.add_argument("--limit", type=int, default=12)
    a = p.parse_args()
    run(a.extraction, a.previous, a.out, a.limit)
