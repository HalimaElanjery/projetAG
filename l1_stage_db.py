"""Charge un index documentaire isolé sur PostgreSQL de staging, jamais en production."""
import argparse
import os
from pathlib import Path

from l2_embeddings import check_vector
from l2_stage_io import read_json, report


def run(ingestion, vectors, out):
    import psycopg2
    from llama_index.core.schema import TextNode
    from llama_index.vector_stores.postgres import PGVectorStore

    # Destination fixe, distincte du port et de l’identité du service de production.
    db = dict(host="127.0.0.1", port=55439, user="maintidoc_stage",
              password=os.environ["MAINTIDOC_STAGE_PASSWORD"], database="maintidoc_staging")
    with psycopg2.connect(**db, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_user")
            if cur.fetchone() != ("maintidoc_staging", "maintidoc_stage"):
                raise RuntimeError("Identité de staging non confirmée.")
            cur.execute("SELECT to_regclass('public.data_text_chunks')")
            exists = cur.fetchone()[0]
            if exists:
                cur.execute("SELECT count(*) FROM public.data_text_chunks")
                if cur.fetchone()[0]:
                    raise RuntimeError("Index de staging déjà alimenté, aucune écriture effectuée.")
    chunks = read_json(ingestion)["chunks"]
    encoded = {r["id"]: r["vector"] for r in read_json(vectors)["chunks"]}
    if not chunks or any(c["id"] not in encoded for c in chunks):
        raise ValueError("Correspondance chunks/vecteurs incomplète.")
    nodes = [TextNode(id_=c["id"], text=c["text"], embedding=check_vector(encoded[c["id"]], 1024),
                      metadata={"source": c["document"], "page": c["page"], "version": c["version"],
                                "access": c["access"], "family": c["family"], "type": "text"})
             for c in chunks if c["kind"] == "text"]
    store = PGVectorStore.from_params(**db, table_name="text_chunks", embed_dim=1024)
    store.add(nodes)
    result = {"status": "completed", "rows": len(nodes), "dimension": 1024,
              "destination": "127.0.0.1:55439/maintidoc_staging",
              "scope": "Index de staging construit à partir des vecteurs locaux déjà calculés."}
    report(Path(out) / "stage_db", "Chargement PostgreSQL de staging", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ingestion", required=True)
    p.add_argument("--vectors", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    run(a.ingestion, a.vectors, a.out)
