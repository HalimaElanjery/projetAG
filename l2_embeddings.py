"""Encodage de staging isolé, modèles locaux uniquement, espaces séparés."""
import argparse
from contextlib import redirect_stdout
import json
import math
import os
from pathlib import Path
import subprocess
import sys

from l2_runtime import Monitor
from l2_stage_io import read_json, report
from model_paths import local_model

BGE = "BAAI/bge-m3"
CLIP = "sentence-transformers/clip-ViT-B-32"
RERANK = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"


def check_vector(vector, dimension):
    if len(vector) != dimension or not all(math.isfinite(float(x)) for x in vector):
        raise ValueError("Dimension ou valeurs du vecteur invalides.")
    norm = math.sqrt(sum(float(x) ** 2 for x in vector))
    if not .99 <= norm <= 1.01:
        raise ValueError("Vecteur non normalisé.")
    return vector


def worker():
    request = json.load(sys.stdin)
    with redirect_stdout(sys.stderr):
        mode = request["mode"]
        if mode == "bge":
            from llama_index.embeddings.huggingface import HuggingFaceEmbedding
            model = HuggingFaceEmbedding(model_name=local_model(BGE), local_files_only=True,
                                         embed_batch_size=2)
            vectors = model.get_text_embedding_batch(request["texts"])
            result = [check_vector(v, 1024) for v in vectors]
        elif mode == "clip":
            from sentence_transformers import SentenceTransformer
            from PIL import Image
            model = SentenceTransformer(local_model(CLIP), local_files_only=True, device="cpu")
            result = {"texts": [], "images": []}
            if request["texts"]:
                result["texts"] = [check_vector(v, 512) for v in model.encode(
                    request["texts"], normalize_embeddings=True, batch_size=2,
                    show_progress_bar=False).tolist()]
            for path in request["images"]:
                with Image.open(path) as image, image.convert("RGB") as rgb:
                    result["images"].append(check_vector(model.encode(
                        rgb, normalize_embeddings=True, show_progress_bar=False).tolist(), 512))
        elif mode == "rerank":
            from sentence_transformers import CrossEncoder
            from rerank import relevance_score
            selected = local_model(RERANK)
            if request.get("adapted"):
                from l2_stage_io import ROOT, confined
                selected = str(confined(ROOT, request["adapted"]))
            model = CrossEncoder(selected, local_files_only=True, device="cpu")
            result = [relevance_score(v) for v in model.predict(request["pairs"], batch_size=2,
                                                               show_progress_bar=False)]
        else:
            raise ValueError("Mode d'encodage inconnu.")
    json.dump(result, sys.stdout, allow_nan=False)


def encode(request):
    env = os.environ.copy()
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONUTF8="1",
               PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1", TOKENIZERS_PARALLELISM="false")
    with Monitor() as monitor:
        proc = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--worker"],
                              input=json.dumps(request), text=True, encoding="utf-8",
                              capture_output=True, env=env, timeout=600)
    if proc.returncode:
        raise RuntimeError("Encodeur local indisponible : " + proc.stderr[-700:])
    return json.loads(proc.stdout), monitor.result


def run(figures_path, queries, out):
    data = read_json(figures_path)
    texts = data["texts"][:32]
    figures = [f for f in data["figures"] if not f["duplicate_of"]][:12]
    if not texts or not figures:
        result = {"status": "blocked", "reason": "Textes et figures requis.",
                  "models": [], "text_vectors": [], "image_vectors": [], "query_vectors": {}}
    else:
        from l2_stage_io import confined
        root = Path(figures_path).parent
        images = [str(confined(root, f["image"])) for f in figures]
        photo_queries = [(i, str(confined(root, q["query_image"]))) for i, q in enumerate(queries)
                         if q.get("query_image")]
        questions = [q["question"] for q in queries]
        bge, bge_time = encode({"mode": "bge", "texts": [t["text"] for t in texts] + questions})
        clip, clip_time = encode({"mode": "clip", "texts": questions,
                                  "images": images + [path for _, path in photo_queries]})
        photo_vectors = {i: clip["images"][len(images) + j] for j, (i, _) in enumerate(photo_queries)}
        result = {"status": "measured", "models": {"bge": BGE, "clip": CLIP},
                  "text_vectors": [{"record": t, "vector": v} for t, v in zip(texts, bge)],
                  "image_vectors": [{"record": f, "vector": v} for f, v in zip(figures, clip["images"])],
                  "query_vectors": [{"id": q["id"], "bge": bge[len(texts) + i], "clip": clip["texts"][i],
                                     "photo": photo_vectors.get(i)}
                                    for i, q in enumerate(queries)],
                  "measurements": {"bge": bge_time, "clip": clip_time},
                  "truncated": {"texts": len(data["texts"]) > 32, "figures": len(data["figures"]) > 12}}
    report(Path(out) / "embeddings", "Embeddings de staging", result)
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        worker()
    else:
        p = argparse.ArgumentParser(description=__doc__)
        p.add_argument("--figures", required=True)
        p.add_argument("--queries", required=True)
        p.add_argument("--out", required=True)
        a = p.parse_args()
        run(a.figures, read_json(a.queries), Path(a.out))
