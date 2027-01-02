"""Contrôles automatiques conservateurs des paires de staging, sans validation humaine fictive."""
import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

from l2_stage_io import ROOT, confined, put_bytes, put_json


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


def equipment(text):
    return {re.sub(r"[ -]", "", x) for x in re.findall(r"\b[a-z]{1,5}[- ]\d{2,}\b", fold(text))}


FIELDS = {
    "service_pressure": r"pression (?:de (?:service|fonctionnement))",
    "discharge_pressure": r"pression (?:nominale )?de refoulement",
    "flow": r"\bdebit(?: nominal| de service)?\b",
    "motor_power": r"puissance (?:du moteur|motrice)",
    "discharge_temperature": r"temperature de refoulement",
}


def fields(text):
    return {key for key, pattern in FIELDS.items() if re.search(pattern, fold(text))}


def label(pair):
    """Une correspondance lexicale reste une pseudo-étiquette expérimentale."""
    q, passage = pair["question"], pair["text"]
    qe, pe = equipment(q), equipment(passage)
    qf = fields(q)
    if len(qe) != 1 or len(qf) != 1 or len(pe) != 1:
        return None, "identifiant_ou_caracteristique_ambigu"
    if qe != pe:
        return 0, "equipement_explicite_different"
    # Exiger un champ suivi d'une valeur et d'une unité sur la même ligne.
    pattern = FIELDS[next(iter(qf))]
    evidence = re.search(pattern + r"\s*:\s*\d+(?:[,.]\d+)?\s*(?:bar|kw|m3/min|m3/h|°c)\b",
                         fold(passage))
    if evidence:
        return 1, "champ_et_valeur_explicites"
    return None, "preuve_insuffisante"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(ROOT / "review_800/paires_a_relire.jsonl"))
    parser.add_argument("--out", default=str(ROOT / "review_800/auto_labels"))
    args = parser.parse_args()
    out = confined(ROOT, args.out)
    rows = [json.loads(line) for line in Path(args.input).read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Identifiants dupliqués.")
    results = []
    for row in rows:
        value, reason = label(row)
        results.append({**row, "automatic_relevance": value, "automatic_reason": reason,
                        "annotation_origin": "automatic_rule", "status": "experimental" if value is not None else "abstained"})
    counts = Counter(str(r["automatic_relevance"]) for r in results)
    summary = {"pairs": len(results), "questions": len({r["question"] for r in results}),
               "automatic_labels": dict(counts), "human_validated": 0,
               "training": "non exécuté", "independent_splits": "non établies",
               "limit": "Règles lexicales non calibrées. Ne pas utiliser comme vérité terrain."}
    put_bytes(out / "labels_experimentaux.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results).encode())
    put_json(out / "bilan.json", summary)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
