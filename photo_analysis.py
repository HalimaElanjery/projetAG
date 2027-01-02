"""Analyse documentaire d'une image PIL déjà décodée, conservée en mémoire."""
from io import BytesIO
import json
import logging
import re
from functools import lru_cache

import ollama
from PIL import Image, ImageOps
from pydantic import ValidationError

from schemas import VisualObservation
from vlm_config import VLM_IMAGE_MAX_SIDE, VLM_KEEP_ALIVE, VLM_MODEL, VLM_TIMEOUT, generation_options


logger = logging.getLogger(__name__)

# Les VLM locaux peuvent transcrire une plaque de façon erronée. Les références
# doivent être saisies ou confirmées par le technicien avant usage documentaire.
_IDENTIFIER_CLAIM = re.compile(
    r"inscription|marquage|plaque|étiquette|etiquette|référence|reference|"
    r"numéro de série|numero de serie|\b[a-z]{1,5}[- ]?\d{2,}\b", re.IGNORECASE)
_DIAGNOSIS_CLAIM = re.compile(
    r"\b(?:panne|défaillance|défaillant|cavitation|surchauffe|"
    r"pression\s+(?:de|à|du|est)|température\s+(?:de|est)|"
    r"doit\s+être|procédure|remplacer)\b", re.IGNORECASE)
_PROPERTY_CLAIM = re.compile(
    r"\ben\s+(?:métal|metal|bois|acier|aluminium|plastique|fonte)\b|"
    r"\b(?:rotor|stator|turbine)\b|"
    r"\b(?:est|sont)\s+(?:fixé[eés]*|connecté[eés]*|monté[eés]*)\b", re.IGNORECASE)


def _safe_observations(items):
    """Écarte les identifiants, diagnostics et répétitions textuelles non vérifiés."""
    safe, seen = [], set()
    for item in items:
        text = " ".join(item.split())
        # Deux repères numérotés ne rendent pas distincte une même description.
        comparable = re.sub(r"^(?:le |la |l['’])?(?:composant|élément|element) "
                            r"(?:numéroté|numerote|n[°o])\s*\d+\s+", "", text.casefold())
        key = re.sub(r"[^\w]+", " ", comparable).strip()
        if (not key or key in seen or re.search(r"\b(?:semble|semblent|probablement|peut[- ]être|supposé[es]*)\b", text, re.I)
                or _IDENTIFIER_CLAIM.search(text)
                or _DIAGNOSIS_CLAIM.search(text) or _PROPERTY_CLAIM.search(text)
                or len(safe) >= 5):
            continue
        seen.add(key)
        safe.append(text)
    return safe


def _filter_observation(observation):
    safe = _safe_observations(observation.observations)
    family_supported = (observation.family != "indetermine" and any(
        re.search(r"\b" + re.escape(observation.family) + r"\b", item, re.I) for item in safe))
    if len(safe) != len(observation.observations):
        logger.warning("Observations VLM écartées, confirmation humaine requise.")
    return observation.model_copy(update={
        "observations": safe, "family": observation.family if family_supported else "indetermine",
        "uncertain": observation.uncertain or not bool(safe)
                     or len(safe) != len(observation.observations) or not family_supported})


@lru_cache(maxsize=1)
def _ollama_client():
    """Réutilise un client et applique un délai réseau configurable."""
    return ollama.Client(timeout=VLM_TIMEOUT)


def _image_bytes(image):
    """Encode une copie orientée et bornée sans modifier la photographie reçue."""
    if VLM_IMAGE_MAX_SIDE < 1:
        raise ValueError("Dimension VLM maximale invalide.")
    with ImageOps.exif_transpose(image) as oriented:
        with oriented.convert("RGB") as rgb:
            rgb.thumbnail((VLM_IMAGE_MAX_SIDE, VLM_IMAGE_MAX_SIDE), Image.Resampling.LANCZOS)
            with BytesIO() as buffer:
                rgb.save(buffer, format="JPEG", quality=90)
                return buffer.getvalue()


def observe_photo(image):
    """Retourne une observation validée, ou None avec un diagnostic journalisé."""
    # Un cadre uniforme ne contient aucun détail visuel exploitable. Certains
    # VLM lui attribuent pourtant une famille et des composants inexistants.
    with image.convert("RGB") as rgb:
        if all(low == high for low, high in rgb.getextrema()):
            return VisualObservation(observations=[], family="indetermine", uncertain=True)
    prompt = (
        "Réponds uniquement avec un objet JSON valide contenant les clés "
        "observations, family et uncertain. Dans observations, fournis une liste "
        "d'au maximum cinq descriptions courtes portant sur des éléments visuellement "
        "distincts. Ne répète aucune information déjà mentionnée. Privilégie les "
        "composants différents, les connexions et les "
        "détails visuels réellement présents. Retourne moins de cinq observations "
        "si moins de cinq éléments distincts sont discernables. N'invente aucun "
        "composant ni aucune caractéristique technique et n'ajoute aucune supposition "
        "qui ne soit pas directement justifiée par l'image. Décris l'apparence "
        "visible sans affirmer la matière, une fixation ou une connexion cachée. "
        "Ne déduis pas de support ou de composant hors champ. N'invente aucune "
        "référence de modèle ni panne. Ne transcris aucun texte, numéro ou plaque. "
        "Utilise une liste vide uniquement si aucun élément n'est "
        "discernable. Pour family, indique pompe ou compresseur seulement si cette "
        "famille est clairement identifiable, sinon indetermine. Mets uncertain à "
        "true en cas de doute. N'ajoute aucun texte hors du JSON."
    )
    try:
        image_data = _image_bytes(image)
        response = _ollama_client().chat(
            model=VLM_MODEL,
            keep_alive=VLM_KEEP_ALIVE,
            format=VisualObservation.model_json_schema(),
            options=generation_options(),
            messages=[{"role": "user", "content": prompt, "images": [image_data]}],
        )
        done_reason = (response.get("done_reason") if isinstance(response, dict)
                       else getattr(response, "done_reason", None))
        if done_reason == "length":
            logger.warning("Réponse VLM tronquée (modèle=%s)", VLM_MODEL)
            return None
        message = response.get("message") if isinstance(response, dict) else getattr(response, "message", None)
        content = message.get("content") if isinstance(message, dict) else getattr(message, "content", None)
        if not isinstance(content, str) or not content.strip():
            logger.warning("Réponse VLM vide ou mal formée (modèle=%s)", VLM_MODEL)
            return None
        try:
            payload = json.loads(content)
        except (json.JSONDecodeError, TypeError):
            logger.warning("JSON VLM invalide (modèle=%s)", VLM_MODEL)
            return None
        try:
            observation = VisualObservation.model_validate(payload)
            return _filter_observation(observation)
        except ValidationError:
            logger.warning("JSON VLM incompatible avec VisualObservation (modèle=%s)", VLM_MODEL)
            return None
    except Exception as exc:
        error_name = type(exc).__name__.lower()
        if isinstance(exc, TimeoutError) or "timeout" in error_name:
            logger.error("Délai d'attente dépassé pendant l'appel VLM (modèle=%s)", VLM_MODEL)
        elif "connect" in error_name or "connection" in error_name:
            logger.error("Connexion Ollama impossible (modèle=%s, erreur=%s)", VLM_MODEL, type(exc).__name__)
        elif isinstance(exc, getattr(ollama, "ResponseError", ())):
            response = getattr(exc, "response", None)
            body = None
            if response is not None:
                body = getattr(response, "text", None)
                if body is None:
                    body = getattr(response, "content", None)
                if isinstance(body, bytes):
                    body = body.decode("utf-8", errors="replace")
            detail = getattr(exc, "error", None)
            if not detail:
                detail = str(exc)
            # A server error body is useful for diagnosis, but never log a long
            # base64-like payload if a server happens to echo request data.
            safe_detail = re.sub(r"[A-Za-z0-9+/]{256,}={0,2}", "[contenu base64 omis]", str(detail))
            safe_body = re.sub(r"[A-Za-z0-9+/]{256,}={0,2}", "[contenu base64 omis]", str(body)) if body else None
            logger.error(
                "Erreur Ollama ResponseError (classe=%s, modèle=%s, code_http=%s, erreur=%s, corps=%s)",
                type(exc).__name__, VLM_MODEL, getattr(exc, "status_code", None),
                safe_detail, safe_body,
            )
        else:
            logger.error("Échec de l'appel VLM (modèle=%s, erreur=%s)", VLM_MODEL, type(exc).__name__)
        return None
