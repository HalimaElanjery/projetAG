"""Reranker (cross-encoder) : réordonne les candidats d'une recherche, sans changer leurs scores.

Variable d'environnement : RERANK_MODEL (défaut : cross-encoder/mmarco-mMiniLMv2-L12-H384-v1).
Chargement paresseux : le modèle n'occupe de la RAM que s'il sert.
"""
import os

RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
_model = None


def get_reranker():
    global _model
    if _model is None:
        from sentence_transformers import CrossEncoder
        _model = CrossEncoder(RERANK_MODEL)
    return _model


def rerank(question, pairs):
    """pairs : [(nœud, score)] -> même liste réordonnée par pertinence (scores d'origine conservés)."""
    if not pairs:
        return pairs
    model = get_reranker()
    scores = model.predict([(question, n.get_content()) for n, _ in pairs], show_progress_bar=False)
    order = sorted(range(len(pairs)), key=lambda i: -float(scores[i]))
    return [pairs[i] for i in order]