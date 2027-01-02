"""Modèles Pydantic des sorties structurées : réponse, citations, incertitude, clarification."""
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, model_validator


class Citation(BaseModel):
    document: str
    version: str = "1.0"
    page: int
    access: str = "public"

    def label(self) -> str:
        return f"{self.document} v{self.version} p.{self.page}"


class StructuredAnswer(BaseModel):
    answer: str
    citations: List[Citation] = Field(default_factory=list)
    uncertainty: Literal["faible", "moyenne", "elevee"]
    clarification_needed: bool = False
    clarification_question: Optional[str] = None
    mode: str
    role: str
    images: List[str] = Field(default_factory=list)
    best_score: Optional[float] = None   # score de similarité du meilleur passage (transparence)

    @model_validator(mode="after")
    def _coherence(self):
        if self.clarification_needed and not self.clarification_question:
            raise ValueError("clarification_question est requise quand clarification_needed est vrai")
        if self.uncertainty == "faible" and not self.citations:
            raise ValueError("une incertitude faible exige au moins une citation")
        return self


class VisualObservation(BaseModel):
    """Observations visuelles proposées par le VLM, sans diagnostic confirmé."""
    observations: List[str] = Field(default_factory=list)
    family: Literal["pompe", "compresseur", "indetermine"] = "indetermine"
    uncertain: bool = True


class PhotoAnswer(StructuredAnswer):
    """Sépare les observations visuelles des citations documentaires."""
    visual_observations: List[str] = Field(default_factory=list)
    visual_family: Literal["pompe", "compresseur", "indetermine"] = "indetermine"
