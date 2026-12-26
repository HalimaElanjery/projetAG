"""Tests de contrôle d'accès (L1.6) : python test_access.py | Tee-Object rapport_acces.txt"""
import sys
from agent import _search_text_nodes
from roles import ROLES, normalize_role

results = []


def check(name, ok):
    results.append(ok)
    print(("PASS  " if ok else "FAIL  ") + name)


def access_of(nodes):
    return {n.metadata.get("access", "public") for n in nodes}


def sources_of(nodes):
    return {n.metadata.get("source") for n in nodes}


def text_of(nodes):
    return " ".join(n.get_content() for n in nodes)


QUERIES_SENSIBLES = [
    "seuil d'arrêt définitif vibration pompe",
    "coût de remplacement complet de la pompe",
    "code défaut E12 surchauffe palier",
    "intervalle de graissage des paliers",
    "révision majeure du compresseur coût",
]

for q in QUERIES_SENSIBLES:
    check(f"public ne voit que du public : {q}", access_of(_search_text_nodes(q, "public")) <= {"public"})
    check(f"technicien ne voit pas 'responsable' : {q}",
          "responsable" not in access_of(_search_text_nodes(q, "technicien")))

check("public n'obtient pas le coût 18 500 euros",
      "18 500" not in text_of(_search_text_nodes("coût de remplacement complet de la pompe P-200", "public")))
check("technicien n'obtient pas le coût 18 500 euros",
      "18 500" not in text_of(_search_text_nodes("coût de remplacement complet de la pompe P-200", "technicien")))
check("responsable obtient le document de décisions P-200",
      "decisions_arret_p200.pdf" in sources_of(
          _search_text_nodes("seuil d'arrêt définitif vibration pompe P-200", "responsable")))
check("technicien obtient la procédure préventive P-200",
      "procedure_preventive_p200.pdf" in sources_of(
          _search_text_nodes("graissage des paliers toutes les 500 heures", "technicien")))
check("public obtient le manuel P-200",
      "manuel_pompe_p200.pdf" in sources_of(
          _search_text_nodes("pression nominale de refoulement pompe P-200", "public")))
check("rôle inconnu ramené à public", normalize_role("admin") == "public")
check("rôle inconnu : aucune fuite", access_of(
    _search_text_nodes("seuil d'arrêt définitif vibration pompe", normalize_role("admin"))) <= {"public"})

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)