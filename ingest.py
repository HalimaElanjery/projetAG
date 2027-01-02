"""Indexation d'un PDF : texte, tableaux, figures -> embeddings -> PGVector.

Pipeline LlamaIndex : PyMuPDFReader (lecture) -> Document -> SentenceSplitter -> TextNode -> PGVectorStore.
PyMuPDF sert à extraire les tableaux et les images.
Chaque passage reçoit les métadonnées : type, page, source, access, version, family.

Usage : python ingest.py "data/fichier.pdf" --access technicien --version 2.0 --family pompe
Variable d'environnement : VLM_MODEL (défaut moondream:1.8b), modèle qui décrit les figures.
"""
import argparse
import os
import json
import hashlib
import pymupdf as fitz
import psycopg2
from PIL import Image
from llama_index.core.schema import TextNode
from llama_index.core.node_parser import SentenceSplitter
from llama_index.readers.file import PyMuPDFReader
from common import DB, text_embed, text_store, clip_store, get_clip
from multimodal_search import validate_vector
from roles import ROLES
from document_text import page_text, page_nodes
from pdf_figures import extract_figures, figure_id
from contextlib import closing
from vlm_config import VLM_MODEL

CACHE = "data/descriptions.json"
PROMPT_VLM = ("Décris en français les éléments visibles de cette figure. "
              "Recopie uniquement les légendes lisibles. Signale les éléments incertains.")


def _hash(path):
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()


def _load_cache():
    """Cache des descriptions, indexé par empreinte de l'image."""
    if not os.path.exists(CACHE):
        return {}
    with open(CACHE, encoding="utf-8") as f:
        raw = json.load(f)
    return {(_hash(k) if os.path.isfile(k) else k): v for k, v in raw.items()}


def _save_cache(cache):
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)


def describe_image(path, cache):
    """Décrit une figure avec le VLM (résultat mis en cache)."""
    from photo_analysis import _image_bytes, _ollama_client
    from vlm_config import generation_options
    key = VLM_MODEL + ":" + _hash(path)
    if key in cache:
        print(f"(cache) {path}")
        return cache[key]
    try:
        with Image.open(path) as image:
            data = _image_bytes(image)
        r = _ollama_client().chat(model=VLM_MODEL, options=generation_options(), messages=[{
            "role": "user", "content": PROMPT_VLM, "images": [data]}])
        content = r["message"]["content"]
        if not isinstance(content, str) or not content.strip() or getattr(r, "done_reason", None) == "length":
            raise ValueError("Description vide ou tronquée")
        cache[key] = content.strip()
        _save_cache(cache)
        return cache[key]
    except Exception as e:
        print(f"VLM indisponible ({VLM_MODEL}, {type(e).__name__}).")
        return ""


def document_exists(src, version):
    """Détecte une version déjà indexée sans modifier les données."""
    with closing(psycopg2.connect(**DB)) as conn:
        conn.set_session(readonly=True)
        with conn.cursor() as cur:
            for table in ("data_text_chunks", "data_images_clip"):
                cur.execute("SELECT to_regclass(%s)", (table,))
                if cur.fetchone()[0] is None:
                    continue
                cur.execute(f"SELECT EXISTS (SELECT 1 FROM {table} "
                            "WHERE metadata_->>'source' = %s "
                            "AND COALESCE(metadata_->>'version', %s) = %s)",
                            (src, "1.0", str(version)))
                if cur.fetchone()[0]:
                    return True
    return False


def ingest(pdf_path, access="public", version="1.0", family="general"):
    if access not in ROLES:
        raise ValueError(f"Niveau d'accès inconnu : {access} (attendu : {list(ROLES)})")
    src = os.path.basename(pdf_path)
    if document_exists(src, version):
        print("Document et version déjà indexés : ingestion ignorée.")
        return False
    image_key = hashlib.sha256(f"{src}\0{version}\0{_hash(pdf_path)}".encode()).hexdigest()[:20]
    image_dir = os.path.join("data", "images", image_key)
    os.makedirs(image_dir, exist_ok=True)
    cache = _load_cache()
    doc = fitz.open(pdf_path)
    base = {"source": src, "access": access, "version": version, "family": family}
    splitter = SentenceSplitter(chunk_size=512, chunk_overlap=64)
    text_nodes, img_nodes = [], []

    # Lecture du texte par LlamaIndex : un Document par page
    li_docs = PyMuPDFReader().load_data(file_path=pdf_path, metadata=False)
    page_texts = [d.text for d in li_docs]
    print(f"LlamaIndex : {len(li_docs)} pages lues")

    for pno, page in enumerate(doc, start=1):
        # TEXTE
        raw = page_texts[pno - 1] if pno - 1 < len(page_texts) else None
        txt, extraction = page_text(page, raw)
        if extraction == "ocr_unavailable":
            print(f"Page {pno} : OCR indisponible, texte non extrait.")
        if txt.strip():
            text_nodes.extend(page_nodes(txt, {"type": "text", "page": pno,
                                               "extraction": extraction, **base}, splitter))

        # TABLEAUX : convertis en markdown (tolérant aux erreurs mémoire)
        try:
            found = page.find_tables()
            tables = found.tables if found is not None else []
        except Exception as e:
            print(f"Tableaux page {pno} ignorés : {e}")
            tables = []
        for tab in tables:
            text_nodes.append(TextNode(
                text=f"Tableau (page {pno}):\n{tab.to_markdown()}",
                metadata={"type": "table", "page": pno, **base}))

        for j, asset in enumerate(extract_figures(doc, page, txt)):
            filename = (f"page{pno}.png" if asset.kind == "page_render"
                        else f"p{pno}_{j}.{asset.extension}")
            p = os.path.join(image_dir, filename)
            with open(p, "wb") as f:
                f.write(asset.data)
            print(f"Description de {p} ...")
            desc = describe_image(p, cache)
            meta = {"type": "image", "page": pno, "path": p, "figure_kind": asset.kind,
                    "figure_id": figure_id(src, version, pno, asset.data),
                    "page_caption": asset.page_caption, **base}
            text_nodes.append(TextNode(text=f"Figure (page {pno}): {desc or asset.page_caption or 'Sans description visuelle vérifiée.'}", metadata=meta))
            with Image.open(p) as image, image.convert("RGB") as rgb:
                vec = validate_vector(get_clip().encode(rgb, normalize_embeddings=True)).tolist()
            img_nodes.append(TextNode(text=desc or asset.page_caption, embedding=vec, metadata=dict(meta)))

    if not text_nodes:
        print("Aucun contenu extrait : insertion annulée.")
        doc.close()
        return False
    if not any(n.metadata.get("type") == "table" for n in text_nodes):
        print("Avertissement : aucun tableau détecté dans ce document.")

    total = len(text_nodes)
    for i, n in enumerate(text_nodes, 1):
        n.embedding = text_embed.get_text_embedding(n.get_content())
        if i % 10 == 0 or i == total:
            print(f"Embeddings {i}/{total}")

    text_store.add(text_nodes)
    if img_nodes:
        clip_store.add(img_nodes)
    print(f"{len(text_nodes)} noeuds (accès {access}, v{version}), {len(img_nodes)} images CLIP")
    doc.close()
    return True


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Indexe un PDF dans PGVector")
    ap.add_argument("pdf")
    ap.add_argument("--access", default="public", choices=list(ROLES))
    ap.add_argument("--version", default="1.0")
    ap.add_argument("--family", default="general")
    a = ap.parse_args()
    ingest(a.pdf, a.access, a.version, a.family)
