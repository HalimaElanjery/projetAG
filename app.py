
"""Interface Streamlit : upload d'un PDF, questions, réponses sourcées avec figures."""

import os
import streamlit as st
import psycopg2
from common import DB
from ingest import ingest
from agent import ask_full

st.set_page_config(page_title="RAG multimodal agentique", page_icon="📄", layout="wide")

# ---------- Style ----------
st.markdown("""
<style>
.block-container {padding-top: 1.5rem; max-width: 1100px;}
.hero {
    background: linear-gradient(135deg, #4F46E5 0%, #7C3AED 100%);
    color: white; padding: 1.4rem 1.8rem; border-radius: 16px; margin-bottom: 1.2rem;
}
.hero h1 {color: white; margin: 0; font-size: 1.8rem;}
.hero p {margin: .3rem 0 0 0; opacity: .9; font-size: .95rem;}
.badge {
    display: inline-block; padding: 2px 10px; margin: 2px 6px 2px 0;
    border-radius: 999px; font-size: .78rem; font-weight: 600;
}
.badge-src {background: #E0E7FF; color: #3730A3;}
.badge-mode {background: #DCFCE7; color: #166534;}
.badge-agent {background: #FEF3C7; color: #92400E;}
section[data-testid="stSidebar"] {border-right: 1px solid #E5E7EB;}
div[data-testid="stMetric"] {
    background: #F3F4F8; padding: .6rem .8rem; border-radius: 12px;
}
</style>
""", unsafe_allow_html=True)

EXAMPLES = [
    "Quel score BLEU obtient le Transformer big sur EN-DE ?",
    "Que montre le schéma de l'architecture du Transformer ?",
    "Que montre la figure sur le scaled dot-product attention ?",
    "Quelle est la formule de l'attention ?",
    "Explique le multi-head attention",
]

# ---------- État de session ----------
if "hist" not in st.session_state:
    st.session_state.hist = []
if "pending" not in st.session_state:
    st.session_state.pending = None


@st.cache_data(ttl=20)
def db_stats():
    """Nombre de passages et d'images en base (None si la base est injoignable)."""
    try:
        conn = psycopg2.connect(**DB)
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM data_text_chunks")
            t = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM data_images_clip")
            i = cur.fetchone()[0]
        conn.close()
        return t, i
    except Exception:
        return None


# ---------- Barre latérale ----------
with st.sidebar:
    st.markdown("### 📄 RAG multimodal")
    st.caption("Texte • Tableaux • Figures")

    stats = db_stats()
    if stats:
        st.success("Base PGVector connectée")
        c1, c2 = st.columns(2)
        c1.metric("Passages", stats[0])
        c2.metric("Images CLIP", stats[1])
    else:
        st.error("Base injoignable : lance `docker compose up -d`")

    st.divider()

    # NOUVEAU : Sélection du rôle utilisateur
    role = st.selectbox(
        "Rôle de l'utilisateur (démo)",
        ["public", "technicien", "responsable"]
    )

    if st.session_state.get("role") != role:
        st.session_state.role = role
        st.session_state.hist = []

    st.markdown("**Indexer un PDF**")
    pdf = st.file_uploader("Charger un PDF", type="pdf", label_visibility="collapsed")

    if pdf and st.button("Indexer ce PDF", use_container_width=True, type="primary"):
        os.makedirs("data", exist_ok=True)
        path = f"data/{pdf.name}"
        with open(path, "wb") as f:
            f.write(pdf.getbuffer())
        try:
            with st.spinner("Extraction + indexation (long sans GPU)..."):
                ingest(path)
            db_stats.clear()
            st.success("Indexation terminée")
        except Exception as e:
            st.error(f"Indexation impossible : {e}")

    st.divider()
    st.markdown("**Questions d'exemple**")

    for i, ex in enumerate(EXAMPLES):
        if st.button(ex, key=f"ex{i}", use_container_width=True):
            st.session_state.pending = ex

    st.divider()

    if st.button("🗑️ Effacer la conversation", use_container_width=True):
        st.session_state.hist = []
        st.rerun()

    st.caption(
        "LLM : llama3.2:3b (Ollama)  \n"
        "Embeddings : BGE-M3 + CLIP  \n"
        "Base : PostgreSQL + pgvector"
    )


# ---------- En-tête ----------
st.markdown("""
<div class="hero">
    <h1>Assistant documentaire multimodal</h1>
    <p>Posez une question sur le PDF indexé : la réponse cite les pages et affiche les figures retrouvées.</p>
</div>
""", unsafe_allow_html=True)


def show(m):
    """Affiche un message avec ses badges de sources, son mode et ses figures."""

    avatar = "🧑‍🔧" if m["role"] == "user" else "🤖"

    with st.chat_message(m["role"], avatar=avatar):
        st.markdown(m["content"])

        if m["role"] == "assistant":

            # NOUVEAU : Affichage des références détaillées
            refs = m.get("refs") or [
                f"page {p}" for p in m.get("sources", [])
            ]

            badges = "".join(
                f'<span class="badge badge-src">📄 {r}</span>'
                for r in refs
            )

            mode = m.get("mode", "")
            css = "badge-agent" if "agent" in mode.lower() else "badge-mode"

            if mode:
                badges += f'<span class="badge {css}">⚙️ {mode}</span>'

            if badges:
                st.markdown(badges, unsafe_allow_html=True)

            imgs = [p for p in m.get("images", []) if os.path.isfile(p)]

            if imgs:
                cols = st.columns(len(imgs))
                for col, img in zip(cols, imgs):
                    col.image(
                        img,
                        caption=os.path.basename(img),
                        use_container_width=True
                    )


# ---------- Conversation ----------
if not st.session_state.hist:
    st.info(
        "👈 Cliquez sur une question d'exemple dans la barre latérale, "
        "ou écrivez la vôtre ci-dessous."
    )

for m in st.session_state.hist:
    show(m)

q = st.chat_input("Votre question sur le document...")

if not q and st.session_state.pending:
    q, st.session_state.pending = st.session_state.pending, None

if q:
    user_msg = {"role": "user", "content": q}
    show(user_msg)

    with st.spinner("Recherche et génération en cours (environ 1 minute)..."):
        try:
            # NOUVEAU : Transmission du rôle à l'agent
            r = ask_full(q, st.session_state.hist, role)

            bot_msg = {
                "role": "assistant",
                "content": r["answer"],
                "sources": r["sources"],
                "refs": r["refs"],
                "images": r["images"],
                "mode": r["mode"]
            }

        except Exception as e:
            bot_msg = {
                "role": "assistant",
                "content": f"Erreur : {e}",
                "sources": [],
                "refs": [],
                "images": [],
                "mode": ""
            }

    show(bot_msg)
    st.session_state.hist += [user_msg, bot_msg]
