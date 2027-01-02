"""Vérification locale OCR et tableaux sur un PDF synthétique en mémoire."""
import argparse
import os
from pathlib import Path
import shutil

import pymupdf

from document_text import page_text
from l2_stage_io import report


def run(out):
    results = {"tesseract_executable": bool(shutil.which("tesseract")), "languages": {}}
    try:
        tessdata = pymupdf.get_tessdata(os.getenv("OCR_TESSDATA"))
        results["tessdata_found"] = bool(tessdata)
        results["languages_present"] = [lang for lang in ("eng", "fra")
                                        if (Path(tessdata) / (lang + ".traineddata")).is_file()]
    except Exception as exc:
        results["tessdata_found"] = False
        results["tessdata_error"] = type(exc).__name__
    with pymupdf.open() as original:
        p = original.new_page(width=420, height=220)
        p.insert_text((30, 60), "Pression de service 8 bar", fontsize=22)
        raster = p.get_pixmap(dpi=180).tobytes("png")
    with pymupdf.open() as scanned:
        p = scanned.new_page(width=420, height=220)
        p.insert_image(p.rect, stream=raster)
        for language in ("eng", "fra"):
            text, method = page_text(p, language=language, ocr_enabled=True)
            results["languages"][language] = {"method": method, "text_found": bool(text.strip()),
                                               "value_found": "8" in text, "page": 1, "text": text.strip()}
        p.insert_text((10, 15), "Header", fontsize=10)
        text, method = page_text(p, language="eng", ocr_enabled=True)
        results["mixed_page"] = {"method": method, "value_found": "8" in text,
                                 "native_header_found": "Header" in text}
    with pymupdf.open() as pdf:
        p = pdf.new_page(width=420, height=220)
        for x in (30, 140, 250, 360):
            p.draw_line((x, 40), (x, 160))
        for y in (40, 80, 120, 160):
            p.draw_line((30, y), (360, y))
        for x, y, text in ((40, 65, "Parameter"), (150, 65, "Value"), (260, 65, "Unit"),
                           (40, 105, "Pressure"), (150, 105, "8 bar"), (260, 105, "Service"),
                           (40, 145, "Flow"), (150, 145, "40"), (260, 145, "m3/h")):
            p.insert_text((x, y), text)
        tables = p.find_tables().tables
        results["tables"] = {"detected": len(tables), "page": 1,
                              "value_found": any("8 bar" in t.to_markdown() for t in tables)}
    results["status"] = ("passed" if all(r["method"] == "ocr" and r["value_found"]
                                        for r in results["languages"].values())
                         and results["mixed_page"]["method"] == "text_ocr"
                         and results["mixed_page"]["value_found"]
                         and results["mixed_page"]["native_header_found"]
                         and results["tables"]["value_found"] else "partial")
    report(Path(out) / "ocr_tables", "Vérification OCR et tableaux", results)
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True)
    run(p.parse_args().out)
