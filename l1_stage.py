"""Ingestion documentaire de staging, sans connexion à PostgreSQL."""
import argparse
from pathlib import Path
import re

import pymupdf

from document_text import page_text
from l2_stage_io import file_hash, put_bytes, put_json, read_json, report, sha256


def chunks(text, size=900, overlap=120):
    if size < 2 or not 0 <= overlap < size:
        raise ValueError("Taille ou chevauchement invalide.")
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            boundaries = list(re.finditer(r"\n|(?<=[.!?;])\s+", text[start + size // 2:end]))
            if boundaries:
                end = start + size // 2 + boundaries[-1].end()
        yield start, text[start:end]
        if end == len(text):
            break
        start = max(start + 1, end - overlap)


def table_chunks(markdown, size=900):
    """Répète l’en-tête sur chaque groupe de lignes pour garder les unités."""
    lines = [line for line in markdown.splitlines() if line.strip()]
    if len(lines) < 3 or not re.fullmatch(r"[| :\-]+", lines[1]):
        yield from chunks(markdown, size=size, overlap=0)
        return
    header = "\n".join(lines[:2]) + "\n"
    group, start, offset = [], 0, len(header)
    for line in lines[2:]:
        if group and len(header) + sum(len(row) + 1 for row in group) + len(line) + 1 > size:
            yield start, header + "\n".join(group)
            group, start = [], offset
        group.append(line)
        offset += len(line) + 1
    if group:
        yield start, header + "\n".join(group)


def run(directory, catalog=Path("data/docs/catalog.json"), docs=Path("data/docs")):
    entries = {r["file"]: r for r in read_json(catalog)}
    records, pages, nodes, errors, hashes = [], [], [], [], {}
    for path in sorted(docs.glob("*.pdf")):
        entry = entries.get(path.name)
        if not entry or not entry.get("access") or not entry.get("version"):
            errors.append({"document": path.name, "error": "provenance_ou_acces_absent"})
            continue
        digest = file_hash(path)
        if digest in hashes:
            errors.append({"document": path.name, "error": "doublon", "original": hashes[digest]})
            continue
        hashes[digest] = path.name
        try:
            with pymupdf.open(path) as pdf:
                if pdf.needs_pass:
                    raise ValueError("PDF protégé")
                records.append({**entry, "sha256": digest, "pages": len(pdf)})
                for number, page in enumerate(pdf, 1):
                    meta = {"document": path.name, "page": number, "sha256": digest,
                            "access": entry["access"], "version": entry["version"],
                            "family": entry.get("family", "indetermine")}
                    try:
                        text, method = page_text(page)
                        tables = []
                        try:
                            found = page.find_tables()
                            tables = [t.to_markdown() for t in found.tables]
                        except Exception as exc:
                            errors.append({**meta, "error": "tableaux_" + type(exc).__name__})
                        pages.append({**meta, "text": text, "method": method, "tables": tables})
                        if method in ("ocr_unavailable", "text_ocr_unavailable") or not text.strip():
                            errors.append({**meta, "error": method})
                        contents = [("text", 0, text), *(("table", i, t) for i, t in enumerate(tables, 1))]
                        for kind, table_number, content in contents:
                            parts = table_chunks(content) if kind == "table" else chunks(content)
                            for offset, part in parts:
                                if part.strip():
                                    ident = sha256(f"{digest}:{number}:{kind}:{table_number}:{offset}".encode())
                                    nodes.append({**meta, "id": ident, "kind": kind,
                                                  "table_number": table_number or None,
                                                  "offset": offset, "text": part})
                    except Exception as exc:
                        errors.append({**meta, "error": type(exc).__name__})
        except Exception as exc:
            errors.append({"document": path.name, "error": type(exc).__name__})
    result = {"status": "partial" if errors else "completed", "documents": records, "pages": pages,
              "chunks": nodes, "errors": errors, "policy": "staging uniquement, accès du catalogue conservés"}
    report(Path(directory) / "ingestion", "Ingestion documentaire de staging", result)
    return result


def figures(out, catalog=Path("data/docs/catalog.json")):
    """Extrait les figures des seuls documents locaux publics du catalogue."""
    from l2_extract import extract
    out = Path(out)
    root = Path(catalog).parent.resolve()
    docs = []
    for entry in read_json(catalog):
        if entry.get("access") != "public":
            continue
        path = (root / entry["file"]).resolve()
        if path.parent != root or not path.is_file():
            continue
        digest = file_hash(path)
        target = out / "documents" / (digest + ".pdf")
        put_bytes(target, path.read_bytes())
        docs.append({"name": path.name, "source_url": "catalogue_local:" + path.name,
                     "license": "Document local autorisé par le catalogue", "license_url": "",
                     "attribution": "Catalogue local", "status": "staged",
                     "sha256": digest, "local_file": str(target.resolve())})
    manifest = out / "manifest.json"
    put_json(manifest, {"documents": docs})
    return extract(manifest, out / "extraction")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True)
    run(Path(p.parse_args().out))
