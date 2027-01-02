"""Interface Streamlit : questions documentaires (rôles, citations, incertitude) et tickets avec approbation humaine."""
import html
import hashlib
import os
import streamlit as st
import psycopg2
import requests
from db_config import DB

st.set_page_config(page_title="RAG multimodal agentique", page_icon="📄", layout="wide")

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
.badge-clar {background: #E0F2FE; color: #075985;}
.badge-unc-faible {background: #DCFCE7; color: #166534;}
.badge-unc-moyenne {background: #FEF3C7; color: #92400E;}
.badge-unc-elevee {background: #FEE2E2; color: #991B1B;}
section[data-testid="stSidebar"] {border-right: 1px solid #E5E7EB;}
div[data-testid="stMetric"] {background: #F3F4F8; padding: .6rem .8rem; border-radius: 12px;}
</style>
""", unsafe_allow_html=True)

EXAMPLES = [
    "Quel score BLEU obtient le Transformer big sur EN-DE ?",
    "Que montre le schéma de l'architecture du Transformer ?",
    "Quel est l'intervalle de graissage de la pompe P-200 ?",
    "Quel est le coût de remplacement complet de la pompe P-200 ?",
    "Quelles sont les consignes de sécurité avant intervention ?",
    "Explique le multi-head attention",
]
UNC_LABEL = {"faible": "faible", "moyenne": "moyenne", "elevee": "élevée"}
ROLE_TO_USER = {"public": "visiteur", "technicien": "alice", "responsable": "bob"}   # identités de démonstration

for key, default in [("hist", []), ("pending", None), ("ticket_view", None), ("ticket_msg", None)]:
    if key not in st.session_state:
        st.session_state[key] = default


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
    st.caption("Texte • Tableaux • Figures • Tickets")

    stats = db_stats()
    if stats:
        st.success("Base PGVector connectée")
        c1, c2 = st.columns(2)
        c1.metric("Passages", stats[0])
        c2.metric("Images CLIP", stats[1])
    else:
        st.error("Base injoignable : lance `docker compose up -d`")

    role = st.selectbox("Rôle documentaire (démo)", ["public", "technicien", "responsable"])
    user_id = ROLE_TO_USER[role]
    st.caption(f"Identité documentaire de démonstration : **{user_id}**")
    ticket_api_token = st.text_input(
        "Jeton API maintenance", value=os.getenv("MAINTIDOC_TICKET_TOKEN", ""),
        type="password", key="ticket_api_token",
        help="Jeton Bearer mappé côté API à une identité autorisée. Le rôle documentaire ne vaut pas authentification.")
    ticket_api_url = os.getenv("MAINTIDOC_API_URL", "http://127.0.0.1:8000").rstrip("/")
    token_fingerprint = hashlib.sha256(ticket_api_token.encode("utf-8")).hexdigest() if ticket_api_token else ""
    if st.session_state.get("ticket_token_fingerprint") != token_fingerprint:
        st.session_state.ticket_view = None
        st.session_state.ticket_msg = None
        st.session_state.hist = []
        st.session_state.ticket_token_fingerprint = token_fingerprint
    if st.session_state.get("role") != role:
        st.session_state.role = role
        st.session_state.hist = []            # une réponse d'un rôle ne sert pas de contexte à un autre

    st.divider()
    st.markdown("**Indexer un PDF**")
    pdf = st.file_uploader("Charger un PDF", type="pdf", label_visibility="collapsed")
    up_access = st.selectbox("Niveau d'accès du document", ["public", "technicien", "responsable"])
    up_version = st.text_input("Version du document", "1.0")
    if pdf and st.button("Indexer ce PDF", use_container_width=True, type="primary"):
        try:
            identity = requests.get(f"{ticket_api_url}/identity",
                                    headers={"Authorization": f"Bearer {ticket_api_token}"},
                                    timeout=15)
            identity.raise_for_status()
            if identity.json().get("role") != "responsable":
                st.error("L’indexation exige une identité responsable authentifiée.")
                st.stop()
            digest = hashlib.sha256(pdf.getbuffer())
            digest.update(up_version.encode("utf-8"))
            folder = os.path.join("data", "uploads", digest.hexdigest())
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, os.path.basename(pdf.name))
            try:
                with open(path, "xb") as f:
                    f.write(pdf.getbuffer())
            except FileExistsError:
                pass  # Même contenu et même version déjà conservés.
            with st.spinner("Extraction + indexation (long sans GPU)..."):
                from ingest import ingest
                indexed = ingest(path, up_access, up_version)
            db_stats.clear()
            if indexed:
                st.success("Indexation terminée")
            else:
                st.info("Document déjà indexé ou sans contenu exploitable.")
        except Exception:
            st.error("Indexation impossible ou autorisation insuffisante.")

    st.divider()
    st.markdown("**Questions d'exemple**")
    for i, ex in enumerate(EXAMPLES):
        if st.button(ex, key=f"ex{i}", use_container_width=True):
            st.session_state.pending = ex

    st.divider()
    if st.button("🗑️ Effacer la conversation", use_container_width=True):
        st.session_state.hist = []
        st.rerun()

    st.caption("LLM : llama3.2:3b (Ollama)  \nEmbeddings : BGE-M3 + CLIP  \nBase : PostgreSQL + pgvector")

# ---------- En-tête ----------
st.markdown("""
<div class="hero">
  <h1>Assistant documentaire multimodal</h1>
  <p>Réponses sourcées, niveau d'incertitude, accès par rôle, tickets de maintenance soumis à approbation humaine.</p>
</div>
""", unsafe_allow_html=True)


def show(m):
    """Affiche un message avec citations, incertitude, mode et figures."""
    avatar = "🧑‍🔧" if m["role"] == "user" else "🤖"
    with st.chat_message(m["role"], avatar=avatar):
        st.markdown(m["content"])
        if m["role"] == "assistant":
            if m.get("visual_observations"):
                visual_title = ("Description manuelle fournie par l'utilisateur"
                                if "description manuelle" in m.get("mode", "").lower()
                                else "Observations visuelles à confirmer")
                st.markdown(f"**{visual_title}**")
                for observation in m["visual_observations"]:
                    st.write(observation)
            badges = ""
            if m.get("clarification_needed"):
                badges += '<span class="badge badge-clar">❓ précision demandée</span>'
            for c in m.get("citations", []):
                label = html.escape(f"{c['document']} v{c['version']} p.{c['page']}")
                badges += f'<span class="badge badge-src">📄 {label}</span>'
            unc = m.get("uncertainty")
            if unc in UNC_LABEL:
                badges += f'<span class="badge badge-unc-{unc}">🎯 incertitude {UNC_LABEL[unc]}</span>'
            mode = m.get("mode", "")
            if mode:
                css = "badge-agent" if "agent" in mode.lower() else "badge-mode"
                badges += f'<span class="badge {css}">⚙️ {html.escape(mode)}</span>'
            if badges:
                st.markdown(badges, unsafe_allow_html=True)
            imgs = [p for p in m.get("images", []) if os.path.isfile(p)]
            if imgs:
                cols = st.columns(len(imgs))
                for col, img in zip(cols, imgs):
                    col.image(img, caption=os.path.basename(img), use_container_width=True)


tab_q, tab_t, tab_validation = st.tabs(["💬 Questions", "🎫 Ticket de maintenance", "🔬 Validation étape 2"])

with tab_validation:
    from streamlit_l2_validation import render_validation
    render_validation(ticket_api_url, ticket_api_token, role)

# ---------- Onglet Questions ----------
with tab_q:
    with st.expander("Question avec une photographie"):
        photo = st.file_uploader("Photographie de l’équipement", type=["jpg", "jpeg", "png", "webp"], key="equipment_photo")
        photo_question = st.text_input("Question sur la photographie", key="photo_question")
        photo_reference = st.text_input("Référence de l’équipement (facultative)",
                                        max_chars=64, key="photo_reference")
        manual_description = st.text_area(
            "Description manuelle (si l’analyse automatique échoue)",
            max_chars=1000, key="photo_manual_description",
            help="Décrivez seulement ce que vous observez. Cette description sera utilisée sans appeler le VLM.",
        )
        if photo:
            st.image(photo, caption="Aperçu de la photographie")
        if st.button("Analyser la photographie", disabled=not photo):
            with st.spinner("Analyse visuelle et recherche documentaire..."):
                try:
                    response = requests.post(
                        os.getenv("MAINTIDOC_API_URL", "http://127.0.0.1:8000").rstrip("/") + "/ask-photo",
                        files={"photo": (photo.name, photo.getvalue(), photo.type)},
                        data={"question": photo_question, "role": role,
                              "visual_description": manual_description,
                              "equipment_reference": photo_reference},
                        headers=({"Authorization": f"Bearer {ticket_api_token}"}
                                 if ticket_api_token else {}),
                        timeout=float(os.getenv("PHOTO_TIMEOUT_SECONDS", "600")),
                    )
                    response.raise_for_status()
                    result = response.json()
                    st.session_state.hist += [
                        {"role": "user", "content": (photo_question or "Analyse de la photographie envoyée.")
                         + (f"\nRéférence déclarée : {photo_reference}" if photo_reference.strip() else "")
                         + (f"\nDescription fournie : {manual_description.strip()}"
                            if manual_description.strip() else "")},
                        {"role": "assistant", "content": result["answer"], **{
                            key: result.get(key, default) for key, default in (
                                ("citations", []), ("uncertainty", "elevee"),
                                ("clarification_needed", False), ("images", []),
                                ("mode", ""), ("visual_observations", []),
                            )
                        }},
                    ]
                    st.rerun()
                except requests.HTTPError as exc:
                    status = exc.response.status_code if exc.response is not None else "inconnu"
                    st.error(f"Analyse refusée par l’API (HTTP {status}). Vérifiez le fichier, le rôle et les services.")
                except (requests.RequestException, ValueError, KeyError):
                    st.error("Réponse API indisponible ou invalide. Vérifiez que l’API est démarrée.")
    if not st.session_state.hist:
        st.info("👈 Cliquez sur une question d'exemple, ou écrivez la vôtre ci-dessous.")
    for m in st.session_state.hist:
        show(m)

# ---------- Onglet Ticket ----------
with tab_t:
    st.markdown("Décrivez le problème en nommant **un seul équipement** (pompe P-200 ou compresseur C-310). "
                "L'assistant consulte l'historique, prépare un brouillon, puis **attend votre décision**. "
                "Aucun ticket n'est créé sans votre approbation.")
    view = st.session_state.ticket_view

    if view is None or not view.get("paused"):
        if st.session_state.ticket_msg:
            level, text = st.session_state.ticket_msg
            getattr(st, level)(text)
        req = st.text_area("Demande", placeholder="Ex. : Le compresseur C-310 a eu deux défauts F11, prépare un ticket.",
                           key="ticket_request")
        if st.button("Préparer un brouillon de ticket", type="primary", disabled=not ticket_api_token):
            if len(req.strip()) < 5:
                st.warning("Décrivez le problème en quelques mots.")
            else:
                with st.spinner("Consultation de l'historique (MCP) et préparation du brouillon..."):
                    try:
                        response = requests.post(
                            f"{ticket_api_url}/agent/requests", json={"question": req.strip()},
                            headers={"Authorization": f"Bearer {ticket_api_token}"}, timeout=180)
                        response.raise_for_status()
                        v = response.json()
                    except (requests.RequestException, ValueError):
                        v = {"paused": False, "status": "error",
                             "message": "Demande refusée ou API maintenance indisponible. Vérifiez le jeton et les services."}
                if v["paused"]:
                    st.session_state.ticket_view = v
                    st.session_state.ticket_msg = None
                else:
                    kind = "warning" if v["status"] in ("clarification", "duplicate_open") else "error"
                    st.session_state.ticket_msg = (kind, v.get("message") or "Demande non traitée.")
                st.rerun()
    else:
        d = view["draft"]
        st.warning("⏳ **Approbation requise.** Vérifiez le brouillon exact ci-dessous : il sera créé tel quel.")
        st.markdown(f"**Équipement :** `{d['equipment_id']}`  \n**Titre :** {html.escape(d['title'])}")
        st.markdown("**Description :**")
        st.code(d["description"], language="text")
        st.caption(f"Empreinte du contenu : `{view['content_hash'][:16]}…` · Identité déterminée par le jeton API")
        with st.expander("Interventions consultées via MCP"):
            for h in view["history"]:
                st.markdown(f"- {h['date']} ({h['type']}) : {h['summary']}")
            if view["open_tickets"]:
                st.markdown("**Tickets déjà ouverts :** " + ", ".join(f"n°{t['id']}" for t in view["open_tickets"]))
        with st.expander("Références documentaires (texte non interprété)"):
            for doc in view["docs"]:
                st.markdown(f"**{html.escape(doc['ref'])}**")
                st.code(doc["text"], language="text")
        c_ok, c_no = st.columns(2)
        if c_ok.button("✅ Approuver et créer le ticket", type="primary", use_container_width=True,
                       disabled=not ticket_api_token):
            with st.spinner("Transmission de l'approbation explicite..."):
                try:
                    response = requests.post(
                        f"{ticket_api_url}/agent/requests/{view['thread_id']}/decision",
                        json={"approved": True, "content_hash": view["content_hash"]},
                        headers={"Authorization": f"Bearer {ticket_api_token}"}, timeout=180)
                    response.raise_for_status()
                    res = response.json()
                except (requests.RequestException, ValueError):
                    res = {"status": "error", "message": "Approbation refusée ou API maintenance indisponible."}
            st.session_state.ticket_view = None
            if res["status"] == "created":
                st.session_state.ticket_msg = ("success", res["message"])
            else:
                st.session_state.ticket_msg = ("error", res.get("message") or "Création refusée.")
            st.rerun()
        if c_no.button("❌ Annuler", use_container_width=True, disabled=not ticket_api_token):
            try:
                response = requests.post(
                    f"{ticket_api_url}/agent/requests/{view['thread_id']}/decision",
                    json={"approved": False, "content_hash": view["content_hash"]},
                    headers={"Authorization": f"Bearer {ticket_api_token}"}, timeout=180)
                response.raise_for_status()
                res = response.json()
            except (requests.RequestException, ValueError):
                res = {"status": "error", "message": "Annulation non confirmée par l'API maintenance."}
            st.session_state.ticket_view = None
            st.session_state.ticket_msg = ("info", res.get("message") or "Création annulée : aucun ticket créé.")
            st.rerun()

# ---------- Saisie des questions (hors onglets) ----------
q = st.chat_input("Votre question sur les documents...")
if not q and st.session_state.pending:
    q, st.session_state.pending = st.session_state.pending, None

if q:
    user_msg = {"role": "user", "content": q}
    with st.spinner("Recherche et génération en cours (environ 1 minute)..."):
        try:
            response = requests.post(
                f"{ticket_api_url}/ask",
                json={"question": q, "history": st.session_state.hist, "role": role},
                headers=({"Authorization": f"Bearer {ticket_api_token}"} if ticket_api_token else {}),
                timeout=float(os.getenv("RAG_TIMEOUT_SECONDS", "300")),
            )
            response.raise_for_status()
            r = response.json()
            bot_msg = {"role": "assistant", "content": r["answer"], "citations": r["citations"],
                       "uncertainty": r["uncertainty"], "clarification_needed": r["clarification_needed"],
                       "images": r["images"], "mode": r["mode"]}
        except (requests.RequestException, ValueError, KeyError):
            bot_msg = {"role": "assistant", "content": "Recherche indisponible ou rôle non autorisé. Vérifiez le jeton API.",
                       "citations": [],
                       "uncertainty": None, "clarification_needed": False, "images": [], "mode": ""}
    st.session_state.hist += [user_msg, bot_msg]
    st.rerun()
