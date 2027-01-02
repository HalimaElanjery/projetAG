"""Reranker (cross-encoder) : réordonne les candidats d'une recherche, sans changer leurs scores.

Variable d'environnement : RERANK_MODEL (défaut : cross-encoder/mmarco-mMiniLMv2-L12-H384-v1).
Chargement paresseux : le modèle n'occupe de la RAM que s'il sert.
"""
import logging
import gc
import math
import os
import threading
from model_paths import local_model

log = logging.getLogger(__name__)

RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
RERANK_ENABLED = os.getenv("RERANK_ENABLED", "1") == "1"
RERANK_CANDIDATES = int(os.getenv("RERANK_CANDIDATES", "12"))
RERANK_BATCH_SIZE = int(os.getenv("RERANK_BATCH_SIZE", "8"))
RERANK_ISOLATED = os.getenv("RERANK_ISOLATED", os.getenv("MAINTIDOC_LOW_MEMORY", "1")) == "1"
_model = None
_load_error = None
_load_lock = threading.Lock()


def release_reranker():
    """Libère le modèle après classement en mode mémoire réduite."""
    global _model
    if os.getenv("MAINTIDOC_LOW_MEMORY", "1") == "1":
        with _load_lock:
            _model = None
        gc.collect()


def relevance_score(value):
    """Convertit un score scalaire ou les deux logits du modèle entraîné."""
    if hasattr(value, "tolist"):
        value = value.tolist()
    if isinstance(value, (list, tuple)):
        if len(value) == 1:
            value = value[0]
        elif len(value) == 2:
            value = float(value[1]) - float(value[0])
        else:
            raise ValueError("Nombre de logits invalide.")
    score = float(value)
    if not math.isfinite(score):
        raise ValueError("Score de pertinence non fini.")
    return score


def get_reranker():
    global _model, _load_error
    with _load_lock:
        if _load_error is not None:
            raise RuntimeError(f"Reranker local indisponible : {_load_error}")
        if _model is None:
            try:
                from sentence_transformers import CrossEncoder
                _model = CrossEncoder(local_model(RERANK_MODEL), local_files_only=True)
            except Exception as exc:
                _load_error = str(exc)
                raise RuntimeError("Chargement local du reranker impossible") from exc
    return _model


def rerank(question, pairs):
    """pairs : [(nœud, score)] -> même liste réordonnée par pertinence (scores d'origine conservés)."""
    if not pairs:
        return pairs
    inputs = [(question, n.get_content()) for n, _ in pairs]
    if RERANK_ISOLATED:
        # Le processus court libère les allocations natives avant la génération Ollama.
        from common import run_model_worker
        scores = run_model_worker({"operation": "rerank", "pairs": inputs,
                                   "batch_size": min(RERANK_BATCH_SIZE, 2)})
    else:
        model = get_reranker()
        scores = model.predict(inputs, batch_size=RERANK_BATCH_SIZE, show_progress_bar=False)
    if len(scores) != len(pairs):
        raise ValueError("Scores de reranking invalides")
    values = [relevance_score(s) for s in scores]
    order = sorted(range(len(pairs)), key=lambda i: -values[i])
    return [pairs[i] for i in order]


def rerank_with_fallback(question, pairs, *, enabled=RERANK_ENABLED,
                         candidates=RERANK_CANDIDATES, top_k=None):
    """Réordonne un préfixe borné et conserve les scores et nœuds d'origine.

    En cas d'échec, restitue exactement l'ordre d'entrée, puis applique top_k.
    """
    pairs = list(pairs)
    if top_k is not None and top_k < 1:
        raise ValueError("top_k doit être positif")
    if not enabled or not pairs:
        return pairs[:top_k]
    if candidates < 1 or RERANK_BATCH_SIZE < 1:
        log.warning("Configuration de reranking invalide, classement initial conservé")
        return pairs[:top_k]
    pool = pairs[:candidates]
    try:
        ranked = rerank(question, pool) + pairs[len(pool):]
    except Exception as exc:
        log.warning("Reranking indisponible, classement initial conservé : %s", exc)
        ranked = pairs
    finally:
        release_reranker()
    return ranked[:top_k]
