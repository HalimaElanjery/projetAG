"""Compare les rangs sans et avec cross-encoder sur un même pool local."""
import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path

from prepare_l2_dataset import read_jsonl, validate_reviewed
from rerank import relevance_score
from model_paths import local_model


def evaluation_rows(path, legacy=False):
    if legacy:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        return [{"id": r["id"], "question": r["question"], "role": r.get("role", "public"),
                 "relevant": [tuple(p) for p in r["pertinents"]]}
                for r in data if r.get("verifie") and r.get("pertinents")]
    data = validate_reviewed(read_jsonl(path))
    return [{"id": r["id"], "question": r["question"], "role": r.get("role", "public"),
             "relevant": [tuple(p) for p in r["expected_passages"]],
             "grades": {(c["document"], c["page"]): c["relevance_grade"]
                        for c in r["candidates"] if "relevance_grade" in c}}
            for r in data if r["split"] == "test"]


def unique_pages(pairs):
    seen, result = set(), []
    for node, score in pairs:
        key = (node.metadata.get("source"), int(node.metadata.get("page") or 0))
        if key[0] and key[1] > 0 and key not in seen:
            seen.add(key)
            result.append((key, node.get_content(), score))
    return result


def reorder(pool, model, question):
    if not pool:
        return []
    scores = model.predict([(question, text) for _, text, _ in pool],
                           batch_size=2, show_progress_bar=False)
    if len(scores) != len(pool):
        raise ValueError("Nombre de scores inattendu.")
    values = [relevance_score(s) for s in scores]
    return [pool[i][0] for i in sorted(range(len(pool)), key=lambda i: (-values[i], i))]


def recall_at(ranked, relevant, k=5):
    return len(set(ranked[:k]) & set(relevant)) / len(relevant) if relevant else 0.0


def precision_at(ranked, relevant, k=5):
    """Les positions absentes comptent comme non pertinentes."""
    return len(set(ranked[:k]) & set(relevant)) / k if k > 0 else 0.0


def graded_ndcg_at(ranked, grades, k=5):
    def dcg(values):
        return sum((2 ** grade - 1) / math.log2(i + 2) for i, grade in enumerate(values))
    ideal = dcg(sorted(grades.values(), reverse=True)[:k])
    return dcg([grades.get(key, 0) for key in ranked[:k]]) / ideal if ideal else 0.0


def retrieval_pool(question, role, mode, text_candidates):
    if mode == "text":
        return text_candidates(question, role, use_family=True)
    from agent import _search_clip_text_scored, _search_text_scored, detect_family, RRF_K
    from multimodal_search import search_and_fuse
    family = detect_family(question)
    if mode == "visual":
        return _search_clip_text_scored(question, role, family)
    return search_and_fuse(
        lambda: _search_text_scored(question, role, k=20, family=family),
        lambda: _search_clip_text_scored(question, role, family),
        rank_constant=RRF_K, limit=20)


def collect_worker():
    """Collecte les candidats dans un processus isolé des poids du reranker."""
    request = json.load(sys.stdin)
    with redirect_stdout(sys.stderr):
        from llama_index.vector_stores.postgres import PGVectorStore
        from unittest.mock import patch
        original = PGVectorStore.from_params
        with patch.object(PGVectorStore, "from_params",
                          side_effect=lambda **kw: original(**kw, perform_setup=False)):
            from eval_retrieval import candidates
        collected = []
        for row in request["rows"]:
            start = time.perf_counter()
            pool = unique_pages(retrieval_pool(row["question"], row["role"], request["mode"], candidates))
            collected.append({"pool": [(key, text, float(score) if score is not None else None)
                                       for key, text, score in pool],
                              "retrieval_ms": (time.perf_counter() - start) * 1000})
    json.dump(collected, sys.stdout, ensure_ascii=False)


def collect_pools(rows, mode):
    env = os.environ.copy()
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    result = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--collect"],
                            input=json.dumps({"rows": rows, "mode": mode}), capture_output=True,
                            text=True, encoding="utf-8", env=env, timeout=1800)
    if result.returncode:
        raise RuntimeError("Collecte des candidats impossible : " + result.stderr[-2000:])
    collected = json.loads(result.stdout)
    for item in collected:
        item["pool"] = [(tuple(key), text, score) for key, text, score in item["pool"]]
    return collected


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", required=True)
    p.add_argument("--legacy", action="store_true", help="Annotations historiques, provenance non confirmée")
    p.add_argument("--mode", choices=("text", "visual", "combined"), default="text",
                   help="Texte BGE, texte vers images CLIP, ou fusion des deux")
    p.add_argument("--initial", default="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
    p.add_argument("--adapted", help="Dossier local d'un modèle adapté")
    p.add_argument("--out", required=True, help="Nouveau fichier JSON de résultats")
    args = p.parse_args()
    rows = evaluation_rows(args.data, args.legacy)
    if not rows:
        p.error("Aucune question de test utilisable.")
    if Path(args.out).exists():
        p.error("Le fichier de sortie existe déjà.")
    # Les recherches de comparaison ne doivent créer ni modifier de tables.
    os.environ["PGOPTIONS"] = os.environ.get("PGOPTIONS", "") + " -c default_transaction_read_only=on"
    pools = collect_pools(rows, args.mode)
    from llama_index.vector_stores.postgres import PGVectorStore
    from unittest.mock import patch
    original = PGVectorStore.from_params
    with patch.object(PGVectorStore, "from_params",
                      side_effect=lambda **kw: original(**kw, perform_setup=False)):
        from eval_retrieval import ndcg_at, mrr_at
    from sentence_transformers import CrossEncoder
    models = {"initial": CrossEncoder(local_model(args.initial), local_files_only=True)}
    if args.adapted:
        models["adapted"] = CrossEncoder(args.adapted, local_files_only=True)
    results = []
    for row, collected in zip(rows, pools):
        pool = collected["pool"]
        timings = {"retrieval_ms": collected["retrieval_ms"]}
        ranks = {"without": [key for key, _, _ in pool]}
        for name, model in models.items():
            start = time.perf_counter()
            ranks[name] = reorder(pool, model, row["question"])
            timings[name + "_ms"] = (time.perf_counter() - start) * 1000
        relevant = set(row["relevant"])
        grades = row.get("grades") or {}
        metrics = {name: {"ndcg5": graded_ndcg_at(rank, grades, 5) if grades else ndcg_at(rank, relevant, 5),
                          "mrr10": mrr_at(rank, relevant, 10),
                          "recall5": recall_at(rank, relevant, 5), "precision5": precision_at(rank, relevant, 5),
                          "ranking": rank[:10]} for name, rank in ranks.items()}
        fingerprint = hashlib.sha256(json.dumps(pool, ensure_ascii=False, default=str).encode()).hexdigest()
        results.append({"id": row["id"], "question": row["question"], "pool_sha256": fingerprint,
                        "metrics": metrics, "timings_ms": timings})
    summary = {name: {metric: sum(r["metrics"][name][metric] for r in results) / len(results)
                       for metric in ("ndcg5", "mrr10", "recall5", "precision5")} for name in results[0]["metrics"]}
    report = {"dataset": args.data, "dataset_sha256": hashlib.sha256(Path(args.data).read_bytes()).hexdigest(),
              "legacy_labels": args.legacy, "initial": args.initial, "adapted": args.adapted,
              "family_filter": True, "retrieval_mode": args.mode, "n": len(results), "summary": summary,
              "mean_timings_ms": {key: sum(r["timings_ms"][key] for r in results) / len(results)
                                  for key in results[0]["timings_ms"]},
              "results": results}
    with Path(args.out).open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(summary, indent=2))
    if not args.adapted:
        print("Configuration adaptée non évaluée.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--collect"]:
        collect_worker()
    else:
        main()
