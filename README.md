# RAG multimodal agentique

Application de question-réponse sur un PDF (texte, tableaux, figures).

## Architecture
PDF → LlamaIndex (PyMuPDFReader, SentenceSplitter, PGVectorStore) + PyMuPDF (tableaux, images)
→ description des figures (Qwen2.5-VL) → embeddings BGE-M3 (texte) et CLIP (images)
→ PostgreSQL + pgvector → routeur + agent LangChain → LLM llama3.2:3b (Ollama)
→ réponse avec sources et figures → Streamlit

## Prérequis
Python 3.13, Docker Desktop, Ollama.

    ollama pull llama3.2:3b
    ollama pull qwen2.5vl:3b   (seulement pour indexer un nouveau PDF)

## Installation
    python -m venv venv
    venv\Scripts\activate
    pip install -r requirements.txt
    docker compose up -d

## Indexation
    python ingest.py "data/testMain.pdf"

## Lancement
    streamlit run app.py

## Variables d'environnement
- LLM_MODEL : LLM de génération (défaut llama3.2:3b)
- VLM_MODEL : modèle de vision (défaut qwen2.5vl:3b)
- USE_CLIP : 0 pour désactiver CLIP dans la recherche (économise ~600 Mo de RAM)