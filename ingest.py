"""Indexation d'un PDF : texte, tableaux, figures -> embeddings -> PGVector.

Pipeline LlamaIndex : PyMuPDFReader (lecture) -> Document -> SentenceSplitter -> TextNode -> PGVectorStore.
PyMuPDF sert à extraire les tableaux et les images.
Chaque passage reçoit les métadonnées : type, page, source, access, version, family.

Usage : python ingest.py "data/fichier.pdf" --access technicien --version 2.0 --family pompe
Variable d'environnement : VLM_MODEL (défaut qwen2.5vl:3b), modèle qui décrit les figures.
"""
import argparse
import os
import json
import hashlib
import pymupdf as fitz
import psycopg2
import ollama
from PIL import Image
from llama_index.core import Document
from llama_index.core.schema import TextNode
from llama_index.core.node_parser import SentenceSplitter
from llama_index.readers.file import PyMuPDFReader
from common import DB, text_embed, text_store, clip_store, get_clip
from roles import ROLES

VLM_MODEL = os.getenv("VLM_MODEL", "qwen2.5vl:3b")
CACHE = "data/descriptions.json"
PROMPT_VLM = "Décris précisément cette figure (type, éléments, légendes, rôle)."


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
    key = _hash(path)
    if key in cache:
        print(f"(cache) {path}")
        return cache[key]
    try:
        r = ollama.chat(model=VLM_MODEL, messages=[{
            "role": "user", "content": PROMPT_VLM, "images": [path]}])
        cache[key] = r["message"]["content"]
        _save_cache(cache)
        return cache[key]
    except Exception as e:
        print(f"VLM indisponible ({VLM_MODEL}) : {e}")
        return "Figure sans description (modèle de vision indisponible)."


def delete_existing(src):
    """Supprime les anciens passages du même document (même nom de fichier)."""
    conn = psycopg2.connect(**DB)
    conn.autocommit = True
    for table in ("data_text_chunks", "data_images_clip"):
        try:
            with conn.cursor() as cur:
                cur.execute(f"DELETE FROM {table} WHERE metadata_->>'source' = %s", (src,))
        except psycopg2.errors.UndefinedTable:
            pass  # première ingestion : la table n'existe pas encore
    conn.close()


def ingest(pdf_path, access="public", version="1.0", family="general"):
    if access not in ROLES:
        raise ValueError(f"Niveau d'accès inconnu : {access} (attendu : {list(ROLES)})")
    psycopg2.connect(**DB).close()   # échoue tout de suite si la base est éteinte
    print("Connexion à la base OK")

    os.makedirs("data/images", exist_ok=True)
    cache = _load_cache()
    doc = fitz.open(pdf_path)
    src = os.path.basename(pdf_path)
    stem = os.path.splitext(src)[0]
    base = {"source": src, "access": access, "version": version, "family": family}
    splitter = SentenceSplitter(chunk_size=512, chunk_overlap=64)
    text_nodes, img_nodes = [], []

    # Lecture du texte par LlamaIndex : un Document par page
    li_docs = PyMuPDFReader().load_data(file_path=pdf_path, metadata=False)
    page_texts = [d.text for d in li_docs]
    print(f"LlamaIndex : {len(li_docs)} pages lues")

    for pno, page in enumerate(doc, start=1):
        # TEXTE
        txt = page_texts[pno - 1] if pno - 1 < len(page_texts) else page.get_text()
        if txt.strip():
            d = Document(text=txt, metadata={"type": "text", "page": pno, **base})
            text_nodes.extend(splitter.get_nodes_from_documents([d]))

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

        # IMAGES raster intégrées (icônes < 100 px ignorées)
        paths = []
        for j, img in enumerate(page.get_images(full=True)):
            data = doc.extract_image(img[0])
            if data["width"] < 100 or data["height"] < 100:
                continue
            p = f"data/images/{stem}_p{pno}_{j}.{data['ext']}"
            with open(p, "wb") as f:
                f.write(data["image"])
            paths.append(p)

        # Figures vectorielles : rendu de la page entière
        if not paths and "Figure" in txt:
            p = f"data/images/{stem}_page{pno}.png"
            page.get_pixmap(dpi=130).save(p)
            paths.append(p)

        for p in paths:
            print(f"Description de {p} ...")
            desc = describe_image(p, cache)
            meta = {"type": "image", "page": pno, "path": p, **base}
            text_nodes.append(TextNode(text=f"Figure (page {pno}): {desc}", metadata=meta))
            vec = get_clip().encode(Image.open(p)).tolist()
            img_nodes.append(TextNode(text=desc, embedding=vec, metadata=dict(meta)))

    if not text_nodes:
        print("Aucun contenu extrait : insertion annulée.")
        return
    if not any(n.metadata.get("type") == "table" for n in text_nodes):
        print("Avertissement : aucun tableau détecté dans ce document.")

    total = len(text_nodes)
    for i, n in enumerate(text_nodes, 1):
        n.embedding = text_embed.get_text_embedding(n.get_content())
        if i % 10 == 0 or i == total:
            print(f"Embeddings {i}/{total}")

    delete_existing(src)
    text_store.add(text_nodes)
    if img_nodes:
        clip_store.add(img_nodes)
    print(f"{len(text_nodes)} noeuds (accès {access}, v{version}), {len(img_nodes)} images CLIP")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Indexe un PDF dans PGVector")
    ap.add_argument("pdf")
    ap.add_argument("--access", default="public", choices=list(ROLES))
    ap.add_argument("--version", default="1.0")
    ap.add_argument("--family", default="general")
    a = ap.parse_args()
    ingest(a.pdf, a.access, a.version, a.family)