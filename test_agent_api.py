"""Tests API du workflow agentique avec identités factices et sans création de ticket."""
import importlib.util
import json
import types
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from test_multimodal_integration import module_overrides


class TicketApiTests(unittest.TestCase):
    def setUp(self):
        agent = types.ModuleType("agent")
        agent.ask_structured = Mock()
        agent.ask_photo = Mock()
        with module_overrides({"agent": agent}):
            spec = importlib.util.spec_from_file_location("ticket_api_under_test", "api.py")
            self.api = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.api)

        self.workflow = Mock()
        self.workflow.start.return_value = {
            "thread_id": "thread-1", "paused": True, "status": "awaiting_approval",
            "draft": {"equipment_id": "C-310", "title": "Titre", "description": "Description"},
            "content_hash": "a" * 64,
        }
        self.workflow.view_for_user.side_effect = lambda thread_id, user: (
            self.workflow.start.return_value if thread_id == "thread-1" and user == "alice" else None)
        self.workflow.decide.return_value = {"thread_id": "thread-1", "paused": False,
                                             "status": "cancelled", "message": "Annulé."}
        self.api._ticket_workflow = lambda: self.workflow
        self.client = TestClient(self.api.app)
        self.alice_token = "alice-demo-token-" + "a" * 40
        self.bob_token = "bob-demo-token-" + "b" * 40

    def tearDown(self):
        self.client.close()

    def _auth(self, token):
        return {"Authorization": f"Bearer {token}"}

    def test_agent_api_requires_authentication(self):
        response = self.client.post("/agent/requests", json={"question": "C-310 défaut F11"})
        self.assertEqual(response.status_code, 401)
        self.workflow.start.assert_not_called()

    def test_authenticated_identity_cannot_request_another_rag_role(self):
        with patch.dict("os.environ", {"MAINT_API_TOKENS": json.dumps({self.alice_token: "alice"})}):
            response = self.client.post(
                "/ask", json={"question": "Question documentaire", "role": "responsable"},
                headers=self._auth(self.alice_token),
            )
        self.assertEqual(response.status_code, 403)

    def test_agent_api_uses_server_mapped_identity(self):
        mapping = {self.alice_token: "alice", self.bob_token: "bob"}
        with patch.dict("os.environ", {"MAINT_API_TOKENS": json.dumps(mapping)}):
            response = self.client.post("/agent/requests", json={"question": "C-310 défaut F11"},
                                        headers=self._auth(self.alice_token))
            self.assertEqual(response.status_code, 200)
            self.workflow.start.assert_called_once_with("alice", "C-310 défaut F11")

            denied = self.client.get("/agent/requests/thread-1", headers=self._auth(self.bob_token))
            self.assertEqual(denied.status_code, 404)

            decision = self.client.post(
                "/agent/requests/thread-1/decision",
                json={"approved": False, "content_hash": "a" * 64},
                headers=self._auth(self.alice_token),
            )
            self.assertEqual(decision.status_code, 200)
            self.workflow.decide.assert_called_once_with("thread-1", False, "alice", "a" * 64)

    def test_invalid_or_unconfigured_api_tokens_are_rejected(self):
        with patch.dict("os.environ", {"MAINT_API_TOKENS": "{}"}):
            response = self.client.post("/agent/requests", json={"question": "C-310 défaut F11"},
                                        headers=self._auth(self.alice_token))
        self.assertEqual(response.status_code, 503)
        self.workflow.start.assert_not_called()

    def test_decision_requires_strict_boolean_and_sha256_hash(self):
        mapping = {self.alice_token: "alice"}
        with patch.dict("os.environ", {"MAINT_API_TOKENS": json.dumps(mapping)}):
            response = self.client.post(
                "/agent/requests/thread-1/decision",
                json={"approved": "true", "content_hash": "not-a-hash"},
                headers=self._auth(self.alice_token),
            )
        self.assertEqual(response.status_code, 422)
        self.workflow.decide.assert_not_called()


if __name__ == "__main__":
    unittest.main()
