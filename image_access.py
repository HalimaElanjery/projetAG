"""Accès en lecture seule aux figures indexées et présentes dans le répertoire autorisé."""
from contextlib import closing
from pathlib import Path

import psycopg2

from db_config import DB
from roles import ROLES


def authorized_image(path, role, *, root=None):
    """Retourne le chemin résolu si toutes les entrées indexées l'autorisent."""
    if role not in ROLES or not path:
        return None
    root = Path(root or "data/images").resolve()
    try:
        resolved = Path(path).resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        return None
    if not resolved.is_file():
        return None
    with closing(psycopg2.connect(**DB, options="-c default_transaction_read_only=on")) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT metadata_->>'access' FROM data_images_clip "
                        "WHERE metadata_->>'path' = %s", (path,))
            levels = [row[0] for row in cur.fetchall()]
    if not levels or any(level not in ROLES or ROLES[level] > ROLES[role] for level in levels):
        return None
    return resolved
