"""Fixtures synthétiques explicites pour vérifier le staging sans document tiers."""
from pathlib import Path
from l2_stage_io import file_hash, put_json


def create(directory):
    import pymupdf
    directory = Path(directory)
    docs = []
    items = [("pompe", "Carter circulaire et conduite verticale"),
             ("compresseur", "Carter rectangulaire et conduite horizontale"),
             ("vanne", "Corps étroit et commande circulaire")]
    for i, (family, caption) in enumerate(items):
        path = directory / "documents" / f"synthetique_{family}.pdf"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            with pymupdf.open() as pdf:
                page = pdf.new_page(width=400, height=350)
                page.insert_text((25, 35), f"Fixture synthetique {family}")
                page.insert_text((25, 60), f"Figure 1 : {family} - {caption}")
                page.insert_text((25, 85), f"Description de test : {family}. {caption}.")
                if i == 0:
                    page.draw_circle((150, 190), 45)
                    page.draw_line((150, 145), (150, 105))
                elif i == 1:
                    page.draw_rect(pymupdf.Rect(90, 150, 220, 220))
                    page.draw_line((220, 185), (280, 185))
                else:
                    page.draw_rect(pymupdf.Rect(120, 170, 210, 205))
                    page.draw_circle((165, 135), 22)
                data = pdf.tobytes(no_new_id=True)
            from l2_stage_io import put_bytes
            put_bytes(path, data)
        docs.append({"name": path.name, "source_url": "local:fixture-synthetique",
                     "license": "Fixture synthétique créée pour ce test",
                     "license_url": "", "attribution": "MAINTiDOC, fixture de test",
                     "status": "staged", "synthetic": True, "sha256": file_hash(path),
                     "local_file": str(path.resolve()), "pages": 1})
    manifest = directory / "fixtures.json"
    put_json(manifest, {"documents": docs, "synthetic": True})
    return manifest


def queries(figures_path, target):
    from l2_stage_io import read_json
    data = read_json(figures_path)
    result = []
    for figure in data["figures"]:
        if not figure.get("synthetic"):
            continue
        family = figure["family_hint"]
        result.append({"id": figure["id"], "question": f"Quel schéma représente une {family} ?",
                       "image_id": figure["id"], "origin": "synthetic_fixture",
                       "expected": [[figure["document_sha256"], figure["page"]]]})
    put_json(target, result)
    return Path(target)
