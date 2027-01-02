"""Orchestrateur L2 reproductible, limité au staging, avec reprise vérifiée."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

from l2_runtime import Monitor
from l2_stage_io import ROOT, confined, file_hash, put_bytes, put_json, read_json, report

PROJECT = Path(__file__).resolve().parent
TESTS = ("test_model_paths", "test_model_worker", "test_pdf_figures", "test_photo_ui", "test_photo_api",
         "test_photo_analysis", "test_l2_pipeline", "test_rerank_integration", "test_multimodal_search",
         "test_multimodal_integration", "test_validation_l1_4", "test_document_text", "test_agent_api",
         "test_agent_restart", "test_ticket_ui", "test_mcp_client_unit", "test_enterprise_adapters",
         "test_image_access", "test_l2_automation")


def test_suite(out):
    env = os.environ.copy()
    env.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1",
               TRANSFORMERS_OFFLINE="1", PGOPTIONS="-c default_transaction_read_only=on",
               OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    results = []
    for name, args in (("unittest", ["-m", "unittest", "-q", *TESTS]),
                       ("mcp", ["test_mcp.py"]), ("workflow", ["test_workflow.py"]),
                       ("pip", ["-m", "pip", "check"])):
        proc = subprocess.run([sys.executable, "-B", *args], cwd=PROJECT, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=600)
        log = proc.stdout + "\n" + proc.stderr
        put_bytes(out / (name + ".log"), log.encode())
        count = re.search(r"Ran (\d+) tests?", log) or re.search(r"(\d+)/(\d+) tests réussis", log)
        results.append({"name": name, "exit_code": proc.returncode, "count": count.group(1) if count else None,
                        "kind": "tests automatisés, simulations et services isolés"})
    result = {"status": "passed" if all(r["exit_code"] == 0 for r in results) else "failed", "runs": results}
    report(out / "tests", "Tests automatiques", result)
    return result


def fingerprint(photo, real_vlm, download):
    paths = sorted(set(PROJECT.glob("l2_*.py")) | set(PROJECT.glob("test_l2*.py")))
    paths += [PROJECT / "datasets/l2_a_valider.jsonl", PROJECT / "datasets/l2_visual_probe.json", PROJECT / "photo_analysis.py",
              PROJECT / "vlm_config.py", PROJECT / "pdf_figures.py", PROJECT / "prepare_l2_dataset.py",
              PROJECT / "train_l2_reranker.py", PROJECT / "multimodal_search.py", PROJECT / "model_paths.py"]
    data = [(str(p.relative_to(PROJECT)), file_hash(p)) for p in paths]
    data.append(("photo", file_hash(photo)))
    data.append(("options", str((real_vlm, download, os.getenv("VLM_MODEL"), os.getenv("VLM_NUM_PREDICT")))))
    return hashlib.sha256(repr(data).encode()).hexdigest()


def step(root, name, signature, action):
    directory = root / name
    checkpoint = root / "checkpoints" / (name + ".json")
    if checkpoint.exists():
        saved = read_json(checkpoint)
        if saved["signature"] != signature:
            raise ValueError("Entrées modifiées : choisir un nouvel identifiant de run.")
        for relative, digest in saved["files"].items():
            if file_hash(confined(directory, directory / relative)) != digest:
                raise ValueError("Sortie de checkpoint modifiée.")
        return saved["summary"]
    if directory.exists() and any(directory.iterdir()):
        raise ValueError("Sortie partielle existante : choisir un nouvel identifiant de run.")
    directory.mkdir(parents=True, exist_ok=True)
    with Monitor() as monitor:
        value = action(directory)
    summary = {"status": value.get("status", "completed") if isinstance(value, dict) else "completed",
               "measurement": monitor.result}
    if isinstance(value, dict):
        for key in ("reason", "n", "count", "human_validated", "blockers"):
            if key in value:
                summary[key] = value[key]
    files = {str(p.relative_to(directory)): file_hash(p) for p in directory.rglob("*") if p.is_file()}
    put_json(checkpoint, {"signature": signature, "files": files, "summary": summary})
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-id", required=True)
    p.add_argument("--download", action="store_true", help="PDF Commons à licence explicite, max 3 × 5 Mio")
    p.add_argument("--real-vlm", action="store_true", help="Une inférence locale sur la photo de test")
    p.add_argument("--photo", default=str(PROJECT / "data/Warman_centrifugal_pump.jpg"))
    args = p.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", args.run_id):
        p.error("Identifiant de run invalide.")
    os.chdir(PROJECT)
    root = confined(ROOT, ROOT / "runs" / args.run_id)
    root.mkdir(parents=True, exist_ok=True)
    signature = fingerprint(Path(args.photo), args.real_vlm, args.download)
    from l2_documents import discover
    from l2_extract import extract
    from l2_annotations import run as annotate
    from l2_training_gate import run as gate
    from l2_vlm import run as vlm
    from l2_fixture import create, queries
    from l2_embeddings import run as embeddings
    from l2_retrieval import run as retrieval
    from l2_structured import run as structured

    results = {}
    def execute(name, action):
        try:
            results[name] = step(root, name, signature, action)
        except Exception as exc:
            results[name] = {"status": "failed", "error": type(exc).__name__, "detail": str(exc)[:300]}
            print(f"{name} : {type(exc).__name__}", flush=True)
    execute("documents", lambda d: discover(d, args.download))
    if results["documents"]["status"] != "failed":
        execute("extraction", lambda d: extract(root / "documents/documents.json", d))
        if results["extraction"]["status"] != "failed":
            execute("industrial_embeddings", lambda d: embeddings(root / "extraction/figures.json", [], d))
            if results["industrial_embeddings"]["status"] == "measured":
                from l2_probe import run as probe
                execute("industrial_probe", lambda d: probe(root / "industrial_embeddings/embeddings.json", d))
                from l2_visual_probe import run as visual_probe
                visual_queries = PROJECT / "datasets/l2_visual_probe.json"
                available = {i["record"]["id"] for i in read_json(
                    root / "industrial_embeddings/embeddings.json")["image_vectors"]}
                if all(set(q["targets"]) <= available for q in read_json(visual_queries)):
                    execute("visual_probe", lambda d: visual_probe(
                        root / "industrial_embeddings/embeddings.json", visual_queries, d))
                else:
                    results["visual_probe"] = {"status": "blocked", "reason":
                        "Les figures de référence ne figurent pas dans ce corpus."}
    results["industrial_evaluation"] = {"status": "blocked", "reason":
        "Requêtes et pertinences industrielles indépendantes non validées ; aucun score de qualité industrielle."}
    execute("annotations", lambda d: annotate(PROJECT / "datasets/l2_a_valider.jsonl", d))
    execute("training", lambda d: gate(PROJECT / "datasets/l2_a_valider.jsonl", d))
    execute("vlm", lambda d: vlm(args.photo, d, args.real_vlm))
    execute("structured", structured)

    def fixtures(d):
        create(d)
        return {"status": "synthetic"}
    execute("fixture", fixtures)
    if results["fixture"]["status"] != "failed":
        def extract_fixture(d):
            value = extract(root / "fixture/fixtures.json", d)
            queries(d / "figures.json", d / "queries.json")
            return {"status": "synthetic", "n": len(value["figures"])}
        execute("fixture_extract", extract_fixture)
        if results["fixture_extract"]["status"] != "failed":
            execute("fixture_embeddings", lambda d: embeddings(root / "fixture_extract/figures.json",
                    read_json(root / "fixture_extract/queries.json"), d))
            if results["fixture_embeddings"]["status"] == "measured":
                execute("fixture_search", lambda d: retrieval(root / "fixture_embeddings/embeddings.json",
                        root / "fixture_extract/queries.json", d))
    execute("tests", test_suite)
    summary = {"run_id": args.run_id, "signature": signature, "stages": results,
               "production_modified": False, "training_authorized": False,
               "note": "Les fixtures sont synthétiques. Aucun accès en écriture à PostgreSQL."}
    report(root / "pipeline", "Bilan du pipeline L2", summary)
    print(root / "pipeline.md")
    if any(r["status"] == "failed" for r in results.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
