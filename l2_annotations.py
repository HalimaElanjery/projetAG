"""Analyse des propositions sans transformer les pseudo-labels en vérité terrain."""
import argparse
from collections import defaultdict
import re

from l2_stage_io import report, put_bytes
from prepare_l2_dataset import normalized, read_jsonl
import json

STOP = {"quelle", "quelles", "quel", "quels", "dans", "pour", "avec", "les", "des", "une",
        "est", "sur", "du", "de", "la", "le", "un", "et", "que", "comment"}


def tokens(text):
    return set(normalized(text).split()) - STOP


def analyze(rows):
    proposals, issues, review = [], [], []
    questions, documents, texts, labels = {}, defaultdict(set), defaultdict(set), {}
    document_questions = defaultdict(set)
    for row in rows:
        rid = row.get("id", "?")
        q = normalized(row.get("question", ""))
        if not q or q in questions:
            issues.append({"id": rid, "issue": "question_absente_ou_dupliquee"})
        questions[q] = rid
        query = tokens(q)
        candidates = []
        for c in row.get("candidates", []):
            doc, page, text = c.get("document"), c.get("page"), c.get("text", "")
            if not doc or type(page) is not int or page < 1 or not text.strip():
                issues.append({"id": rid, "issue": "candidat_invalide"})
                continue
            overlap = len(query & tokens(text)) / len(query) if query else 0.0
            grade = 2 if overlap >= .8 else 1 if overlap >= .4 else 0
            origin = "automatic_high_confidence" if overlap >= .8 and len(query) >= 3 else "automatic_low_confidence"
            document_questions[doc].add(rid)
            key = (q, doc.casefold(), page)
            label = c.get("relevance_grade", c.get("relevance"))
            if label is not None and key in labels and labels[key] != label:
                issues.append({"id": rid, "issue": "labels_contradictoires", "document": doc, "page": page})
            if label is not None:
                labels[key] = label
            split = row.get("split", "unassigned")
            if split in {"train", "validation", "test"}:
                documents[doc.casefold()].add(split)
                texts[normalized(text)].add(split)
            candidates.append({"document": doc, "page": page, "proposed_grade": grade,
                               "lexical_coverage": round(overlap, 4), "origin": origin})
        ranked = sorted(candidates, key=lambda c: -c["lexical_coverage"])
        margin = (ranked[0]["lexical_coverage"] - ranked[1]["lexical_coverage"]) if len(ranked) > 1 else 0
        if margin < .25:
            review.append({"id": rid, "reason": "marge_faible", "margin": round(margin, 4)})
        proposals.append({"id": rid, "question": row.get("question"), "status": "pending",
                          "source_status": row.get("status", "pending"), "candidates": candidates})
    for doc, splits in documents.items():
        if len(splits) > 1:
            issues.append({"issue": "fuite_document", "document": doc, "splits": sorted(splits)})
    if any(len(s) > 1 for s in texts.values()):
        issues.append({"issue": "fuite_texte"})
    return {"count": len(rows), "human_validated": sum(r.get("status") == "verified"
             and r.get("annotation_origin") == "human_validated" and bool(r.get("reviewed_by"))
             and bool(r.get("reviewed_at")) for r in rows),
            "proposals": proposals, "issues": issues, "review_queue": review,
            "shared_documents": {d: len(ids) for d, ids in document_questions.items() if len(ids) > 1},
            "confidence_note": "Couverture lexicale heuristique, non calibrée ; aucun label humain créé."}


def run(path, out):
    result = analyze(read_jsonl(path))
    report(out / "annotations", "Audit et propositions d’annotation", result)
    put_bytes(out / "propositions.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n"
              for r in result["proposals"]).encode())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    from pathlib import Path
    run(args.data, Path(args.out))
