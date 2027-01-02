"""Mesure l'extraction des tableaux d'un PDF de staging, sans écriture d'index."""
import argparse
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import pymupdf

from l1_stage import table_chunks
from l2_stage_io import confined, file_hash, read_json, report


def run(manifest, out, start=31, count=10):
    if start < 1 or not 1 <= count <= 30:
        raise ValueError("Plage invalide.")
    manifest = Path(manifest).resolve()
    rows = []
    for doc in read_json(manifest)["documents"]:
        if doc.get("status") != "staged":
            continue
        path = confined(manifest.parent, doc["local_file"])
        if file_hash(path) != doc["sha256"]:
            raise ValueError("Empreinte du document invalide.")
        with pymupdf.open(path) as pdf:
            for i in range(start - 1, min(len(pdf), start - 1 + count)):
                with redirect_stdout(StringIO()):
                    tables = pdf[i].find_tables().tables
                for table in tables:
                    markdown = table.to_markdown()
                    parts = list(table_chunks(markdown))
                    rows.append({"source": doc["name"], "sha256": doc["sha256"], "page": i + 1,
                                 "rows": table.row_count, "columns": table.col_count,
                                 "chunks": len(parts), "excerpt": markdown[:350]})
    result = {"status": "measured", "tables": rows, "start_page": start, "page_limit": count,
              "limit": "Détection automatique, structure et unités à vérifier par un technicien."}
    report(Path(out) / "tables", "Sonde de tableaux réels", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--start", type=int, default=31)
    p.add_argument("--count", type=int, default=10)
    a = p.parse_args()
    run(a.manifest, a.out, a.start, a.count)
