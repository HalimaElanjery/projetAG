"""Tests des sorties structurées : python test_structured.py
Affiche aussi les scores de similarité, pour calibrer SEUIL_FAIBLE et SEUIL_MOYENNE."""
import sys
from pydantic import ValidationError
from schemas import Citation, StructuredAnswer
from agent import (is_vague, compute_uncertainty, equipment_clarification, _search_text_scored,
                   detect_family, ask_structured, SEUIL_FAIBLE, SEUIL_MOYENNE)

results = []


def check(name, ok):
    results.append(ok)
    print(("PASS  " if ok else "FAIL  ") + name)


def best(pairs):
    sc = [s for _, s in pairs if s is not None]
    return max(sc) if sc else None


# --- Schéma ---
try:
    StructuredAnswer(answer="x", uncertainty="faible", mode="m", role="public")
    check("faible sans citation est refusé", False)
except ValidationError:
    check("faible sans citation est refusé", True)
try:
    StructuredAnswer(answer="x", uncertainty="elevee", clarification_needed=True, mode="m", role="public")
    check("clarification sans question est refusée", False)
except ValidationError:
    check("clarification sans question est refusée", True)
ok = StructuredAnswer(answer="x", uncertainty="faible", mode="m", role="public",
                      citations=[Citation(document="a.pdf", version="1.0", page=1)])
check("réponse valide acceptée", ok.citations[0].label() == "a.pdf v1.0 p.1")

# --- Questions vagues ---
check("« Peux-tu détailler ? » est vague", is_vague("Peux-tu détailler ?"))
check("question précise non vague", not is_vague("Quel est l'intervalle de graissage de la pompe P-200 ?"))
check("« Explique le multi-head attention » non vague", not is_vague("Explique le multi-head attention"))
r = ask_structured("Peux-tu détailler ?", None, "public")
check("sans historique : précision demandée, sans citation",
      r.clarification_needed and r.mode == "clarification" and not r.citations)

# --- Incertitude (valeurs synthétiques) ---
check("aucun résultat : élevée", compute_uncertainty([]) == "elevee")
check("score >= seuil faible : faible", compute_uncertainty([(None, SEUIL_FAIBLE + 0.01)]) == "faible")
check("score intermédiaire : moyenne", compute_uncertainty([(None, (SEUIL_FAIBLE + SEUIL_MOYENNE) / 2)]) == "moyenne")
check("score bas : élevée", compute_uncertainty([(None, 0.0)]) == "elevee")

# --- Calibration sur la base réelle ---
print(f"\nSeuils : faible >= {SEUIL_FAIBLE}, moyenne >= {SEUIL_MOYENNE}")
pertinentes = ["Quel est l'intervalle de graissage de la pompe P-200 ?",
               "Quel score BLEU obtient le Transformer big sur EN-DE ?"]
hors_sujet = "Quelle est la capitale de la France ?"
for qq in pertinentes:
    p = _search_text_scored(qq, "technicien")
    print(f"  score {best(p):.3f}  pertinente : {qq}")
    check(f"incertitude non élevée : {qq}", compute_uncertainty(p) != "elevee")
p = _search_text_scored(hors_sujet, "technicien")
score = best(p)
print(f"  score {format(score, '.3f') if score is not None else 'absent'}  hors sujet  : {hors_sujet}")
check("hors sujet : incertitude élevée", compute_uncertainty(p) == "elevee")

# --- Équipement ambigu ---
amb = "Quelles sont les consignes de sécurité avant intervention ?"
p = _search_text_scored(amb, "public")
print("  familles des 4 premiers passages :",
      [n.metadata.get("family") for n, _ in p[:4]])
check("question sans équipement : précision demandée", equipment_clarification(amb, p) is not None)
check("question avec équipement : pas de précision",
      equipment_clarification("Quelles sont les consignes de sécurité de la pompe P-200 ?", p) is None)

# --- Filtre par famille d'équipement ---
fq = "Quelles sont les consignes de sécurité avant intervention ? la pompe."
p = _search_text_scored(fq, "public", family=detect_family(fq))
check("filtre famille : uniquement la pompe",
      bool(p) and all(n.metadata.get("family") == "pompe" for n, _ in p))
check("détection : aucune famille", detect_family("consignes de sécurité") is None)
check("détection : les deux familles", detect_family("la pompe et le compresseur") is None)

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)
