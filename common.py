"""Configuration commune : base PGVector, modèle d'embeddings texte, CLIP (chargé à la demande)."""
from llama_index.vector_stores.postgres import PGVectorStore
from llama_index.embeddings.huggingface import HuggingFaceEmbedding

DB = dict(host="localhost", port="5432", user="rag", password="rag", database="ragdb")

# Embeddings texte (texte, tableaux, descriptions de figures) : 1024 dimensions
text_embed = HuggingFaceEmbedding(model_name="BAAI/bge-m3")

# CLIP (texte ET images) : 512 dimensions. Chargé seulement quand il sert, pour économiser la RAM.
_clip = None


def get_clip():
    global _clip
    if _clip is None:
        from sentence_transformers import SentenceTransformer
        _clip = SentenceTransformer("clip-ViT-B-32")
    return _clip


# Deux tables PGVector (préfixe "data_" ajouté automatiquement par LlamaIndex)
text_store = PGVectorStore.from_params(**DB, table_name="text_chunks", embed_dim=1024)
clip_store = PGVectorStore.from_params(**DB, table_name="images_clip", embed_dim=512)