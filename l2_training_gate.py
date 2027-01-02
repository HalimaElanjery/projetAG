"""Préflight scientifique et matériel avant tout entraînement local coûteux."""
import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

from l2_embeddings import BGE, CLIP, RERANK
from l2_stage_io import report
from model_paths import local_model
from prepare_l2_dataset import read_jsonl, validate_reviewed


def model_cached(name):
    path = Path(local_model(name))
    if path.is_dir():
        return True
    try:
        from huggingface_hub import try_to_load_from_cache
        for filename in ("config.json", "modules.json"):
            value = try_to_load_from_cache(name, filename)
            if isinstance(value, str) and Path(value).is_file():
                return True
        return False
    except ImportError:
        return False


def check(path):
    rows = read_jsonl(path)
    human = [r for r in rows if r.get("status") == "verified"
             and r.get("annotation_origin") == "human_validated"]
    blockers = []
    if len(human) != sum(r.get("status") == "verified" for r in rows):
        blockers.append("Des lignes verified ne portent pas l’origine human_validated.")
    try:
        validate_reviewed(human, minimum=800)
    except ValueError as exc:
        blockers.append(str(exc))
    if len(human) > 1500:
        blockers.append("Plus de 1 500 exemples vérifiés.")
    splits = {s: sum(r.get("split") == s for r in human) for s in ("train", "validation", "test")}
    if not all(splits.values()):
        blockers.append("Les trois ensembles indépendants ne sont pas renseignés.")
    labels = {str(i): sum(c.get("relevance_grade", c.get("relevance")) == i
                         for r in human for c in r.get("candidates", [])) for i in range(3)}
    if not labels["0"] or not (labels["1"] or labels["2"]):
        blockers.append("Classes positives et négatives insuffisantes.")
    dependencies = {m: importlib.util.find_spec(m) is not None for m in
                    ("torch", "transformers", "sentence_transformers")}
    models = {name: model_cached(name) for name in (BGE, CLIP, RERANK)}
    if not all(dependencies.values()) or not models[RERANK]:
        blockers.append("Dépendance ou reranker local absent.")
    try:
        import psutil
        available = psutil.virtual_memory().available
    except ImportError:
        available = None
    if available is None or available < 4 * 1024**3:
        blockers.append("Mémoire disponible non mesurée ou inférieure à 4 Gio.")
    import shutil
    free = shutil.disk_usage(Path(path).resolve().parent).free
    if free < 2 * 1024**3:
        blockers.append("Moins de 2 Gio disponibles pour les sorties.")
    return {"status": "blocked" if blockers else "ready_for_authorization", "total": len(rows),
            "human_validated": len(human), "splits": splits, "labels": labels,
            "dependencies": dependencies, "local_models": models,
            "available_memory_bytes": available, "free_disk_bytes": free, "blockers": blockers,
            "note": "Seuils mémoire/disque prudents, pas une garantie de réussite."}


def run(path, out, authorize_training=False):
    result = check(path)
    if authorize_training and result["status"] == "ready_for_authorization":
        output = out / "modele_adapte"
        env = os.environ.copy()
        env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1",
                   OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
        proc = subprocess.run([sys.executable, "-B", "train_l2_reranker.py", "--data", str(path),
                               "--output", str(output), "--batch-size", "2", "--epochs", "1"], env=env)
        result["training_exit_code"] = proc.returncode
        result["status"] = "trained" if proc.returncode == 0 else "training_failed"
        if proc.returncode == 0:
            from l2_training_eval import evaluate
            evaluate(path, output, out)
    else:
        result["training"] = "non exécuté"
    report(out / "entrainement", "Préconditions du fine-tuning", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--authorize-training", action="store_true", help="Accord explicite pour cet entraînement coûteux")
    a = p.parse_args()
    run(a.data, Path(a.out), a.authorize_training)
