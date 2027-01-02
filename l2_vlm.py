"""Contrôle photographique de staging et mesures VLM locales facultatives."""
import argparse
from io import BytesIO
import logging
import os
from pathlib import Path
import time
from unittest.mock import patch

from PIL import Image, ImageFilter, ImageStat
from l2_runtime import Monitor
from l2_stage_io import report


def quality(image):
    with image.convert("RGB") as rgb, image.convert("L") as gray:
        uniform = all(lo == hi for lo, hi in rgb.getextrema())
        with gray.filter(ImageFilter.FIND_EDGES) as edges:
            edge_variance = ImageStat.Stat(edges).var[0]
        return {"width": image.width, "height": image.height, "uniform": uniform,
                "edge_variance": round(edge_variance, 3),
                "usable": not uniform and min(image.size) >= 64 and edge_variance >= 30,
                "sharpness_threshold_heuristic": 30}


def run(photo, out, real=False, extended=False):
    os.environ["OLLAMA_HOST"] = "http://127.0.0.1:11434"
    import photo_analysis as vlm
    cases = []
    with Image.open(photo) as original:
        variants = [("photo_locale", original), ("uniforme_synthetique", Image.new("RGB", (640, 480), "white")),
                    ("floue_synthetique", original.filter(ImageFilter.GaussianBlur(18)))]
        try:
            for name, image in variants:
                q = quality(image)
                row = {"case": name, "quality": q, "status": "quality_only"}
                if not q["usable"]:
                    row["status"] = "rejected_quality"
                elif real and (name == "photo_locale" or extended):
                    counts, messages = {}, []
                    original_safe = vlm._safe_observations
                    def counted(items):
                        safe = original_safe(items)
                        counts.update(proposed=len(items), accepted=len(safe), rejected=len(items)-len(safe))
                        return safe
                    class Capture(logging.Handler):
                        def emit(self, record):
                            messages.append(record.levelname)
                    handler = Capture()
                    vlm.logger.addHandler(handler)
                    try:
                        with Monitor() as monitor, patch.object(vlm, "_safe_observations", counted):
                            answer = vlm.observe_photo(image)
                        row.update(status="response" if answer else "error", measurements=monitor.result,
                                   counts=counts, log_levels=messages,
                                   observation=answer.model_dump() if answer else None)
                    finally:
                        vlm.logger.removeHandler(handler)
                cases.append(row)
        finally:
            for _, image in variants[1:]:
                image.close()
    responses = [c for c in cases if c["status"] in ("response", "error")]
    result = {"status": "partial" if any(c["status"] == "error" for c in cases) else "completed",
              "real_requested": real, "model": vlm.VLM_MODEL, "cases": cases,
              "inferences": len(responses), "errors": sum(c["status"] == "error" for c in responses),
              "confidence": "Incertitude déclarée par le VLM et filtrage lexical, sans score calibré.",
              "limit": "Variance des contours indicative, sans seuil de netteté validé. Observations non vérifiées."}
    report(out / "vlm", "Analyse et performances VLM", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--photo", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--real", action="store_true")
    p.add_argument("--extended", action="store_true")
    a = p.parse_args()
    run(a.photo, Path(a.out), a.real, a.extended)
