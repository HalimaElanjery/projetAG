"""Sondage en lecture seule des métadonnées et scores de recherche."""
import os
from pathlib import Path
from unittest.mock import patch

from l2_stage_io import report


def run(out):
    os.environ.update(PGOPTIONS="-c default_transaction_read_only=on", HF_HUB_OFFLINE="1",
                      TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")
    from llama_index.vector_stores.postgres import PGVectorStore
    original = PGVectorStore.from_params
    results = []
    with patch.object(PGVectorStore, "from_params", side_effect=lambda *a, **k:
                      original(*a, **dict(k, perform_setup=False))):
        import agent
        for q, role in (("seuil d'arrêt définitif vibration pompe P-200", "responsable"),
                        ("Quelle est la capitale de la France ?", "technicien"),
                        ("Quelles sont les consignes de sécurité avant intervention ?", "public")):
            vector = agent._text_query_embedding(q)
            raw = agent._query(agent.text_store, vector, 48)
            allowed = [(n, s) for n, s in raw if agent._allowed(n, role)]
            results.append({"question": q, "raw_count": len(raw), "allowed_count": len(allowed),
                            "top_allowed": [{"source": n.metadata.get("source"), "page": n.metadata.get("page"),
                            "family": n.metadata.get("family"), "score": s}
                            for n, s in allowed[:12]]})
    report(Path(out) / "probe", "Sondage des candidats réels", {"results": results})


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True)
    run(p.parse_args().out)
