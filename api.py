"""API REST du RAG multimodal : rôle d'accès et réponse structurée (Pydantic)."""
import os
from typing import List, Literal, Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from agent import ask_structured
from schemas import StructuredAnswer

app = FastAPI(title="MAINTiDOC API", version="0.3")


class Message(BaseModel):
    role: str
    content: str
    clarification_needed: bool = False


class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    history: Optional[List[Message]] = None
    # DÉMO : le rôle vient du client. À l'étape 4, il viendra d'une identité authentifiée côté serveur.
    role: Literal["public", "technicien", "responsable"] = "public"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=StructuredAnswer)
def ask(req: AskRequest):
    history = [m.model_dump() for m in req.history] if req.history else None
    try:
        return ask_structured(req.question, history, req.role)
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