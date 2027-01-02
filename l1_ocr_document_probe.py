"""Sonde OCR limitée sur les PDF autorisés du manifeste de staging."""
import argparse
from pathlib import Path

import pymupdf

from document_text import page_text
from l2_stage_io import confined, file_hash, read_json, report


def run(manifest, out, limit=2, max_pages=30, pages=None, mixed=False):
    if not 1 <= limit <= 10 or not 1 <= max_pages <= 100:
        raise ValueError("Limites de sonde invalides.")
    manifest = Path(manifest).resolve()
    rows = []
    for doc in read_json(manifest)["documents"]:
        if doc.get("status") != "staged":
            continue
        path = confined(manifest.parent, doc["local_file"])
        if file_hash(path) != doc["sha256"]:
            raise ValueError("Empreinte du PDF différente.")
        with pymupdf.open(path) as pdf:
            indices = ([p - 1 for p in pages] if pages else range(min(len(pdf), max_pages)))
            for index in indices:
                if not 0 <= index < len(pdf):
                    raise ValueError("Page hors du document.")
                page = pdf[index]
                native = page.get_text()
                # Rasterisation en mémoire pour mesurer l’OCR sur la page réelle.
                if page.rect.get_area() * (200 / 72) ** 2 > 30_000_000:
                    raise ValueError("Page trop grande pour la sonde OCR.")
                pix = page.get_pixmap(dpi=200)
                with pymupdf.open() as scan:
                    raster_page = scan.new_page(width=page.rect.width, height=page.rect.height)
                    raster_page.insert_image(raster_page.rect, pixmap=pix)
                    if mixed:
                        # Simule un en-tête natif au-dessus d'une page industrielle scannée.
                        raster_page.insert_text((12, 14), "En-tete technique de controle " * 4, fontsize=6)
                    text, method = page_text(raster_page, ocr_enabled=True)
                rows.append({"document": doc["name"], "sha256": doc["sha256"], "page": index + 1,
                             "method": method, "native_characters": len(native),
                             "input": "page rasterisée avec en-tête natif" if mixed else "page réelle rasterisée en mémoire",
                             "characters": len(text), "excerpt": text[:300]})
                if len(rows) >= limit:
                    break
        if len(rows) >= limit:
            break
    result = {"status": "measured" if rows else "blocked", "pages": rows,
              "limit": "La lecture des extraits OCR nécessite une vérification humaine."}
    report(Path(out) / "ocr_document", "Sonde OCR sur PDF de staging", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--limit", type=int, default=2)
    p.add_argument("--pages", type=int, nargs="+")
    p.add_argument("--mixed", action="store_true")
    a = p.parse_args()
    run(a.manifest, a.out, a.limit, pages=a.pages, mixed=a.mixed)
