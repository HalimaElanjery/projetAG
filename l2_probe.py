"""Sondages industriels exploratoires sans labels ni métriques de pertinence."""
import argparse
from pathlib import Path

from l2_embeddings import encode
from l2_retrieval import fuse, page_key, ranked_pages
from l2_stage_io import read_json, report


def run(embeddings, out):
    data = read_json(embeddings)
    if data["status"] != "measured":
        raise ValueError("Embeddings de staging indisponibles.")
    # Questions dérivées des légendes du manuel réellement extrait.
    questions = ["Où se trouvent les principaux composants de la locomotive diesel-électrique ?",
                 "Où sont situées les plaques signalétiques de la locomotive ?"]
    images = data["image_vectors"]
    if not images:
        raise ValueError("Figures absentes.")
    image = next((i for i in images if "Major components" in i["record"].get("page_caption", "")),
                 images[0])
    bge, bt = encode({"mode": "bge", "texts": questions})
    clip, ct = encode({"mode": "clip", "texts": questions, "images": []})
    rows, pairs, batches = [], [], []
    text_by_page = {}
    for item in data["text_vectors"]:
        text_by_page.setdefault(page_key(item["record"]), []).append(item["record"]["text"])
    for q, bv, cv in zip(questions, bge, clip["texts"]):
        text = ranked_pages(data["text_vectors"], bv)
        visual = ranked_pages(images, image["vector"])
        clip_text = ranked_pages(images, cv)
        rankings = {"text": [k for k, _ in text], "visual": [k for k, _ in visual],
                    "combined": fuse([text, clip_text, visual])}
        row = {"question": q, "image_query": image["record"]["id"], "self_match": True,
               "rankings": rankings}
        rows.append(row)
        for mode, ranking in rankings.items():
            keys = [k for k in ranking[:6] if k in text_by_page]
            batch = [[q, " ".join(text_by_page[k])] for k in keys]
            batches.append((row, mode, ranking, keys))
            pairs.extend(batch)
    scores, rt = encode({"mode": "rerank", "pairs": pairs}) if pairs else ([], None)
    offset = 0
    for row, mode, ranking, keys in batches:
        local = scores[offset:offset+len(keys)]
        offset += len(keys)
        order = [keys[i] for i in sorted(range(len(keys)), key=lambda i: (-local[i], i))]
        row["rankings"][mode + "_reranked"] = order + [k for k in ranking if k not in keys]
    result = {"status": "exploratory", "rows": rows, "measurements": {"bge": bt, "clip": ct, "rerank": rt},
              "limit": "Une seule source, image déjà indexée, aucune vérité terrain indépendante. "
                       "Aucune métrique de pertinence industrielle calculée."}
    report(Path(out) / "sondages", "Sondages industriels de staging", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--embeddings", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    run(a.embeddings, a.out)
