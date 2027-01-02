"""Encode une requête BGE ou une photo CLIP dans un processus local isolé."""
import json
import sys


def main():
    from model_paths import local_model

    request = json.load(sys.stdin)
    if request.get("operation") == "rerank":
        from contextlib import redirect_stdout
        with redirect_stdout(sys.stderr):
            from sentence_transformers import CrossEncoder
            from rerank import RERANK_MODEL, relevance_score
            model = CrossEncoder(local_model(RERANK_MODEL), local_files_only=True, device="cpu")
            scores = [relevance_score(v) for v in model.predict(
                request["pairs"], batch_size=request["batch_size"], show_progress_bar=False)]
        json.dump({"scores": scores}, sys.stdout, allow_nan=False)
        return
    if request.get("operation") == "clip_image":
        import base64
        from io import BytesIO
        from PIL import Image
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(local_model("sentence-transformers/clip-ViT-B-32"),
                                    local_files_only=True, device="cpu")
        with Image.open(BytesIO(base64.b64decode(request["image"], validate=True))) as image:
            with image.convert("RGB") as rgb:
                vector = model.encode(rgb, normalize_embeddings=True).tolist()
    elif "operation" not in request:
        from llama_index.embeddings.huggingface import HuggingFaceEmbedding
        model = HuggingFaceEmbedding(model_name=local_model("BAAI/bge-m3"),
                                     local_files_only=True)
        vector = model.get_query_embedding(request["query"])
    else:
        raise ValueError("Opération d'encodage inconnue.")
    json.dump({"embedding": vector}, sys.stdout, allow_nan=False)


if __name__ == "__main__":
    main()
