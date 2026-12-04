"""Orchestration agentique : choix de l'outil de recherche, gestion du contexte, génération.

- Routeur par mots-clés pour les questions explicites (figure / chiffre).
- Agent LangChain (llm + outils) pour les questions ambiguës.
- Le LLM rédige ensuite la réponse à partir du contexte retrouvé et de l'historique.
Variables d'environnement : LLM_MODEL (défaut llama3.2:3b), USE_CLIP (1 ou 0).
"""
import os
import re
from langchain.tools import tool
from langchain.agents import create_agent
from langchain_ollama import ChatOllama
from llama_index.core.vector_stores import VectorStoreQuery, MetadataFilters, MetadataFilter
from common import text_embed, text_store, clip_store, get_clip

LLM_MODEL = os.getenv("LLM_MODEL", "llama3.2:3b")
USE_CLIP = os.getenv("USE_CLIP", "1") == "1"
llm = ChatOllama(model=LLM_MODEL, temperature=0)

FIGURE_WORDS = ("figure", "schéma", "schema", "diagramme", "image", "illustration", "dessin")
TEXT_WORDS = ("score", "bleu", "formule", "tableau", "chiffre", "résultat", "resultat",
              "équation", "equation", "combien", "quel est", "quelle est")


# ---------- Recherches vectorielles ----------
def _search_text(query: str) -> str:
    """Texte, tableaux et descriptions : recherche BGE-M3 dans PGVector."""
    q = VectorStoreQuery(query_embedding=text_embed.get_query_embedding(query),
                         similarity_top_k=6)
    nodes = text_store.query(q).nodes
    return "\n\n".join(f"[p.{n.metadata['page']} | {n.metadata['type']}]\n{n.get_content()}"
                       for n in nodes)


def _search_images(query: str) -> str:
    """Figures : fusion de (1) descriptions via BGE-M3 et (2) CLIP texte -> image."""
    q1 = VectorStoreQuery(
        query_embedding=text_embed.get_query_embedding(query),
        similarity_top_k=2,
        filters=MetadataFilters(filters=[MetadataFilter(key="type", value="image")]))
    found = list(text_store.query(q1).nodes)

    if USE_CLIP:
        try:
            q2 = VectorStoreQuery(query_embedding=get_clip().encode(query).tolist(),
                                  similarity_top_k=2)
            found += list(clip_store.query(q2).nodes)
        except Exception as e:          # ex. mémoire insuffisante : on garde les descriptions
            print(f"CLIP indisponible : {e}")

    seen, out = set(), []
    for n in found:                      # fusion sans doublons (même fichier)
        p = n.metadata["path"]
        if p in seen:
            continue
        seen.add(p)
        out.append(f"[Figure page {n.metadata['page']}] fichier={p}\n{n.get_content()}")
    return "\n\n".join(out)


# ---------- Outils LangChain ----------
@tool
def search_text(query: str) -> str:
    """Cherche dans le texte et les tableaux du document (chiffres, formules, scores, définitions)."""
    return _search_text(query)


@tool
def search_images(query: str) -> str:
    """Cherche des figures ou schémas (descriptions + CLIP). Retourne page, fichier et description."""
    return _search_images(query)


agent = create_agent(
    llm, [search_text, search_images],
    system_prompt=("Tu es un agent de recherche. Pour une figure ou un schéma, appelle search_images. "
                   "Pour le texte, une formule ou un chiffre, appelle search_text. "
                   "Appelle au moins un outil."))


# ---------- Orchestration ----------
def _agent_context(question):
    out = agent.invoke({"messages": [{"role": "user", "content": question}]})
    return "\n\n".join(m.content for m in out["messages"] if m.type == "tool")


def retrieve(question):
    """Choisit l'outil et retourne (mode, contexte)."""
    q = question.lower()
    if any(w in q for w in FIGURE_WORDS):
        return "routeur → search_images", _search_images(question)
    if any(w in q for w in TEXT_WORDS):
        return "routeur → search_text", _search_text(question)
    ctx = _agent_context(question)       # question ambiguë : l'agent LangChain choisit
    if ctx.strip():
        return "agent LangChain", ctx
    return "secours → search_text", _search_text(question)


def ask_full(question, history=None):
    """Retourne un dict : answer, mode, sources (pages), images (chemins)."""
    mode, context = retrieve(question)
    if not context.strip():
        return {"answer": "Aucune information trouvée dans le document.",
                "mode": mode, "sources": [], "images": []}

    # Gestion du contexte conversationnel : les 4 derniers messages
    hist = ""
    if history:
        hist = "HISTORIQUE :\n" + "\n".join(
            f"{m['role']} : {m['content'][:300]}" for m in history[-4:]) + "\n\n"

    prompt = (
        "Réponds en français à la question en te basant UNIQUEMENT sur le contexte ci-dessous. "
        "N'invente rien : si un détail n'est pas dans le contexte, ne le mentionne pas. "
        "Pour un chiffre, cite la ligne exacte du tableau (modèle + valeur) et distingue base/big. "
        "Rédige 3 à 5 phrases. Ne cite pas les sources, elles sont ajoutées automatiquement.\n\n"
        f"{hist}CONTEXTE :\n{context}\n\nQUESTION : {question}")
    answer = llm.invoke(prompt).content
    answer = re.sub(r"\n*Sources?\s*:.*$", "", answer, flags=re.S | re.I).strip()

    # Sources calculées par le code : 3 premières pages du contexte (les plus proches)
    pages = []
    for p in re.findall(r"\[(?:Figure page |p\.)(\d+)", context):
        if p not in pages:
            pages.append(p)
    pages = pages[:3]

    images = [p for p in re.findall(r"fichier=(\S+)", context) if os.path.isfile(p)][:2]
    return {"answer": answer, "mode": mode, "sources": pages, "images": images}


def ask(question, history=None):
    """Version texte (tests en ligne de commande)."""
    r = ask_full(question, history)
    src = ("\n\nSources : page " + ", page ".join(r["sources"])) if r["sources"] else ""
    return f"{r['answer']}{src}\n\n(mode : {r['mode']})"