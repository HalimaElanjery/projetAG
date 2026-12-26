"""API REST du RAG multimodal avec rôle d'accès."""
import os
from typing import List, Literal, Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from agent import ask_full

app = FastAPI(title="MAINTiDOC API", version="0.2")


class Message(BaseModel):
    role: str
    content: str


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    history: Optional[List[Message]] = None
    # DÉMO : le rôle vient du client. À l'étape 4, il viendra d'une identité authentifiée côté serveur.
    role: Literal["public", "technicien", "responsable"] = "public"


class AskResponse(BaseModel):
    answer: str
    mode: str
    sources: List[str]
    refs: List[str]
    images: List[str]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    history = [m.model_dump() for m in req.history] if req.history else None
    try:
        return ask_full(req.question, history, req.role)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur de traitement : {e}")


@app.get("/image")
def image(path: str):
    """Retourne une figure indexée (uniquement dans data/images)."""
    full = os.path.abspath(path)
    allowed = os.path.abspath("data/images")
    if not full.startswith(allowed + os.sep) or not os.path.isfile(full):
        raise HTTPException(status_code=404, detail="Image introuvable")
    return FileResponse(full)