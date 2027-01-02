"""Configuration commune : base PGVector, modèle d'embeddings texte, CLIP (chargé à la demande)."""
from llama_index.vector_stores.postgres import PGVectorStore
import logging
import os
import gc
import threading
import json
import subprocess
import sys
import base64
from pathlib import Path
from model_paths import local_model
from db_config import DB

# Embeddings texte (texte, tableaux, descriptions de figures) : 1024 dimensions
LOW_MEMORY = os.getenv("MAINTIDOC_LOW_MEMORY", "1") == "1"
_worker_slot = threading.BoundedSemaphore(1)


def run_model_worker(request):
    """Exécute un encodeur local isolé sans écrire les entrées sur disque."""
    env = os.environ.copy()
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               PYTHONDONTWRITEBYTECODE="1")
    threads = os.getenv("MAINTIDOC_MODEL_THREADS", "2")
    env.update(OPENBLAS_NUM_THREADS=threads, OMP_NUM_THREADS=threads, MKL_NUM_THREADS=threads)
    worker = Path(__file__).with_name("model_worker.py")
    with _worker_slot:
        result = subprocess.run(
            [sys.executable, "-B", str(worker)],
            input=json.dumps(request), text=True, encoding="utf-8",
            capture_output=True, timeout=int(os.getenv("MODEL_WORKER_TIMEOUT", "300")),
            env=env, check=False,
        )
    if result.returncode:
        raise RuntimeError(f"Encodeur local indisponible (code {result.returncode}).")
    return json.loads(result.stdout)["scores" if request.get("operation") == "rerank" else "embedding"]


def encode_photo(image):
    """Encode une photo en CLIP standard, dans le même espace que l'index."""
    from multimodal_search import validate_vector
    if LOW_MEMORY:
        from photo_analysis import _image_bytes
        data = base64.b64encode(_image_bytes(image)).decode("ascii")
        vector = run_model_worker({"operation": "clip_image", "image": data})
    else:
        with image.convert("RGB") as rgb:
            vector = get_clip().encode(rgb, normalize_embeddings=True).tolist()
    return validate_vector(vector)


class LazyTextEmbedding:
    """Charge BGE-M3 à la demande et libère ses poids entre étapes."""
    def __init__(self):
        self._model = None
        self._lock = threading.RLock()

    def _call(self, method, *args, **kwargs):
        with self._lock:
            if self._model is None:
                from llama_index.embeddings.huggingface import HuggingFaceEmbedding
                self._model = HuggingFaceEmbedding(
                    model_name=local_model("BAAI/bge-m3"), local_files_only=True)
            return getattr(self._model, method)(*args, **kwargs)

    def get_query_embedding(self, *args, **kwargs):
        if LOW_MEMORY and self._model is None and len(args) == 1 and not kwargs:
            # Un processus court rend les allocations natives à Windows.
            vector = run_model_worker({"query": args[0]})
            if len(vector) != 1024:
                raise ValueError("Dimension BGE inattendue.")
            return vector
        return self._call("get_query_embedding", *args, **kwargs)

    def get_text_embedding(self, *args, **kwargs):
        return self._call("get_text_embedding", *args, **kwargs)

    def get_text_embedding_batch(self, *args, **kwargs):
        return self._call("get_text_embedding_batch", *args, **kwargs)

    def release(self):
        # Recharger BGE-M3 à chaque requête peut épuiser la mémoire virtuelle
        # Windows. Le garder chargé par défaut, même en mode mémoire réduite.
        if LOW_MEMORY and os.getenv("MAINTIDOC_RELEASE_BGE", "0") == "1":
            with self._lock:
                self._model = None
            gc.collect()


text_embed = LazyTextEmbedding()

# CLIP (texte ET images) : 512 dimensions. Chargé seulement quand il sert, pour économiser la RAM.
_clip = None
_clip_text = None


def release_clip():
    """Libère les encodeurs CLIP en mode mémoire réduite."""
    global _clip, _clip_text
    if LOW_MEMORY:
        _clip = _clip_text = None
        gc.collect()


def get_clip():
    global _clip
    if _clip is None:
        from sentence_transformers import SentenceTransformer
        _clip = SentenceTransformer(local_model("sentence-transformers/clip-ViT-B-32"), local_files_only=True)
    return _clip


def get_clip_text():
    """Encodeur textuel aligné sur les images CLIP existantes.

    Le modèle multilingue est utilisé uniquement s'il est déjà en cache.
    En son absence, conserver l'encodeur standard pour les anciens index.
    """
    global _clip_text
    if _clip_text is None:
        if os.getenv("CLIP_TEXT_MULTILINGUAL", "1") == "1":
            try:
                from sentence_transformers import SentenceTransformer
                candidate = SentenceTransformer(
                    "sentence-transformers/clip-ViT-B-32-multilingual-v1", local_files_only=True)
                if candidate.get_embedding_dimension() != 512:
                    raise ValueError("Dimension textuelle CLIP différente de 512")
                _clip_text = candidate
            except Exception as exc:
                logging.getLogger(__name__).warning(
                    "CLIP multilingue local indisponible, repli standard : %s", exc)
        if _clip_text is None:
            _clip_text = get_clip()
    return _clip_text


# Deux tables PGVector (préfixe "data_" ajouté automatiquement par LlamaIndex)
_store_options = {"perform_setup": False} if os.getenv("MAINTIDOC_DB_READONLY") == "1" else {}
text_store = PGVectorStore.from_params(**DB, table_name="text_chunks", embed_dim=1024, **_store_options)
clip_store = PGVectorStore.from_params(**DB, table_name="images_clip", embed_dim=512, **_store_options)
