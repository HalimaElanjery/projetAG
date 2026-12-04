"""Interface Streamlit : chargement d'un PDF, questions, réponses sourcées avec figures."""
import os
import streamlit as st
from ingest import ingest
from agent import ask_full

st.title("RAG multimodal agentique")
st.caption("PDF → LlamaIndex / PyMuPDF → BGE-M3 + CLIP → PGVector → agent LangChain → LLM (Ollama)")

# --- Chargement et indexation d'un PDF ---
pdf = st.file_uploader("Charger un PDF", type="pdf")
if pdf and st.button("Indexer"):
    os.makedirs("data", exist_ok=True)
    path = f"data/{pdf.name}"
    with open(path, "wb") as f:
        f.write(pdf.getbuffer())
    try:
        with st.spinner("Extraction + indexation (peut être long sans GPU)..."):
            ingest(path)
        st.success("Indexation terminée")
    except Exception as e:
        st.error(f"Indexation impossible : {e}")


def show(m):
    """Affiche un message, ses sources et ses figures."""
    with st.chat_message(m["role"]):
        st.write(m["content"])
        if m.get("sources"):
            st.caption("Sources : page " + ", page ".join(m["sources"]))
        for img in m.get("images", []):
            st.image(img, caption=img, width=400)
        if m.get("mode"):
            st.caption(f"Mode : {m['mode']}")


# --- Conversation ---
if "hist" not in st.session_state:
    st.session_state.hist = []
for m in st.session_state.hist:
    show(m)

if q := st.chat_input("Votre question"):
    user_msg = {"role": "user", "content": q}
    show(user_msg)
    with st.spinner("Réflexion..."):
        r = ask_full(q, st.session_state.hist)
    bot_msg = {"role": "assistant", "content": r["answer"], "sources": r["sources"],
               "images": r["images"], "mode": r["mode"]}
    show(bot_msg)
    st.session_state.hist += [user_msg, bot_msg]