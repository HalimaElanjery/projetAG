"""Prépare des paires à relire en staging, sans créer de labels humains."""
import argparse
import hashlib
import json
from pathlib import Path

from prepare_l2_dataset import normalized, read_jsonl


# Questions supplémentaires tirées des pages locales, à vérifier par un technicien.
EXTRA = (
    ("Quelle puissance moteur est indiquée pour C-310 ?", "manuel_compresseur_c310.pdf", 1),
    ("Quel est le débit de service du C-310 ?", "manuel_compresseur_c310.pdf", 1),
    ("Quelle température de refoulement normale est indiquée pour C-310 ?", "manuel_compresseur_c310.pdf", 1),
    ("Quelle est la puissance du moteur de P-200 ?", "manuel_pompe_p200.pdf", 1),
    ("Quel seuil de fuite impose le remplacement de la garniture de P-200 ?", "procedure_preventive_p200.pdf", 1),
    ("À quelle fréquence remplacer le séparateur d'huile de C-310 ?", "procedure_preventive_c310.pdf", 1),
)


def make_queue(rows, limit=800):
    pages, questions = {}, {}
    for row in rows:
        q = row["question"].strip()
        key = normalized(q)
        suggested = {tuple(p) for p in row.get("source_annotation", {}).get("suggested_pages", [])}
        if key:
            questions[key] = (q, suggested, "legacy_suggestion")
        for c in row.get("candidates", []):
            ref = (c["document"], c["page"])
            if ref in pages and pages[ref]["text"] != c["text"]:
                raise ValueError(f"Textes contradictoires pour {ref}")
            pages[ref] = c
    for q, doc, page in EXTRA:
        if (doc, page) in pages:
            questions.setdefault(normalized(q), (q, {(doc, page)}, "manual_template"))
    if limit < 1:
        raise ValueError("La limite doit être positive.")
    pairs = []
    for key, (q, suggested, origin) in questions.items():
        for ref, c in pages.items():
            ident = hashlib.sha256(json.dumps([key, *ref], ensure_ascii=False).encode()).hexdigest()[:20]
            pairs.append({"id": ident, "question": q, "document": ref[0], "page": ref[1],
                          "text": c["text"], "access": c.get("access"), "version": c.get("version"),
                          "question_origin": origin, "suggested_positive": ref in suggested,
                          "relevance": None, "status": "pending", "reviewed_by": None,
                          "reviewed_at": None, "split": "unassigned"})
    # Mélange déterministe, en conservant les suggestions positives en priorité.
    pairs.sort(key=lambda p: (not p["suggested_positive"], p["id"]))
    return pairs[:limit], len(questions), len(pages), len(pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="datasets/l2_a_valider.jsonl")
    parser.add_argument("--out", default="staging_l2/review_800/paires_a_relire.jsonl")
    parser.add_argument("--limit", type=int, default=800)
    args = parser.parse_args()
    pairs, questions, pages, available = make_queue(read_jsonl(args.data), args.limit)
    out = Path(args.out).resolve()
    staging = (Path(__file__).resolve().parent / "staging_l2").resolve()
    if not out.is_relative_to(staging):
        parser.error("La sortie doit rester dans staging_l2.")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as stream:
        for pair in pairs:
            stream.write(json.dumps(pair, ensure_ascii=False) + "\n")
    print(json.dumps({"pairs": len(pairs), "questions": questions, "pages": pages,
                      "available_pairs": available, "human_validated": 0,
                      "output": str(out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
