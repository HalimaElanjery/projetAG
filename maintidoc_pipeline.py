"""Orchestrateur de staging MAINTiDOC avec reprise contrôlée."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

from l2_automation import step, test_suite
from l2_stage_io import ROOT, confined, file_hash, put_json, read_json, report

PROJECT = Path(__file__).resolve().parent
DATA = PROJECT / "datasets/l2_a_valider.jsonl"
CATALOG = PROJECT / "data/docs/catalog.json"


def signature():
    paths = sorted(set(PROJECT.glob("l1_*.py")) | set(PROJECT.glob("l2_*.py"))
                   | {Path(__file__).resolve(), PROJECT / "test_global_automation.py",
                      PROJECT / "agent.py", PROJECT / "api.py", PROJECT / "app.py",
                      PROJECT / "document_text.py", PROJECT / "schemas.py", PROJECT / "rerank.py",
                      PROJECT / "photo_analysis.py", PROJECT / "vlm_config.py", PROJECT / "model_paths.py",
                      PROJECT / "model_worker.py", PROJECT / "maintenance_terms.py",
                      PROJECT / "datasets/l2_holdout_probe.json", PROJECT / "datasets/l2_visual_probe.json", DATA, CATALOG}
                   | set((PROJECT / "data/docs").glob("*.pdf")))
    entries = [(str(p.relative_to(PROJECT)), file_hash(p)) for p in paths]
    entries += [("model_environment", str(tuple(os.getenv(k) for k in
                 ("VLM_MODEL", "LLM_MODEL", "VLM_NUM_PREDICT", "RERANK_ENABLED", "USE_CLIP",
                  "OCR_ENABLED", "OCR_LANGUAGE", "OCR_TESSDATA"))))]
    tessdata = os.getenv("OCR_TESSDATA")
    if tessdata:
        entries += [(p.name, file_hash(p)) for p in sorted(Path(tessdata).glob("*.traineddata"))]
    return hashlib.sha256(repr(entries).encode()).hexdigest()


def adopt(root, name, required, sig, status):
    directory = root / name
    if not all((directory / f).is_file() for f in required):
        raise ValueError("Sorties préexistantes incomplètes : " + name)
    checkpoint = root / "checkpoints" / (name + ".json")
    if checkpoint.exists():
        return
    files = {str(p.relative_to(directory)): file_hash(p) for p in directory.rglob("*") if p.is_file()}
    put_json(checkpoint, {"signature": sig, "files": files, "summary": {
        "status": status, "adopted": True, "note": "Sorties exécutées séparément puis empreintes relevées."}})


def tests(out):
    result = test_suite(out)
    env = os.environ.copy()
    env.update(PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               PGOPTIONS="-c default_transaction_read_only=on", OMP_NUM_THREADS="1")
    extra = []
    for name, args in (("global", ["-m", "unittest", "-q", "test_global_automation"]),
                       ("maintenance", ["test_maintenance.py"])):
        p = subprocess.run([sys.executable, "-B", *args], cwd=PROJECT, env=env, capture_output=True,
                           encoding="utf-8", errors="replace", timeout=600)
        from l2_stage_io import put_bytes
        put_bytes(out / (name + ".log"), (p.stdout + "\n" + p.stderr).encode())
        extra.append({"name": name, "exit_code": p.returncode})
    result = {"status": "passed" if result["status"] == "passed" and all(
        r["exit_code"] == 0 for r in extra) else "failed", "extra": extra, "base": result}
    report(out / "global_tests", "Non-régression globale", result)
    return result


def readonly_checks(out):
    from l2_stage_io import put_bytes
    env = os.environ.copy()
    env.update(PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               PGOPTIONS="-c default_transaction_read_only=on", OMP_NUM_THREADS="1")
    results = []
    for script in ("test_access.py", "test_structured.py"):
        try:
            proc = subprocess.run([sys.executable, "-B", "l1_readonly_checks.py", script], cwd=PROJECT,
                                  env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=900)
            put_bytes(out / (script + ".log"), (proc.stdout + "\n" + proc.stderr).encode())
            results.append({"script": script, "exit_code": proc.returncode})
        except subprocess.TimeoutExpired:
            results.append({"script": script, "exit_code": None, "error": "timeout"})
    result = {"status": "passed" if all(r["exit_code"] == 0 for r in results) else "partial",
              "results": results, "scope": "Services réels, PostgreSQL en lecture seule."}
    report(out / "readonly", "Contrôles documentaires réels", result)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-id", required=True)
    p.add_argument("--adopt-existing", action="store_true",
                   help="Enregistre les empreintes des sorties global_01 déjà exécutées séparément.")
    p.add_argument("--live", action="store_true", help="Appels API et AppTest réels en lecture seule.")
    p.add_argument("--readonly-checks", action="store_true", help="Contrôles réels accès et structure.")
    p.add_argument("--holdout", action="store_true", help="Évalue le manuel réservé déjà extrait, sans téléchargement.")
    p.add_argument("--bilingual", action="store_true", help="Active l'expansion bilingue expérimentale du manuel réservé.")
    p.add_argument("--figure-batch", action="store_true", help="Extrait et encode les pages 31 à 40 en staging.")
    a = p.parse_args()
    if a.bilingual and not a.holdout:
        p.error("--bilingual nécessite --holdout.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", a.run_id):
        p.error("Identifiant invalide.")
    os.chdir(PROJECT)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1",
                      PGOPTIONS="-c default_transaction_read_only=on", OMP_NUM_THREADS="1",
                      OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    local_tessdata = ROOT / "ocr_resources" / "tessdata"
    if not os.getenv("OCR_TESSDATA") and all((local_tessdata / (lang + ".traineddata")).is_file()
                                             for lang in ("eng", "fra")):
        os.environ["OCR_TESSDATA"] = str(local_tessdata.resolve())
        os.environ.setdefault("OCR_LANGUAGE", "fra+eng")
    root = confined(ROOT, ROOT / "runs" / a.run_id)
    root.mkdir(parents=True, exist_ok=True)
    inputs = [ROOT / "runs/global_01/db_audit_sources/database.json"]
    if a.holdout or a.figure_batch:
        inputs += [ROOT / "runs/auto_02/extraction/figures.json", ROOT / "runs/auto_02/documents/documents.json",
                   ROOT / "runs/auto_02/industrial_embeddings/embeddings.json"]
    input_hashes = [file_hash(p) if p.is_file() else "absent" for p in inputs]
    sig = hashlib.sha256(f"{signature()}:{a.holdout}:{a.bilingual}:{a.figure_batch}:{input_hashes}".encode()).hexdigest()
    if a.adopt_existing:
        if a.run_id != "global_01":
            p.error("L’adoption est réservée aux exécutions documentées global_01.")
        for name, required, status in (
            ("ingestion", ["ingestion.json"], "completed"),
            ("annotations", ["annotations_auto.json", "annotation_metrics.json"], "partial"),
            ("annotation_quality", ["annotations_auto.json", "annotation_metrics.json"], "partial"),
            ("search", ["search.json", "vectors.json"], "measured"),
            ("live", ["live.json"], "partial"),
            ("live_text_control", ["live.json"], "measured"),
            ("live_trace", ["live.json"], "partial"),
            ("live_trace_detail", ["live.json"], "partial"),
            ("live_isolated", ["live.json"], "measured"),
            ("live_after", ["live.json"], "passed"),
            ("diagnostic", ["diagnostic.json"], "measured"),
        ):
            adopt(root, name, required, sig, status)
    import l1_stage, l1_search, l1_live_check, l1_ocr_probe, l2_annotation_semantic, l2_annotation_quality
    results = {}
    def execute(name, fn):
        try:
            results[name] = step(root, name, sig, fn)
        except Exception as exc:
            results[name] = {"status": "failed", "error": type(exc).__name__}
            print(f"{name} : {type(exc).__name__}", flush=True)
        return results[name]["status"] != "failed"

    execute("ocr_tables", l1_ocr_probe.run)
    if execute("ingestion", l1_stage.run):
        execute("search", lambda d: l1_search.run(root / "ingestion/ingestion.json", DATA, d))
    execute("local_figures", l1_stage.figures)
    if execute("annotations", lambda d: l2_annotation_semantic.run(DATA, CATALOG, d)):
        execute("annotation_quality", lambda d: l2_annotation_quality.run(root / "annotations/annotations_auto.json", d))
    import l1_access_inventory
    snapshot = ROOT / "runs/global_01/db_audit_sources/database.json"
    if snapshot.is_file():
        execute("access_inventory", lambda d: l1_access_inventory.run(snapshot, CATALOG, d))
    if a.holdout:
        import l1_holdout_probe
        import l1_ocr_document_probe
        import l1_table_probe
        manifest = ROOT / "runs/auto_02/documents/documents.json"
        execute("holdout", lambda d: l1_holdout_probe.run(
            ROOT / "runs/auto_02/extraction/figures.json", manifest,
            PROJECT / "datasets/l2_holdout_probe.json", CATALOG, d, a.bilingual))
        execute("ocr_mixed", lambda d: l1_ocr_document_probe.run(manifest, d, pages=[3, 6], mixed=True))
        execute("tables_real", lambda d: l1_table_probe.run(manifest, d))
        if a.bilingual:
            import l2_clip_bilingual_probe
            execute("clip_bilingual", lambda d: l2_clip_bilingual_probe.run(
                ROOT / "runs/auto_02/industrial_embeddings/embeddings.json",
                PROJECT / "datasets/l2_visual_probe.json", d))
    if a.figure_batch:
        import l2_extract, l2_figure_batch
        previous = ROOT / "runs/auto_02/extraction/figures.json"
        if execute("figure_extract", lambda d: l2_extract.extract(
                ROOT / "runs/auto_02/documents/documents.json", d, 10, 12, 31)):
            execute("figure_index", lambda d: l2_figure_batch.run(
                root / "figure_extract/figures.json", previous, d))
    if a.live:
        execute("live", lambda d: l1_live_check.run(d, streamlit=True))
    execute("tests", tests)
    if a.readonly_checks:
        execute("readonly_checks", readonly_checks)
    summary = {"signature": sig, "stages": results, "production_database_modified": False,
               "training": "non autorisé", "note": "Les annotations automatiques restent à relire."}
    report(root / "global", "Bilan de staging MAINTiDOC", summary)
    print(root / "global.md")
    if any(r["status"] == "failed" for r in results.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
