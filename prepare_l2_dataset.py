"""Prépare des annotations à examiner à partir des questions et PDF existants."""
import argparse
import hashlib
import json
import re
from pathlib import Path

import pymupdf


def normalized(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def page_corpus():
    files = list(Path("data/docs").glob("*.pdf"))
    if Path("data/testMain.pdf").is_file():
        files.append(Path("data/testMain.pdf"))
    pages = {}
    for path in sorted(files):
        with pymupdf.open(path) as doc:
            for i, page in enumerate(doc, 1):
                text = page.get_text().strip()
                if text:
                    pages[(path.name, i)] = text
    return pages


def prepare(seed_paths, pages, negatives=3, excluded_docs=(), metadata=None):
    """Les anciennes références sont des suggestions, jamais des validations."""
    seen, rows = set(), []
    for seed in seed_paths:
        for item in json.loads(Path(seed).read_text(encoding="utf-8-sig")):
            question = item["question"].strip()
            key = normalized(question)
            if not key or key in seen:
                continue
            seen.add(key)
            suggested = [tuple(p) for p in item.get("pertinents", [])]
            if not suggested or any(d in excluded_docs for d, _ in suggested):
                continue
            missing = [p for p in suggested if p not in pages]
            if missing:
                raise ValueError(f"Références absentes des PDF locaux : {missing}")
            words = set(key.split())
            others = sorted((p for p in pages if p not in suggested and p[0] not in excluded_docs),
                            key=lambda p: (-len(words & set(normalized(pages[p]).split())), p))
            refs = suggested + others[:negatives]
            ident = hashlib.sha256(key.encode()).hexdigest()[:16]
            rows.append({
                "id": ident, "question": question, "role": item.get("role", "public"),
                "source_annotation": {"file": str(seed), "id": item.get("id"),
                                      "legacy_verified_flag": bool(item.get("verifie")),
                                      "suggested_pages": suggested},
                "group_id": ident, "split": "unassigned", "status": "pending",
                "reviewed_by": None, "reviewed_at": None, "expected_passages": [],
                "candidates": [{"document": d, "page": p, "text": pages[(d, p)],
                                **{k: v for k, v in (metadata or {}).get(d, {}).items() if k != "file"},
                                "relevance": None} for d, p in refs],
            })
    return rows


def validate_reviewed(rows, minimum=0):
    """Vérifie les labels et sépare groupes, documents et textes entre les splits."""
    reviewed = [r for r in rows if r.get("status") == "verified"]
    if len(reviewed) < minimum:
        raise ValueError(f"{len(reviewed)} exemples vérifiés, minimum requis {minimum}.")
    groups, questions, ids = {}, set(), set()
    documents, passages, equipment = {}, {}, {}
    for r in reviewed:
        q = normalized(r.get("question", ""))
        if not q or q in questions or not r.get("id") or r["id"] in ids:
            raise ValueError("Question ou identifiant absent ou dupliqué.")
        questions.add(q)
        ids.add(r["id"])
        if not r.get("reviewed_by") or not r.get("reviewed_at"):
            raise ValueError("Relecteur et date requis.")
        split, group = r.get("split"), r.get("group_id")
        if split not in {"train", "validation", "test"} or not group:
            raise ValueError("Split et groupe requis.")
        if groups.setdefault(group, split) != split:
            raise ValueError("Un groupe apparaît dans plusieurs splits.")
        candidates = r.get("candidates", [])
        refs = [(c.get("document"), c.get("page")) for c in candidates]
        if len(set(refs)) != len(refs) or any(not d or not isinstance(p, int) or p < 1 for d, p in refs):
            raise ValueError("Références candidates invalides ou dupliquées.")
        if any(type(c.get("relevance")) is not int or c["relevance"] not in (0, 1)
               or not c.get("text", "").strip() for c in candidates):
            raise ValueError("Chaque candidat doit être relu et noté 0 ou 1.")
        # Les anciens jeux restent binaires. Un jeu gradué doit noter tous
        # ses candidats : 0 non pertinent, 1 partiel, 2 pertinent.
        if any("relevance_grade" in c for c in candidates):
            if any(type(c.get("relevance_grade")) is not int
                   or c["relevance_grade"] not in (0, 1, 2)
                   or c["relevance"] != int(c["relevance_grade"] > 0)
                   for c in candidates):
                raise ValueError("Notes graduées incomplètes ou incohérentes.")
            if not any(c["relevance_grade"] == 2 for c in candidates):
                raise ValueError("Au moins un candidat pleinement pertinent est requis.")
        positive = {ref for ref, c in zip(refs, candidates) if c["relevance"] == 1}
        expected = {tuple(p) for p in r.get("expected_passages", [])}
        if not positive or positive != expected or all(c["relevance"] == 1 for c in candidates):
            raise ValueError("Passages attendus et négatifs vérifiés requis.")
        # Une même source ou un même texte ne doit pas être visible dans
        # plusieurs splits, même comme exemple négatif ou sous un autre groupe.
        for c in candidates:
            document = str(c["document"]).replace("\\", "/").casefold()
            passage = normalized(c["text"])
            equipment_id = c.get("equipment_id") or c.get("equipment_reference")
            for value, seen, label in ((document, documents, "document"),
                                       (passage, passages, "texte"),
                                       (str(equipment_id).casefold() if equipment_id else "", equipment, "équipement")):
                if value and seen.setdefault(value, split) != split:
                    raise ValueError(f"Un même {label} apparaît dans plusieurs splits.")
        equipment_id = r.get("equipment_id") or r.get("equipment_reference")
        if equipment_id and equipment.setdefault(str(equipment_id).casefold(), split) != split:
            raise ValueError("Un même équipement apparaît dans plusieurs splits.")
    return reviewed


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8-sig").splitlines()
            if line.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", nargs="+", default=["eval_set.json", "eval_set_hard.json"])
    parser.add_argument("--out", default="datasets/l2_a_valider.jsonl")
    args = parser.parse_args()
    catalog = json.loads(Path("data/docs/catalog.json").read_text(encoding="utf-8-sig"))
    metadata = {entry["file"]: entry for entry in catalog}
    rows = prepare(args.seeds, page_corpus(), excluded_docs={"testMain.pdf"}, metadata=metadata)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"{len(rows)} propositions en attente de validation : {out}")


if __name__ == "__main__":
    main()
