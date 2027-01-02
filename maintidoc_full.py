"""Point d’entrée conjoint des pipelines documentaire et multimodal."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

from l2_stage_io import ROOT, confined, file_hash, read_json, report


def verify_run(name):
    root = confined(ROOT, ROOT / "runs" / name)
    checks = root / "checkpoints"
    if not checks.is_dir():
        raise ValueError("Checkpoints absents.")
    count = 0
    for path in sorted(checks.glob("*.json")):
        checkpoint = read_json(path)
        stage = root / path.stem
        for relative, digest in checkpoint["files"].items():
            if file_hash(confined(stage, stage / relative)) != digest:
                raise ValueError("Empreinte de sortie différente.")
            count += 1
    if not count:
        raise ValueError("Aucune sortie vérifiable.")
    return {"path": str(root), "verified_files": count, "historical": True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-id", required=True)
    p.add_argument("--existing-global", help="Réutilise un bilan documentaire déjà exécuté.")
    p.add_argument("--reuse-multimodal", help="Réutilise les sorties L2 dont les empreintes sont intactes.")
    p.add_argument("--live", action="store_true")
    p.add_argument("--readonly-checks", action="store_true")
    a = p.parse_args()
    for name in (a.run_id, a.existing_global, a.reuse_multimodal):
        if name and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
            p.error("Identifiant invalide.")
    project = Path(__file__).resolve().parent
    env = os.environ.copy()
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1",
               PGOPTIONS="-c default_transaction_read_only=on", OMP_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    if a.existing_global:
        global_id = a.existing_global
    else:
        global_id = a.run_id + "_doc"
        command = [sys.executable, "-B", "maintidoc_pipeline.py", "--run-id", global_id]
        if a.live:
            command.append("--live")
        if a.readonly_checks:
            command.append("--readonly-checks")
        subprocess.run(command, cwd=project, env=env, check=True)
    if a.reuse_multimodal:
        multi_id = a.reuse_multimodal
    else:
        multi_id = a.run_id + "_multi"
        subprocess.run([sys.executable, "-B", "l2_automation.py", "--run-id", multi_id],
                       cwd=project, env=env, check=True)
    doc, multi = verify_run(global_id), verify_run(multi_id)
    doc["summary"] = read_json(Path(doc["path"]) / "global.json")
    multi["summary"] = read_json(Path(multi["path"]) / "pipeline.json")
    supplementary = {}
    for relative in ("live_final/live.json", "tests_final/global_tests.json",
                     "readonly_final/readonly.json", "ocr_tables_v2/ocr_tables.json",
                     "db_audit_sources/database.json", "annotation_quality/annotation_metrics.json"):
        path = Path(doc["path"]) / relative
        if path.is_file():
            supplementary[relative] = {"sha256": file_hash(path), "result": read_json(path)}
    doc["supplementary"] = supplementary
    out = confined(ROOT, ROOT / "full" / a.run_id)
    report(out / "bilan", "Bilan conjoint documentaire et multimodal", {"documentaire": doc, "multimodal": multi,
           "note": "Les sorties réutilisées gardent leurs dates et limites ; aucun entraînement ni accès en écriture."})
    print(out / "bilan.md")


if __name__ == "__main__":
    main()
