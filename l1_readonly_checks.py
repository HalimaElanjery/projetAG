"""Lance un contrôle historique avec PGVector en lecture seule."""
import os
import runpy
import sys
from functools import lru_cache
from unittest.mock import patch


def main():
    os.environ.update(PGOPTIONS="-c default_transaction_read_only=on", HF_HUB_OFFLINE="1",
                      TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")
    if len(sys.argv) != 2 or sys.argv[1] not in {"test_access.py", "test_structured.py"}:
        raise SystemExit("Choisir test_access.py ou test_structured.py.")
    from llama_index.vector_stores.postgres import PGVectorStore
    original = PGVectorStore.from_params
    with patch.object(PGVectorStore, "from_params", side_effect=lambda *a, **k:
                      original(*a, **dict(k, perform_setup=False))):
        import agent
        agent._text_query_embedding = lru_cache(maxsize=32)(agent._text_query_embedding)
        runpy.run_path(sys.argv[1], run_name="__main__")


if __name__ == "__main__":
    main()
