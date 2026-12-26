"""Indexe tous les documents du catalogue dans un seul processus (BGE-M3 chargé une seule fois)."""
import json
import os
from ingest import ingest

with open("data/docs/catalog.json", encoding="utf-8") as f:
    catalog = json.load(f)

for d in catalog:
    print(f"\n=== {d['file']} (accès {d['access']}, v{d['version']}) ===")
    ingest(os.path.join("data/docs", d["file"]), d["access"], d["version"], d["family"])