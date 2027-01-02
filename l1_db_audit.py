"""Compteurs PostgreSQL de lecture seule pour les index existants."""
import argparse
from pathlib import Path

from l2_stage_io import report


def run(out):
    import psycopg2
    from db_config import DB
    conn = psycopg2.connect(**DB, connect_timeout=5)
    try:
        conn.set_session(readonly=True)
        result = {}
        with conn.cursor() as cur:
            for table in ("data_text_chunks", "data_images_clip"):
                cur.execute(f"SELECT count(*), count(*) FILTER (WHERE metadata_->>'access' IS NULL), "
                            f"count(*) FILTER (WHERE metadata_->>'family' IS NULL), "
                            f"count(*) FILTER (WHERE metadata_->>'version' IS NULL), "
                            f"count(*) FILTER (WHERE metadata_->>'page' IS NULL) FROM {table}")
                counts = cur.fetchone()
                cur.execute(f"SELECT DISTINCT vector_dims(embedding) FROM {table} WHERE embedding IS NOT NULL")
                result[table] = {"rows": counts[0], "missing_access": counts[1], "missing_family": counts[2],
                                 "missing_version": counts[3], "missing_page": counts[4],
                                 "dimensions": sorted(r[0] for r in cur.fetchall())}
                cur.execute(f"SELECT metadata_->>'source', count(*) FROM {table} "
                            "WHERE metadata_->>'access' IS NULL GROUP BY 1 ORDER BY 1")
                result[table]["sources_missing_access"] = [{"source": r[0], "count": r[1]}
                                                            for r in cur.fetchall()]
    finally:
        conn.close()
    report(Path(out) / "database", "État des index en lecture seule", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True)
    run(p.parse_args().out)
