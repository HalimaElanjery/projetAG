"""Outils de validation L2 en staging pour l’interface Streamlit."""
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

import requests
import streamlit as st

ROOT = Path(__file__).resolve().parent / "staging_l2" / "experiments"


def read_result(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def run_local(script, args):
    env = os.environ.copy()
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1",
               OMP_NUM_THREADS="2", MKL_NUM_THREADS="2")
    return subprocess.run([sys.executable, "-B", script, *map(str, args)],
                          cwd=ROOT.parents[1], env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=1200)


def render_validation(api_url, token, role):
    st.subheader("Validation multimodale — étape 2")
    st.caption("Essais de démonstration et mesures expérimentales. Les résultats restent en staging.")
    photos, dataset, metrics = st.tabs(["Photos et sources", "Dataset", "Métriques"])
    operator = False
    if token:
        try:
            identity_response = requests.get(api_url + "/identity", headers={"Authorization": "Bearer " + token}, timeout=10)
            operator = identity_response.ok and identity_response.json().get("role") == "responsable"
        except (requests.RequestException, ValueError):
            pass
    with photos:
        files = st.file_uploader("Choisir jusqu’à 5 photographies autorisées", type=["jpg", "jpeg", "png", "webp"],
                                 accept_multiple_files=True, key="l2_photos")
        question = st.text_input("Question commune aux photos", key="l2_photo_question")
        if len(files) > 5:
            st.warning("Sélectionnez au maximum cinq photos.")
        for photo in files[:5]:
            st.image(photo, caption=photo.name, width=220)
        if st.button("Tester les photos via FastAPI", disabled=not files or len(files) > 5 or not token):
            results = []
            for photo in files:
                if photo.size > 10 * 1024 * 1024:
                    results.append({"file": photo.name, "error": "Limite de 10 Mio dépassée."})
                    continue
                try:
                    with st.spinner("Analyse et recherche documentaire…"):
                        response = requests.post(api_url + "/ask-photo", files={"photo": (
                            photo.name, photo.getvalue(), photo.type)}, data={"question": question, "role": role},
                            headers={"Authorization": "Bearer " + token}, timeout=600)
                    response.raise_for_status()
                    results.append({"file": photo.name, "result": response.json()})
                except (requests.RequestException, ValueError):
                    results.append({"file": photo.name, "error": "API indisponible ou photographie refusée."})
            st.session_state["l2_photo_results"] = results
        # Les résultats d'une identité précédente ne doivent pas rester visibles.
        import hashlib
        identity = hashlib.sha256((token + "|" + role).encode()).hexdigest()
        if st.session_state.get("l2_identity") != identity:
            st.session_state.pop("l2_photo_results", None)
            st.session_state["l2_identity"] = identity
        for item in st.session_state.get("l2_photo_results", []):
            st.markdown("**" + item["file"] + "**")
            if "error" in item:
                st.warning(item["error"])
            else:
                result = item["result"]
                st.write(result.get("answer", ""))
                st.write("Observations", result.get("visual_observations", []))
                st.write("Incertitude", result.get("uncertainty"))
                st.write("Sources", result.get("citations", []))
                if result.get("clarification_question"):
                    st.info(result["clarification_question"])
    with dataset:
        folder = ROOT / "dataset_grounded_01"
        summary = read_result(folder / "summary.json")
        if summary:
            st.metric("Exercices générés", summary["count"])
            st.write("Documents", summary["documents"])
            st.bar_chart(summary["splits"])
            st.warning("Exercices extractifs automatiques, sans validation métier.")
        if not operator:
            st.caption("Génération et évaluation réservées à une identité responsable authentifiée.")
        if st.button("Générer un nouveau lot en staging", disabled=not operator):
            out = ROOT / ("dataset_ui_" + uuid.uuid4().hex)
            try:
                with st.spinner("Génération locale…"):
                    proc = run_local("generate_grounded_l2.py", ["--out", out])
                if proc.returncode == 0:
                    st.success("Lot généré dans le staging.")
                    st.write(read_result(out / "summary.json"))
                    st.session_state["l2_dataset_path"] = str(out)
                else:
                    st.error("Génération échouée.")
            except (OSError, subprocess.TimeoutExpired):
                st.error("Génération interrompue.")
    with metrics:
        result = read_result(ROOT / "evaluation_grounded_01.json")
        if result:
            st.write("Questions évaluées", result["n"])
            st.table(result["summary"])
            st.caption(result["limit"])
        if st.button("Relancer la comparaison locale", disabled=not operator):
            out = ROOT / ("evaluation_ui_" + uuid.uuid4().hex + ".json")
            args = ["--out", out]
            if st.session_state.get("l2_dataset_path"):
                args += ["--dataset", st.session_state["l2_dataset_path"]]
            try:
                with st.spinner("Comparaison CPU, plusieurs minutes possibles…"):
                    proc = run_local("evaluate_grounded_l2.py", args)
                data = read_result(out) if proc.returncode == 0 else None
                if data:
                    st.success("Comparaison terminée.")
                    st.table(data["summary"])
                    st.caption(data["limit"])
                else:
                    st.error("Comparaison échouée. Vérifiez les modèles locaux.")
            except (OSError, subprocess.TimeoutExpired):
                st.error("Comparaison interrompue.")
