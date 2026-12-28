"""Mesure de la recherche : nDCG@5, MRR@10, hit@1, hit@5. Sans reranker, ou avec (--rerank).

Usage :
  python eval_retrieval.py                                   # référence, filtre par famille
  python eval_retrieval.py --no-family                       # sans filtre par famille
  python eval_retrieval.py --set eval_set_hard.json          # autre jeu de questions
  python eval_retrieval.py --rerank --out resultat.json      # avec reranker

Pertinence binaire au niveau (document, page). Aucun appel au LLM.
Avec --rerank, le reranker réordonne exactement les mêmes candidats que la référence.
"""
import argparse
import json
import math
import psycopg2
from common import DB
from agent import _search_text_scored, detect_family

POOL = 10   # profondeur de la liste évaluée (MRR@10)


def candidates(question, role, use_family=True):
    family = detect_family(question) if use_family else None
    return _search_text_scored(question, role, k=POOL * 2, family=family)


def to_keys(pairs):
    """Liste ordonnée de (document, page), sans doublon (la meilleure position de chaque page est gardée)."""
    seen, out = set(), []
    for n, _ in pairs:
        key = (n.metadata.get("source", "?"), int(n.metadata["page"]))
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out[:POOL]


def rank(question, role, use_family=True, reranker=None):
    pairs = candidates(question, role, use_family)
    if reranker is not None:
        pairs = reranker(question, pairs)
    return to_keys(pairs)


def ndcg_at(ranked, relevant, k=5):
    dcg = sum(1.0 / math.log2(i + 2) for i, d in enumerate(ranked[:k]) if d in relevant)
    ideal = sum(1.0 / math.log2(i + 2) for i in range(min(len(relevant), k)))
    return dcg / ideal if ideal else 0.0


def mrr_at(ranked, relevant, k=10):
    for i, d in enumerate(ranked[:k]):
        if d in relevant:
            return 1.0 / (i + 1)
    return 0.0


def indexed_pages():
    conn = psycopg2.connect(**DB)
    with conn.cursor() as cur:
        cur.execute("SELECT DISTINCT metadata_->>'source', metadata_->>'page' FROM data_text_chunks")
        rows = {(s, int(p)) for s, p in cur.fetchall() if s and p}
    conn.close()
    return rows


def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-family", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--set", default="eval_set.json", help="fichier de questions")
    ap.add_argument("--rerank", action="store_true", help="réordonne avec le cross-encoder")
    a = ap.parse_args()
    use_family = not a.no_family

    reranker = None
    label = "sans reranker"
    if a.rerank:
        from rerank import rerank, RERANK_MODEL
        reranker = rerank
        label = f"avec reranker ({RERANK_MODEL})"

    with open(a.set, encoding="utf-8") as f:
        items = json.load(f)

    present = indexed_pages()
    for it in items:
        for d, p in it["pertinents"]:
            if (d, p) not in present:
                print(f"AVERTISSEMENT : question {it['id']} attend {d} p.{p}, absent de la base.")

    rows = []
    for it in items:
        rel = {(d, p) for d, p in it["pertinents"]}
        ranked = rank(it["question"], it["role"], use_family, reranker)
        rows.append({"id": it["id"], "groupe": it["groupe"], "role": it["role"], "verifie": it["verifie"],
                     "question": it["question"], "ndcg5": ndcg_at(ranked, rel, 5),
                     "mrr10": mrr_at(ranked, rel, 10),
                     "hit1": float(bool(ranked[:1]) and ranked[0] in rel),
                     "hit5": float(any(d in rel for d in ranked[:5])),
                     "classement": [f"{d} p.{p}" for d, p in ranked[:5]]})

    def line(name, rs):
        print(f"{name:<24} n={len(rs):<3} nDCG@5={mean([r['ndcg5'] for r in rs]):.3f}  "
              f"MRR@10={mean([r['mrr10'] for r in rs]):.3f}  "
              f"hit@1={mean([r['hit1'] for r in rs]):.3f}  hit@5={mean([r['hit5'] for r in rs]):.3f}")

    print(f"\nRecherche {label} ; jeu : {a.set} ; filtre par famille : {'oui' if use_family else 'non'}")
    line("TOUTES", rows)
    for g in sorted({r["groupe"] for r in rows}):
        line(f"groupe {g}", [r for r in rows if r["groupe"] == g])
    for role in ("public", "technicien", "responsable"):
        line(f"rôle {role}", [r for r in rows if r["role"] == role])

    ratees = [r for r in rows if r["hit1"] == 0.0]
    print(f"\nQuestions dont le 1er résultat n'est pas pertinent : {len(ratees)}")
    for r in ratees:
        print(f"  #{r['id']} [{r['role']}] {r['question']}\n      obtenu : {r['classement'][:3]}")

    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
        print(f"\nDétail enregistré dans {a.out}")


if __name__ == "__main__":
    main()