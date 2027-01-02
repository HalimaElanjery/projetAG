"""Contrôle des filtres vectoriels sur le seul PostgreSQL de staging existant."""
import argparse
import os
from pathlib import Path
from unittest.mock import patch

from l2_stage_io import report


def run(out):
    import psycopg2
    from db_config import DB
    from llama_index.vector_stores.postgres import PGVectorStore
    if (DB["host"], DB["port"], DB["database"], DB["user"]) != (
            "127.0.0.1", 55439, "maintidoc_staging", "maintidoc_stage"):
        raise ValueError("Connexion réservée au staging identifié.")
    conn = psycopg2.connect(**DB, connect_timeout=5)
    try:
        conn.set_session(readonly=True)
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_user")
            if cur.fetchone() != ("maintidoc_staging", "maintidoc_stage"):
                raise ValueError("Identité de staging invalide.")
            cur.execute("SELECT metadata_->>'access', count(*) FROM data_text_chunks GROUP BY 1")
            counts = dict(cur.fetchall())
    finally:
        conn.close()
    from roles import ROLES
    original = PGVectorStore.from_params
    with patch.object(PGVectorStore, "from_params", side_effect=lambda *a, **k:
                      original(*a, **dict(k, perform_setup=False))):
        import agent
        rows = []
        for role in (*ROLES, "unknown"):
            found = agent._query(agent.text_store, [1.0] + [0.0] * 1023,
                                 max(1, sum(counts.values())), agent._access_filters(role))
            levels = [n.metadata.get("access") for n, _ in found]
            expected = sum(count for access, count in counts.items() if access in ROLES
                           and role in ROLES and ROLES[access] <= ROLES[role])
            valid = len(levels) == expected and all(agent._allowed(n, role) for n, _ in found)
            rows.append({"role": role, "returned": len(levels), "expected": expected, "passed": valid})
    result = {"status": "passed" if all(r["passed"] for r in rows) else "failed",
              "roles": rows, "scope": "Recherche PGVector réelle en lecture seule, vecteur fixe de contrôle."}
    report(Path(out) / "access_live", "Contrôle des filtres de staging", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True)
    raise SystemExit(run(p.parse_args().out)["status"] != "passed")
