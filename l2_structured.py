"""Contrôles reproductibles des citations structurées sur passages fictifs."""
from pathlib import Path
from types import SimpleNamespace

from l2_stage_io import report


def run(out):
    from agent import _answer_evidence, _citations
    from schemas import StructuredAnswer

    def pair(text, source, page, access="public"):
        return (SimpleNamespace(text=text, metadata={"source": source, "page": page,
                                                    "version": "1", "access": access}), 0.99)

    nodes = [pair("Pression de service : 8 bar.", "manuel_test.pdf", 1),
             pair("Température maximale : 90 °C.", "manuel_test.pdf", 2)]
    cases = [
        ("preuve", "Pression de service : 8 bar. [S1]", True),
        ("valeur_contradictoire", "Pression de service : 12 bar. [S1]", False),
        ("affirmation_sans_preuve", "Pression de service : 8 bar. Température maximale : 99 °C.", False),
        ("source_invalide", "Pression de service : 8 bar. [S9]", False),
    ]
    rows = []
    for name, answer, expected in cases:
        text, evidence = _answer_evidence(nodes, answer)
        citations = _citations(evidence)
        valid = all(c.document == "manuel_test.pdf" and c.page in (1, 2) for c in citations)
        result = StructuredAnswer(answer=text, citations=citations, uncertainty="faible" if evidence else "elevee",
                                  mode="test", role="technicien")
        passed = bool(evidence) == expected and valid and bool(result.citations) == expected
        rows.append({"case": name, "passed": passed, "citations": [c.model_dump() for c in citations]})
    data = {"status": "passed" if all(r["passed"] for r in rows) else "failed",
            "cases": rows, "scope": "Passages fictifs, validation locale sans LLM ni base."}
    report(Path(out) / "structured", "Contrôle des réponses structurées", data)
    return data


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True)
    args = p.parse_args()
    run(Path(args.out))
