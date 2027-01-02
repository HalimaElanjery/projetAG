"""Inventaire de revue des accès à partir d'un relevé existant, sans accès à la base."""
import argparse
from pathlib import Path

from l2_stage_io import file_hash, read_json, report


def run(audit, catalog, out):
    snapshot = read_json(audit)
    candidates = {entry["file"]: entry for entry in read_json(catalog)}
    rows = []
    for table, stats in snapshot.items():
        for source in stats.get("sources_missing_access", []):
            entry = candidates.get(source["source"], {})
            rows.append({"table": table, "source": source["source"], "count": source["count"],
                         "catalog_candidate": entry, "decision": "human_review_required"})
    result = {"snapshot_sha256": file_hash(audit), "catalog_sha256": file_hash(catalog),
              "rows": rows, "limits": "Relevé historique, état actuel non interrogé. Le catalogue ne vaut pas approbation. "
                                     "Aucune permission ni donnée modifiée."}
    report(Path(out) / "access_inventory", "Documents sans accès explicite", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("audit", "catalog", "out"):
        p.add_argument("--" + name, required=True)
    a = p.parse_args()
    run(a.audit, a.catalog, a.out)
