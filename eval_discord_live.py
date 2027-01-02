"""Trois scénarios RAG réels du pont sur PostgreSQL de staging en lecture seule."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import secrets
import time

import httpx
import psutil

from l2_stage_io import report
from messaging_service import MessagingService


async def run(out):
    if (os.getenv("PGHOST"), os.getenv("PGPORT"), os.getenv("PGDATABASE")) != (
            "127.0.0.1", "55439", "maintidoc_staging"):
        raise ValueError("Seul le PostgreSQL de staging identifié est autorisé.")
    os.environ.update(PGOPTIONS="-c default_transaction_read_only=on", MAINTIDOC_DB_READONLY="1",
                      HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", MAINT_IDENTITY_PROVIDER="configured",
                      DISCORD_GUILD_ID="123", PYTHONDONTWRITEBYTECODE="1")
    token = secrets.token_hex(32)
    os.environ.update(DISCORD_ACCOUNT_MAP=json.dumps({"42": token}),
                      MAINT_API_TOKENS=json.dumps({token: {"user_id": "probe", "expires_at": time.time()+3600}}),
                      MAINT_IDENTITIES_JSON=json.dumps({"probe": {"role": "technicien", "permissions": [],
                                                                  "equipment_ids": []}}))
    import api
    service = MessagingService(httpx.ASGITransport(app=api.app))
    cases = [("Quel est le débit nominal de la pompe P-200 ?", "manuel_pompe_p200.pdf", "40"),
             ("Quelle est la pression de fonctionnement du compresseur C-310 ?", "manuel_compresseur_c310.pdf", "8"),
             ("Quelle est la couleur du réservoir fictif ZYX-9999 ?", None, None)]
    rows = []
    for question, source, value in cases:
        start = time.perf_counter()
        result = await service.call(42, 123, "ask", question=question)
        citations = result.get("citations", [])
        ok = (any(c["document"] == source and c["page"] == 1 for c in citations)
              and value in result["answer"]) if source else not citations and result["uncertainty"] == "elevee"
        rows.append({"question": question, "answer": result["answer"], "citations": citations,
                     "uncertainty": result["uncertainty"], "passed": bool(ok),
                     "seconds": round(time.perf_counter() - start, 3)})
    result = {"status": "passed" if all(r["passed"] for r in rows) else "failed", "rows": rows,
              "rss_end_bytes": psutil.Process().memory_info().rss,
              "scope": "Pont et API ASGI réels, RAG et PostgreSQL staging en lecture seule. Discord non connecté."}
    report(Path(out) / "live", "Évaluation RAG de messagerie en staging", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True)
    result = asyncio.run(run(p.parse_args().out))
    print(result["status"])
    raise SystemExit(result["status"] != "passed")
