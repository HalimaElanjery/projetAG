"""Contrôles de cohérence supplémentaires sur les pseudo-annotations existantes."""
import argparse
from collections import defaultdict, Counter
import re
from pathlib import Path

from l2_annotation_semantic import csv_bytes, equipment
from l2_stage_io import file_hash, put_bytes, put_json, read_json, report

FEATURES = {
    "pression": r"pression", "debit": r"d[ée]bit", "temperature": r"temp[ée]rature",
    "puissance": r"puissance", "vibration": r"vibration", "graissage": r"graissage",
    "cout": r"co[uû]t", "intervalle": r"intervalle",
}
QUANTITY = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(bar|kW|m3/h|m³/h|mm/s|°C|euros?|heures?|h|minutes?)\b",
                      re.I)
REVIEW_WEIGHT = {"source_ou_equipement": 5, "valeurs_possiblement_contradictoires": 4,
                 "caracteristique_absente": 3, "desaccord_methodes": 2}


def review_priority(candidates):
    """Privilégie les erreurs de provenance aux simples désaccords."""
    return sum(REVIEW_WEIGHT.get(flag, 0) for c in candidates
               for flag in c.get("quality_flags", "").split(";") if flag)


def features(text):
    return {name for name, pattern in FEATURES.items() if re.search(r"\b" + pattern + r"\b", text, re.I)}


def quantities(text, requested):
    found = set()
    for sentence in re.split(r"[;\n]|(?<=[.!?])\s+", text):
        if features(sentence) & requested:
            found.update((n.replace(",", "."), u.lower().replace("³", "3"))
                         for n, u in QUANTITY.findall(sentence))
    return found


def numeric_evidence(text, requested):
    """Ne compare que les phrases portant une seule caractéristique recherchée."""
    found = set()
    for sentence in re.split(r"[;\n]|(?<=[.!?])\s+", text):
        names = features(sentence)
        if len(names) != 1 or not names <= requested:
            continue
        if re.search(r"\b(?:pas|jamais|interdit|incorrect|erron[ée])\b", sentence, re.I):
            continue
        feature = next(iter(names))
        for value, unit in QUANTITY.findall(sentence):
            found.add((feature, value.replace(",", "."), unit.lower().replace("³", "3")))
    return found


def conflicting_candidates(row, requested):
    """Signale les valeurs divergentes dans un même document et équipement explicite."""
    values, members = defaultdict(set), defaultdict(set)
    for i, candidate in enumerate(row["candidates"]):
        ids = equipment(candidate["passage"])
        if not candidate["coherence"] or len(ids) != 1:
            continue
        for feature, value, unit in numeric_evidence(candidate["passage"], requested):
            key = (candidate["document"], next(iter(ids)), feature, unit)
            values[key].add(value)
            members[key].add(i)
    return set().union(*(members[k] for k, v in values.items() if len(v) > 1)) if values else set()


def run(source, out):
    rows = read_json(source)
    flat, review, issues = [], [], []
    for row in rows:
        requested = features(row["question"])
        conflicts = conflicting_candidates(row, requested)
        for i, c in enumerate(row["candidates"]):
            flags = []
            if requested and not (requested & features(c["passage"])):
                flags.append("caracteristique_absente")
            if i in conflicts:
                flags.append("valeurs_possiblement_contradictoires")
            if c["method_disagreement"]:
                flags.append("desaccord_methodes")
            if not c["source_metadata_consistent"] or c["equipment_mismatch"]:
                flags.append("source_ou_equipement")
            c["quality_flags"] = ";".join(flags)
            if "caracteristique_absente" in flags or i in conflicts or "source_ou_equipement" in flags:
                c["label"] = "uncertain"
                c["confidence"] = "needs_review"
            if flags:
                issues.append({"id": row["id"], "document": c["document"], "page": c["page"], "flags": flags})
            flat.append(c)
        priority = review_priority(row["candidates"])
        if priority:
            reasons = Counter(flag for c in row["candidates"]
                              for flag in c["quality_flags"].split(";") if flag)
            review.append({"id": row["id"], "question": row["question"], "priority": priority,
                           "reasons": ";".join(f"{k}:{v}" for k, v in sorted(reasons.items()))})
    review.sort(key=lambda r: (-r["priority"], r["id"]))
    out = Path(out)
    put_json(out / "annotations_auto.json", rows)
    put_bytes(out / "annotations_auto.csv", csv_bytes(flat))
    put_bytes(out / "annotations_a_revoir.csv", csv_bytes(review))
    for split in ("train", "validation", "test"):
        put_json(out / f"dataset_{split}_provisional.json", [r for r in rows if r["split"] == split])
    put_json(out / "annotation_errors.json", issues)
    metrics = {"status": "partial", "questions": len(rows), "candidates": len(flat),
               "labels": dict(Counter(c["label"] for c in flat)), "review_questions": len(review),
               "flagged_candidates": len(issues), "human_validated": 0,
               "limit": "Contrôles lexicaux conservateurs, contradictions possibles à vérifier selon version et contexte."}
    report(out / "annotation_metrics", "Contrôle qualité des annotations", metrics)
    put_json(out / "annotations_resume.json", metrics)
    put_json(out / "annotation_manifest.json", {"source_sha256": file_hash(source),
             "origin": "automatic", "training_authorized": False,
             "split_policy": "Composantes documentaires du premier passage, partitions inchangées."})
    return metrics


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    run(a.source, a.out)
