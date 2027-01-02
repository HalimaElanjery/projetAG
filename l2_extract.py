"""Extraction PDF de staging avec provenance, miniatures et déduplication."""
import argparse
from io import BytesIO
from pathlib import Path
import re

import pymupdf
from PIL import Image

from l2_stage_io import confined, file_hash, put_bytes, read_json, report, sha256
from pdf_figures import extract_figures, figure_id


def family_hint(text):
    words = {"pompe": r"\b(pump|pumps|pompe|pompes)\b",
             "compresseur": r"\b(compressor|compressors|compresseur)\b",
             "roulement": r"\b(bearing|bearings|roulement)\b",
             "vanne": r"\b(valve|valves|vanne)\b",
             "moteur": r"\b(motor|motors|moteur)\b"}
    hits = [name for name, pattern in words.items() if re.search(pattern, text, re.I)]
    return hits[0] if len(hits) == 1 else "indetermine"


def thumbnail(data):
    with Image.open(BytesIO(data)) as image:
        if image.width * image.height > 30_000_000:
            raise ValueError("Image trop grande.")
        image.load()
        with image.convert("RGB") as rgb, BytesIO() as buf:
            rgb.thumbnail((640, 640))
            rgb.save(buf, "PNG")
            return buf.getvalue()


def extract(manifest, directory, max_pages=30, max_figures=40, start_page=1):
    if start_page < 1 or max_pages < 1 or max_figures < 1:
        raise ValueError("Plage d’extraction invalide.")
    manifest, directory = Path(manifest), Path(directory)
    records, texts, figures, errors = [], [], [], []
    seen = {}
    for doc in read_json(manifest).get("documents", []):
        if doc.get("status") != "staged":
            continue
        path = confined(manifest.parent, doc["local_file"])
        if file_hash(path) != doc["sha256"]:
            raise ValueError("Empreinte du document modifiée.")
        with pymupdf.open(path) as pdf:
            first = start_page - 1
            for i in range(first, min(len(pdf), first + max_pages)):
                page = pdf[i]
                text = page.get_text().strip()
                provenance = {"document": doc["name"], "document_sha256": doc["sha256"],
                              "source_url": doc["source_url"], "license": doc["license"],
                              "license_url": doc["license_url"], "attribution": doc["attribution"],
                              "page": i + 1, "access": "staging_only",
                              "synthetic": bool(doc.get("synthetic", False))}
                if text:
                    for start in range(0, len(text), 1000):
                        chunk = text[start:start + 1000]
                        texts.append({**provenance, "text": chunk,
                                      "id": sha256(f"{doc['sha256']}:{i + 1}:{start}".encode())})
                for asset in extract_figures(pdf, page, text):
                    if len(figures) >= max_figures:
                        break
                    try:
                        digest = sha256(asset.data)
                        ident = figure_id(doc["sha256"], "source", i + 1, asset.data)
                        thumb = thumbnail(asset.data)
                        image_path = directory / "images" / (digest + ".bin")
                        thumb_path = directory / "thumbnails" / (sha256(thumb) + ".png")
                        put_bytes(image_path, asset.data)
                        put_bytes(thumb_path, thumb)
                        figures.append({**provenance, "id": ident, "sha256": digest,
                                        "kind": asset.kind, "page_caption": asset.page_caption,
                                        "description": asset.page_caption or "",
                                        "description_status": "page_caption_unverified" if asset.page_caption else "pending",
                                        "family_hint": family_hint(asset.page_caption),
                                        "image": str(image_path), "thumbnail": str(thumb_path),
                                        "duplicate_of": seen.get(digest)})
                        seen.setdefault(digest, ident)
                    except Exception as exc:
                        errors.append({"document": doc["name"], "page": i + 1,
                                       "error": type(exc).__name__})
            records.append({"document": doc["name"], "pages": len(pdf),
                            "pages_examined": max(0, min(len(pdf) - first, max_pages)),
                            "start_page": start_page})
    result = {"status": "completed" if figures else "blocked", "documents": records,
              "texts": texts, "figures": figures, "errors": errors,
              "note": "Les légendes décrivent la page, les familles sont des indices non validés."}
    report(directory / "figures", "Extraction PDF de staging", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--start-page", type=int, default=1)
    parser.add_argument("--max-pages", type=int, default=30)
    parser.add_argument("--max-figures", type=int, default=40)
    args = parser.parse_args()
    extract(args.manifest, args.out, args.max_pages, args.max_figures, args.start_page)
