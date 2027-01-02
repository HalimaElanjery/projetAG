"""Parcours Streamlit de ticket avec API simulée et sans connexion documentaire."""
import sys
import types
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


class TicketUiTests(unittest.TestCase):
    def test_draft_approval_and_refusal_use_authenticated_api(self):
        common = types.ModuleType("common")
        common.DB = {}
        ingest = types.ModuleType("ingest")
        ingest.ingest = lambda *args: None
        calls = []
        draft = {"thread_id": "test-thread", "paused": True, "status": "awaiting_approval",
                 "draft": {"equipment_id": "C-310", "title": "Contrôle", "description": "Défaut F11"},
                 "content_hash": "a" * 64, "history": [], "open_tickets": [], "docs": []}

        class Response:
            def __init__(self, payload):
                self.payload = payload

            def raise_for_status(self):
                pass

            def json(self):
                return self.payload

        def post(url, **kwargs):
            calls.append((url, kwargs))
            if url.endswith("/decision"):
                approved = kwargs["json"]["approved"]
                return Response({"status": "created" if approved else "cancelled",
                                 "message": "Décision enregistrée."})
            return Response(draft)

        with patch.dict(sys.modules, {"common": common, "ingest": ingest}), \
             patch("psycopg2.connect", side_effect=OSError), \
             patch("requests.post", side_effect=post):
            app = AppTest.from_file("app.py").run(timeout=20)
            self.assertFalse(app.exception)
            app.text_input(key="ticket_api_token").set_value("test-token").run()
            app.text_area(key="ticket_request").set_value("Prépare un ticket C-310").run()
            next(b for b in app.button if b.label == "Préparer un brouillon de ticket").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state.ticket_view["draft"]["title"], "Contrôle")
            next(b for b in app.button if "Approuver et créer" in b.label).click().run()
            self.assertFalse(app.exception)
            self.assertEqual(calls[-1][1]["json"], {"approved": True, "content_hash": "a" * 64})
            self.assertEqual(calls[-1][1]["headers"]["Authorization"], "Bearer test-token")
            app.text_area(key="ticket_request").set_value("Prépare un autre ticket C-310").run()
            next(b for b in app.button if b.label == "Préparer un brouillon de ticket").click().run()
            self.assertTrue(app.session_state.ticket_view["paused"])
            next(b for b in app.button if "Annuler" in b.label).click().run()
            self.assertFalse(calls[-1][1]["json"]["approved"])
            self.assertFalse(app.exception)


if __name__ == "__main__":
    unittest.main()
