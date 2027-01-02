"""Fusion de listes multimodales sans comparaison de scores hétérogènes."""
import logging
import math
import os

log = logging.getLogger(__name__)
CLIP_DIM = 512


def validate_vector(vector, expected=CLIP_DIM):
    """Vérifie la dimension d'un vecteur individuel avant recherche ou insertion."""
    shape = getattr(vector, "shape", None)
    if shape is not None and len(shape) != 1:
        raise ValueError(f"Vecteur attendu en une dimension, forme reçue {shape}")
    if len(vector) != expected:
        raise ValueError(f"Dimension attendue {expected}, reçue {len(vector)}")
    return vector


def _identity(node):
    meta = node.metadata or {}
    if meta.get("figure_id"):
        return ("figure", str(meta["figure_id"]))
    path = meta.get("path")
    if path:
        return ("path", os.path.normcase(os.path.normpath(str(path))))
    # Ne pas fusionner toutes les entrées dépourvues de chemin.
    return ("node", node.node_id)


def fuse_ranked(lists, *, rank_constant=60, limit=4, weights=None):
    """RRF sur les rangs. Retourne les nœuds et leurs scores d'origine.

    Les listes sont déjà ordonnées par leur moteur. Le score d'origine du
    premier moteur reste disponible pour l'incertitude, jamais le score RRF.
    """
    if not math.isfinite(rank_constant) or rank_constant < 0 or limit < 1:
        raise ValueError("Paramètres RRF invalides")
    lists = list(lists)
    weights = [1.0] * len(lists) if weights is None else list(weights)
    if len(weights) != len(lists) or any(not math.isfinite(w) or w <= 0 for w in weights):
        raise ValueError("Poids RRF invalides")
    entries = {}
    for pairs, weight in zip(lists, weights):
        seen = set()
        for node, score in pairs:
            key = _identity(node)
            if key in seen:
                continue
            seen.add(key)
            if key not in entries:
                entries[key] = [0.0, node, score]
            entries[key][0] += weight / (rank_constant + len(seen))
    # Le tri stable départage les égalités par ordre d'apparition.
    ranked = sorted(entries.values(), key=lambda entry: -entry[0])
    return [(node, score) for _, node, score in ranked[:limit]]


def search_and_fuse(text_search, clip_search=None, *, image_search=None, rank_constant=60, limit=4,
                    text_weight=1.0, clip_weight=1.0, image_weight=1.0):
    """Exécute les branches indépendamment et conserve celle qui réussit."""
    lists, weights, errors = [], [], []
    for name, search, weight in (("BGE", text_search, text_weight),
                                 ("CLIP texte", clip_search, clip_weight),
                                 ("CLIP image", image_search, image_weight)):
        if search is None:
            continue
        try:
            pairs = list(search())
        except Exception as exc:
            log.warning("Recherche %s indisponible : %s", name, exc)
            errors.append(exc)
            continue
        lists.append(pairs)
        weights.append(weight)
    if not lists and errors:
        raise RuntimeError("Toutes les recherches multimodales ont échoué") from errors[0]
    return fuse_ranked(lists, rank_constant=rank_constant, limit=limit, weights=weights)
