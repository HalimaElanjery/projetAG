"""Empreintes de déploiement sans secrets ni accès réseau."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from model_paths import _SNAPSHOTS

ROOT = Path(__file__).resolve().parent
FILES = ("agent.py", "photo_analysis.py", "vlm_config.py", "rerank.py", "discord_bot.py",
         "messaging_service.py", "model_paths.py", "requirements.txt", "requirements-discord.txt", "compose.discord.yml",
         "Dockerfile.api", "Dockerfile.discord")


def manifest():
    return {"version": "discord-1", "files_sha256": {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES},
        "models": {"llm": os.getenv("LLM_MODEL", "llama3.2:3b"),
                   "vlm": os.getenv("VLM_MODEL", "qwen3-vl:2b-instruct"),
                   "bge": "BAAI/bge-m3", "clip": "sentence-transformers/clip-ViT-B-32",
                   "reranker": os.getenv("RERANK_MODEL", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")},
        "packages": {name: importlib.metadata.version(name) for name in ("discord.py", "httpx")},
        "snapshot_revisions": {name: spec[1] for name, spec in _SNAPSHOTS.items()},
        "limit": "Les tags Ollama sont mutables. Archiver leurs digests et les révisions des snapshots locaux."}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True)
    p.add_argument("--ollama-url", help="Interroge les digests des modèles locaux sur un serveur loopback")
    args = p.parse_args()
    result = manifest()
    if args.ollama_url:
        if urlparse(args.ollama_url).hostname not in ("localhost", "127.0.0.1", "::1"):
            p.error("Adresse locale requise.")
        with urlopen(args.ollama_url.rstrip("/") + "/api/tags", timeout=5) as response:
            tags = json.load(response)["models"]
        result["ollama_digests"] = {m["name"]: m.get("digest") for m in tags
                                    if m["name"] in (result["models"]["llm"], result["models"]["vlm"])}
    with Path(args.out).open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
