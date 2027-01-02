"""Entrées/sorties immuables du staging L2. Aucun accès PostgreSQL."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "staging_l2"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def confined(root, path):
    root, path = Path(root).resolve(), Path(path).resolve()
    path.relative_to(root)
    return path


def put_bytes(path, data):
    """Écrit une fois. Un contenu déjà présent doit être identique."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as stream:
            stream.write(data)
    except FileExistsError:
        if path.read_bytes() != data:
            raise ValueError(f"Sortie existante différente : {path.name}")
    return path


def put_json(path, value):
    return put_bytes(path, (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode())


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def report(path, title, data):
    """Rapport lisible et données structurées portant le même résultat."""
    put_json(Path(path).with_suffix(".json"), data)
    text = f"# {title}\n\n~~~json\n{json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)}\n~~~\n"
    put_bytes(Path(path).with_suffix(".md"), text.encode())
