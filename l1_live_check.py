"""Vérification réelle en lecture seule, sans création de tables ni ticket."""
import argparse
import os
import time
from pathlib import Path
from unittest.mock import patch

from l2_stage_io import report


def diagnose(out):
    import traceback
    os.environ.update(PGOPTIONS="-c default_transaction_read_only=on", HF_HUB_OFFLINE="1",
                      TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")
    from llama_index.vector_stores.postgres import PGVectorStore
    original = PGVectorStore.from_params
    results = []
    with patch.object(PGVectorStore, "from_params", side_effect=lambda *a, **k:
                      original(*a, **dict(k, perform_setup=False))):
        import agent
        for name, fn in [
            ("embedding", lambda: agent._text_query_embedding("débit nominal pompe P-200")),
            ("search", lambda: agent._search_text_scored("débit nominal pompe P-200", "public", family="pompe")),
        ]:
            try:
                value = fn()
                results.append({"stage": name, "status": "ok", "length": len(value)})
            except Exception as exc:
                chain = []
                current = exc
                while current and len(chain) < 5:
                    chain.append({"type": type(current).__name__,
                                  "frames": [{"file": Path(f.filename).name, "line": f.lineno,
                                              "function": f.name} for f in traceback.extract_tb(current.__traceback__)[-6:]]})
                    current = current.__cause__ or current.__context__
                results.append({"stage": name, "status": "failed", "chain": chain})
    report(Path(out) / "diagnostic", "Diagnostic de recherche réelle", {"results": results})
    return results


def run(out, streamlit=False, quick=False, trace=False):
    os.environ.update(PGOPTIONS="-c default_transaction_read_only=on", HF_HUB_OFFLINE="1",
                      TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")
    from llama_index.vector_stores.postgres import PGVectorStore
    original = PGVectorStore.from_params

    def readonly(*args, **kwargs):
        kwargs["perform_setup"] = False
        return original(*args, **kwargs)

    results = []
    with patch.object(PGVectorStore, "from_params", side_effect=readonly):
        from fastapi.testclient import TestClient
        import api
        import agent
        diagnostics = []
        original_retrieve, original_llm = agent.retrieve, agent.llm
        def record_error(stage, exc):
            import re
            message = str(exc).lower()
            detail = str(getattr(exc, "message", "") or getattr(exc, "error", "") or "")
            detail = re.sub(r"(?i)(?:[a-z]:[\\\\/]|/)[^\s,;]+", "[chemin omis]", detail)[:240]
            diagnostics.append({"stage": stage, "type": type(exc).__name__,
                                "detail": detail,
                                "memory_error": any(x in message for x in ("bad_alloc", "out of memory",
                                                                           "insufficient memory")),
                                "http_500": "500" in message})
        def traced_retrieve(*args, **kwargs):
            try:
                return original_retrieve(*args, **kwargs)
            except Exception as exc:
                record_error("retrieve", exc)
                raise
        class TracedLLM:
            def invoke(self, *args, **kwargs):
                try:
                    return original_llm.invoke(*args, **kwargs)
                except Exception as exc:
                    record_error("llm", exc)
                    raise
        with patch.object(agent, "retrieve", traced_retrieve if trace else original_retrieve), \
             patch.object(agent, "llm", TracedLLM() if trace else original_llm), TestClient(api.app) as client:
            health = client.get("/health")
            results.append({"case": "health", "status": health.status_code})
            questions = ("Quel est le débit nominal de la pompe P-200 ?",
                             "Quelle est la pression de fonctionnement du compresseur C-310 ?",
                             "Quelle est la couleur du réservoir fictif ZYX-9999 ?")
            for question in questions[:1] if quick else questions:
                start = time.perf_counter()
                response = client.post("/ask", json={"question": question, "role": "public"})
                body = response.json() if response.status_code == 200 else {}
                results.append({"case": question, "status": response.status_code,
                                "seconds": round(time.perf_counter() - start, 3),
                                "answer": body.get("answer"), "citations": body.get("citations"),
                                "uncertainty": body.get("uncertainty")})
            if streamlit:
                from streamlit.testing.v1 import AppTest
                import requests

                def asgi_post(url, **kwargs):
                    if not url.endswith("/ask"):
                        raise requests.RequestException("Endpoint hors test.")
                    r = client.post("/ask", json=kwargs["json"], headers=kwargs.get("headers"))
                    response = requests.Response()
                    response.status_code, response._content = r.status_code, r.content
                    return response

                start = time.perf_counter()
                with patch("requests.post", side_effect=asgi_post):
                    app = AppTest.from_file("app.py", default_timeout=360).run()
                    if not app.exception:
                        app.chat_input[0].set_value("Quel est le débit nominal de la pompe P-200 ?").run()
                results.append({"case": "streamlit_apptest", "seconds": round(time.perf_counter() - start, 3),
                                "exceptions": [str(e.message) for e in app.exception],
                                "messages": [m.get("content") for m in app.session_state["hist"]],
                                "citations": [m.get("citations", []) for m in app.session_state["hist"]]})
    valid = all(r.get("status", 200) == 200 for r in results)
    for r in results:
        if r["case"].startswith("Quel est le débit"):
            valid &= bool(r.get("citations")) and "40" in (r.get("answer") or "")
        elif r["case"].startswith("Quelle est la pression"):
            valid &= bool(r.get("citations")) and "8" in (r.get("answer") or "")
        elif "ZYX-9999" in r["case"]:
            valid &= not bool(r.get("citations")) and r.get("uncertainty") == "elevee"
        elif r["case"] == "streamlit_apptest":
            valid &= not r["exceptions"] and any(r["citations"])
    result = {"status": "passed" if valid else "partial", "results": results,
              "diagnostics": diagnostics, "scope": "API ASGI et AppTest réels, PostgreSQL en lecture seule ; "
              "liaison HTTP Streamlit vers ASGI adaptée localement."}
    report(Path(out) / "live", "Vérifications applicatives réelles", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True)
    p.add_argument("--streamlit", action="store_true")
    p.add_argument("--diagnose", action="store_true")
    p.add_argument("--quick", action="store_true")
    p.add_argument("--trace", action="store_true")
    a = p.parse_args()
    if a.diagnose:
        diagnose(a.out)
    else:
        run(a.out, a.streamlit, a.quick, a.trace)
