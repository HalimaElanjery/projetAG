"""API REST du RAG multimodal : rôle d'accès et réponse structurée (Pydantic)."""
import json
import os
import re
import logging
import secrets
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import List, Literal, Optional
from pathlib import Path
from fastapi import FastAPI, HTTPException, File, Form, Header, UploadFile
from io import BytesIO
from PIL import Image, UnidentifiedImageError
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from agent import ask_structured, ask_photo
from schemas import StructuredAnswer, PhotoAnswer

@asynccontextmanager
async def lifespan(_app):
    yield
    _close_ticket_workflow()


app = FastAPI(title="MAINTiDOC API", version="0.3", lifespan=lifespan)
log = logging.getLogger(__name__)


class Message(BaseModel):
    role: str
    content: str
    clarification_needed: bool = False


class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    history: Optional[List[Message]] = None
    # DÉMO : le rôle vient du client. À l'étape 4, il viendra d'une identité authentifiée côté serveur.
    role: Literal["public", "technicien", "responsable"] = "public"


class AgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(..., min_length=5, max_length=1000)


class AgentDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approved: StrictBool
    content_hash: str = Field(..., min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")


class AgentRequestView(BaseModel):
    thread_id: str
    paused: bool
    status: str
    message: str = ""
    error: Optional[str] = None
    draft: Optional[dict] = None
    content_hash: Optional[str] = None
    ticket: Optional[dict] = None
    history: List[dict] = Field(default_factory=list)
    open_tickets: List[dict] = Field(default_factory=list)
    docs: List[dict] = Field(default_factory=list)


@lru_cache(maxsize=1)
def _ticket_workflow():
    """Garde le checkpointer du workflow vivant entre les requêtes du processus API."""
    from workflow import TicketWorkflow, default_retriever
    return TicketWorkflow(
        retriever=default_retriever,
        checkpoint_path=os.getenv("MAINT_WORKFLOW_DB_PATH", "data/maintenance_workflow.sqlite"),
    )


def _close_ticket_workflow():
    cache_info = getattr(_ticket_workflow, "cache_info", None)
    if cache_info is not None and cache_info().currsize:
        _ticket_workflow().close()
        _ticket_workflow.cache_clear()


def _authenticated_maintenance_user(authorization):
    """Résout un bearer token configuré côté serveur vers une identité de maintenance."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentification Bearer requise.",
                            headers={"WWW-Authenticate": "Bearer"})
    from identity_provider import identity_provider
    if os.getenv("MAINT_IDENTITY_PROVIDER", "demo") in ("demo", "configured"):
        raw = os.getenv("MAINT_API_TOKENS", "").strip()
        if not raw:
            raise HTTPException(status_code=503, detail="Authentification maintenance non configurée.")
        try:
            token_users = json.loads(raw)
        except ValueError as exc:
            raise HTTPException(status_code=503, detail="Configuration d'authentification maintenance invalide.") from exc
        if (not isinstance(token_users, dict) or not token_users
                or any(not isinstance(token, str) or not token.isascii() or len(token) < 32
                       for token in token_users)):
            raise HTTPException(status_code=503, detail="Configuration d'authentification maintenance invalide.")
    supplied = authorization[7:]
    if not supplied.isascii():
        raise HTTPException(status_code=401, detail="Jeton d'authentification invalide.")
    try:
        principal = identity_provider().authenticate(supplied)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Fournisseur d'identité indisponible.") from exc
    if principal is None:
        raise HTTPException(status_code=401, detail="Jeton d'authentification invalide.",
                            headers={"WWW-Authenticate": "Bearer"})
    if principal.role == "public":
        raise HTTPException(status_code=403, detail="Aucun droit de maintenance n'est associé à ce jeton.")
    return principal.user_id


def _authorized_role(requested_role, authorization):
    """Le client ne peut pas s'attribuer un rôle documentaire privilégié."""
    if not authorization:
        if requested_role == "public":
            return "public"
        raise HTTPException(status_code=401, detail="Un jeton Bearer est requis pour ce rôle.",
                            headers={"WWW-Authenticate": "Bearer"})
    user_id = _authenticated_maintenance_user(authorization)
    from identity_provider import identity_provider
    actual_role = identity_provider().resolve(user_id).role
    if requested_role != actual_role:
        raise HTTPException(status_code=403, detail="Le rôle demandé ne correspond pas à l'identité authentifiée.")
    return actual_role


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/identity")
def identity(authorization: Optional[str] = Header(None)):
    user_id = _authenticated_maintenance_user(authorization)
    from identity_provider import identity_provider
    return {"user_id": user_id, "role": identity_provider().resolve(user_id).role}


@app.get("/maintenance/equipment/{equipment_id}/{kind}")
def maintenance_read(equipment_id: str, kind: Literal["history", "tickets"],
                     authorization: Optional[str] = Header(None)):
    """Lecture MCP sous l'identité authentifiée et les ACL du serveur."""
    user_id = _authenticated_maintenance_user(authorization)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", equipment_id):
        raise HTTPException(status_code=422, detail="Identifiant d'équipement invalide.")
    from mcp_client import MaintenanceClient
    client = MaintenanceClient(user_id)
    result = (client.get_equipment_history(equipment_id) if kind == "history"
              else client.get_open_tickets(equipment_id))
    if not result.get("ok"):
        code = 403 if result.get("error") in ("forbidden", "equipment_forbidden", "unauthorized") else 503
        raise HTTPException(status_code=code, detail="Lecture de maintenance refusée ou indisponible.")
    return result


@app.post("/ask", response_model=StructuredAnswer)
def ask(req: AskRequest, authorization: Optional[str] = Header(None)):
    role = _authorized_role(req.role, authorization)
    history = [m.model_dump() for m in req.history] if req.history else None
    try:
        return ask_structured(req.question, history, role)
    except Exception as exc:
        log.error("Échec du traitement /ask (%s)", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Erreur interne pendant le traitement de la question.") from exc


@app.post("/agent/requests", response_model=AgentRequestView)
def start_agent_request(req: AgentRequest, authorization: Optional[str] = Header(None)):
    """Démarre une demande de maintenance avec une identité authentifiée côté serveur."""
    user_id = _authenticated_maintenance_user(authorization)
    try:
        return _ticket_workflow().start(user_id, req.question)
    except Exception as exc:
        log.error("Échec de création du dossier agentique (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Le workflow de maintenance est indisponible.") from exc


@app.get("/agent/requests/{thread_id}", response_model=AgentRequestView)
def get_agent_request(thread_id: str, authorization: Optional[str] = Header(None)):
    """Retourne l'état d'une demande uniquement à son propriétaire authentifié."""
    user_id = _authenticated_maintenance_user(authorization)
    try:
        state = _ticket_workflow().view_for_user(thread_id, user_id)
    except Exception as exc:
        log.error("Échec de lecture du dossier agentique (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Le workflow de maintenance est indisponible.") from exc
    if state is None:
        raise HTTPException(status_code=404, detail="Demande introuvable.")
    return state


@app.post("/agent/requests/{thread_id}/decision", response_model=AgentRequestView)
def decide_agent_request(thread_id: str, req: AgentDecision,
                         authorization: Optional[str] = Header(None)):
    """Reprend un workflow après une décision explicite du propriétaire authentifié."""
    user_id = _authenticated_maintenance_user(authorization)
    workflow = _ticket_workflow()
    if workflow.view_for_user(thread_id, user_id) is None:
        raise HTTPException(status_code=404, detail="Demande introuvable.")
    try:
        result = workflow.decide(thread_id, req.approved, user_id, req.content_hash)
    except Exception as exc:
        log.error("Échec de décision du dossier agentique (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="La décision n'a pas pu être traitée.") from exc
    if result.get("error") == "content_mismatch":
        raise HTTPException(status_code=409, detail="Le brouillon approuvé a changé.")
    if result.get("error") == "not_awaiting_approval":
        raise HTTPException(status_code=409, detail="Aucune approbation n'est actuellement attendue.")
    return result


@app.post("/ask-photo", response_model=PhotoAnswer)
def ask_photo_upload(
    photo: UploadFile = File(...),
    question: str = Form("", max_length=1000),
    visual_description: str = Form("", max_length=1000),
    equipment_reference: str = Form("", max_length=64),
    role: Literal["public", "technicien", "responsable"] = Form("public"),
    authorization: Optional[str] = Header(None),
):
    """Analyse une photographie en mémoire, avec description manuelle facultative."""
    role = _authorized_role(role, authorization)
    equipment_reference = equipment_reference.strip()
    if equipment_reference and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", equipment_reference):
        raise HTTPException(status_code=422, detail="Référence d'équipement invalide.")
    if equipment_reference:
        question = f"{question}\nRéférence déclarée par l'utilisateur : {equipment_reference}.".strip()
    limit = int(os.getenv("PHOTO_MAX_BYTES", str(10 * 1024 * 1024)))
    filename_suffix = Path(photo.filename or "").suffix.lower()
    expected = {".jpg": ("JPEG", "image/jpeg"), ".jpeg": ("JPEG", "image/jpeg"),
                ".png": ("PNG", "image/png"), ".webp": ("WEBP", "image/webp")}
    if filename_suffix not in expected:
        raise HTTPException(status_code=415, detail="Format de photographie non pris en charge.")
    actual_format, expected_mime = expected[filename_suffix]
    if (photo.content_type or "").split(";", 1)[0].strip().lower() != expected_mime:
        raise HTTPException(status_code=415, detail="Le type MIME ne correspond pas au format autorisé.")
    data = photo.file.read(limit + 1)
    if not data or len(data) > limit:
        raise HTTPException(status_code=413 if data else 400, detail="Photographie vide ou trop volumineuse.")
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format != actual_format:
                raise ValueError("Format non pris en charge")
            max_pixels = int(os.getenv("PHOTO_MAX_PIXELS", "20000000"))
            if max_pixels < 1 or image.width * image.height > max_pixels:
                raise ValueError("Dimensions excessives")
            image.load()
            decoded = image.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(status_code=400, detail="Photographie illisible ou format non pris en charge.") from exc
    try:
        if visual_description.strip():
            return ask_photo(decoded, question, role, visual_description)
        return ask_photo(decoded, question, role)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Analyse photographique indisponible.") from exc
    finally:
        decoded.close()


@app.get("/image")
def image(path: str, role: Literal["public", "technicien", "responsable"] = "public",
          authorization: Optional[str] = Header(None)):
    """Retourne uniquement une figure indexée accessible au rôle authentifié."""
    role = _authorized_role(role, authorization)
    from image_access import authorized_image
    try:
        full = authorized_image(path, role)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Accès aux figures indisponible.") from exc
    if full is None:
        raise HTTPException(status_code=404, detail="Image introuvable")
    return FileResponse(full)
