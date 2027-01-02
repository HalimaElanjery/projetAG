"""Résout les trois snapshots locaux approuvés sans accès réseau."""
import os
from pathlib import Path

_SNAPSHOTS = {
    "BAAI/bge-m3": ("models--BAAI--bge-m3", "5617a9f61b028005a4858fdac845db406aefb181",
                    "pytorch_model.bin"),
    "sentence-transformers/clip-ViT-B-32": ("models--sentence-transformers--clip-ViT-B-32",
                    "327ab6726d33c0e22f920c83f2ff9e4bd38ca37f", "0_CLIPModel/pytorch_model.bin"),
    "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1": ("models--cross-encoder--mmarco-mMiniLMv2-L12-H384-v1",
                    "1427fd652930e4ba29e8149678df786c240d8825", "model.safetensors"),
}


def local_model(name):
    """Utilise le snapshot présent, sinon laisse le chargeur consulter son cache local."""
    if name not in _SNAPSHOTS:
        return name
    root = Path(os.getenv("MAINTIDOC_MODEL_CACHE", Path(__file__).parent / "venv" / "model-cache"))
    folder, revision, weight = _SNAPSHOTS[name]
    path = root / "hub" / folder / "snapshots" / revision
    return str(path) if (path / weight).is_file() else name
