"""Tests locaux fictifs des frontières d'identité et de maintenance."""
import json
import os
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import maintenance_core as core
from identity_provider import identity_provider
from maintenance_backend import IndustrialBackend


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.token = "a" * 40
        self.env = {
            "MAINT_DB_PATH": os.path.join(self.temp.name, "maintenance.sqlite"),
            "MAINTIDOC_SECRET": "test-only-signing-secret",
            "MAINT_IDENTITY_PROVIDER": "configured",
            "MAINT_BACKEND": "industrial-test",
            "MAINT_IDENTITIES_JSON": json.dumps({
                "alice": {"role": "technicien", "permissions": [
                    "maintenance:read", "maintenance:approve", "maintenance:create"],
                    "equipment_ids": ["P-200"]},
                "bob": {"role": "responsable", "permissions": [], "equipment_ids": ["P-200"]}}),
            "MAINT_API_TOKENS": json.dumps({self.token: {"user_id": "alice", "expires_at": time.time() + 60}}),
            "MAINT_RATE_LIMIT": "1000",
        }
        self.patch = patch.dict(os.environ, self.env)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.connector = Mock()
        self.backend = IndustrialBackend(self.connector)

    def test_identity_expiry_and_permissions(self):
        provider = identity_provider()
        self.assertEqual(provider.authenticate(self.token).user_id, "alice")
        with patch.dict(os.environ, {"MAINT_API_TOKENS": json.dumps({
            self.token: {"user_id": "alice", "expires_at": time.time() - 1}})}):
            self.assertIsNone(provider.authenticate(self.token))
        self.assertFalse(core.authorize_external_read("bob", "P-200", "get_open_tickets")["ok"])
        self.assertFalse(core.authorize_external_read("alice", "C-310", "get_open_tickets")["ok"])

    def test_remote_requires_exact_approval_and_rejects_replay(self):
        token = core.issue_approval_token("alice", "P-200", "Titre", "Description")["approval_token"]
        self.assertFalse(self.backend.create_ticket("alice", "P-200", "Autre", "Description", token)["ok"])
        self.assertFalse(self.backend.create_ticket("bob", "P-200", "Titre", "Description", token)["ok"])
        self.connector.create_ticket.assert_not_called()
        self.connector.create_ticket.return_value = dict(ok=True, ticket_id=42, equipment_id="P-200",
            title="Titre", status="open", created_by="alice", duplicate=False)
        self.assertTrue(self.backend.create_ticket("alice", "P-200", "Titre", "Description", token)["ok"])
        self.assertEqual(self.backend.create_ticket("alice", "P-200", "Titre", "Description", token)["error"],
                         "token_reused")
        second = core.issue_approval_token("alice", "P-200", "Titre", "Description")["approval_token"]
        self.assertTrue(self.backend.create_ticket("alice", "P-200", "Titre", "Description", second)["duplicate"])
        self.assertEqual(self.connector.create_ticket.call_count, 1)

    def test_timeout_retry_uses_same_key_and_new_approval(self):
        self.connector.create_ticket.side_effect = TimeoutError()
        token = core.issue_approval_token("alice", "P-200", "Titre", "Description")["approval_token"]
        self.assertEqual(self.backend.create_ticket("alice", "P-200", "Titre", "Description", token)["error"],
                         "backend_unavailable")
        key = self.connector.create_ticket.call_args.kwargs["idempotency_key"]
        token = core.issue_approval_token("alice", "P-200", "Titre", "Description")["approval_token"]
        self.connector.create_ticket.side_effect = None
        self.connector.create_ticket.return_value = dict(ok=True, ticket_id=42, equipment_id="P-200",
            title="Titre", status="open", created_by="alice", duplicate=False)
        self.assertTrue(self.backend.create_ticket("alice", "P-200", "Titre", "Description", token)["ok"])
        self.assertEqual(key, self.connector.create_ticket.call_args.kwargs["idempotency_key"])

    def test_read_rejects_mismatched_equipment_and_unavailable(self):
        self.connector.get_open_tickets.return_value = {"ok": True, "equipment_id": "C-310", "tickets": []}
        self.assertEqual(self.backend.get_open_tickets("alice", "P-200")["error"], "backend_unavailable")
        self.connector.get_open_tickets.side_effect = TimeoutError()
        self.assertFalse(self.backend.get_open_tickets("alice", "P-200")["ok"])
        self.connector.reset_mock()
        self.assertFalse(self.backend.get_open_tickets("alice", "C-310")["ok"])
        self.connector.get_open_tickets.assert_not_called()


if __name__ == "__main__":
    unittest.main()
