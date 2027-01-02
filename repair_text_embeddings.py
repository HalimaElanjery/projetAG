"""Recalcule les seuls vecteurs textuels existants, avec sauvegarde préalable.

Par défaut, affiche les écarts sans écrire dans PostgreSQL. --apply autorise
la mise à jour transactionnelle des seules colonnes embedding.
"""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import psycopg2
from psycopg2.extras import execute_values
from llama_index.embeddings.huggingface import HuggingFaceEmbedding

from db_config import DB
from model_paths import local_model


def read_rows(cursor):
    cursor.execute(
        "SELECT id, node_id, text, metadata_, embedding::text "
        "FROM data_text_chunks ORDER BY id"
    )
    return cursor.fetchall()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    model_path = local_model("BAAI/bge-m3")
    model = HuggingFaceEmbedding(model_name=model_path, local_files_only=True)
    with psycopg2.connect(**DB, options="-c default_transaction_read_only=on") as conn:
        with conn.cursor() as cur:
            rows = read_rows(cur)
    if not rows:
        raise RuntimeError("Aucun passage à vérifier.")
    vectors = np.asarray(model.get_text_embedding_batch([r[2] for r in rows]))
    old = np.asarray([json.loads(r[4]) for r in rows])
    if vectors.shape != (len(rows), 1024) or old.shape != vectors.shape:
        raise ValueError("Dimensions incompatibles.")
    if not np.isfinite(vectors).all() or not np.isfinite(old).all():
        raise ValueError("Vecteurs non finis.")
    norms = np.linalg.norm(vectors, axis=1) * np.linalg.norm(old, axis=1)
    if (norms <= 0).any():
        raise ValueError("Vecteur nul.")
    similarities = (vectors * old).sum(axis=1) / norms
    print(f"{len(rows)} passages, cosinus min/médiane/max "
          f"{np.min(similarities):.4f}/{np.median(similarities):.4f}/{np.max(similarities):.4f}")
    if not args.apply:
        print("Lecture seule. Utiliser --apply après examen pour réparer.")
        return
    # Refuse une réécriture inutile d'un index déjà compatible.
    if np.median(similarities) >= 0.9:
        raise RuntimeError("Index déjà compatible, aucune mise à jour effectuée.")
    folder = Path(__file__).parent / "venv" / "embedding-backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup = folder / f"text_chunks_{stamp}.json"
    with psycopg2.connect(**DB) as conn:
        with conn.cursor() as cur:
            cur.execute("LOCK TABLE data_text_chunks IN SHARE ROW EXCLUSIVE MODE")
            if read_rows(cur) != rows:
                raise RuntimeError("Index modifié pendant le calcul, opération annulée.")
            payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            with backup.open("xb") as f:
                f.write(payload)
                f.flush()
            print("Sauvegarde", backup, "SHA256", hashlib.sha256(payload).hexdigest(), flush=True)
            updates = [(r[0], json.dumps(v.tolist(), allow_nan=False))
                       for r, v in zip(rows, vectors)]
            execute_values(
                cur, "UPDATE data_text_chunks AS t SET embedding = v.embedding::vector "
                "FROM (VALUES %s) AS v(id, embedding) WHERE t.id = v.id::bigint",
                updates,
            )
            if cur.rowcount != len(rows):
                raise RuntimeError("Nombre de mises à jour inattendu.")
    print("Vecteurs textuels mis à jour. Aucun passage supprimé.")


if __name__ == "__main__":
    main()
