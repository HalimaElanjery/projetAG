"""Erreurs de transport MCP simulées, sans serveur ni base."""
import asyncio
import types
import unittest

from mcp_client import MaintenanceClient


class McpClientTests(unittest.TestCase):
    def test_timeout(self):
        client = MaintenanceClient("alice", timeout=0.01)

        async def slow(_fn):
            await asyncio.sleep(1)

        client._with_session = slow
        self.assertEqual(client.get_open_tickets("P-200")["error"], "mcp_timeout")

    def test_invalid_json(self):
        client = MaintenanceClient("alice")

        async def bad(_fn):
            return types.SimpleNamespace(content=[types.SimpleNamespace(text="{invalid")])

        client._with_session = bad
        self.assertEqual(client.get_equipment_history("P-200")["error"], "bad_response")

    def test_tool_error(self):
        client = MaintenanceClient("alice")

        async def failed(_fn):
            return types.SimpleNamespace(is_error=True,
                                         content=[types.SimpleNamespace(text="Erreur outil")])

        client._with_session = failed
        self.assertEqual(client.get_open_tickets("P-200")["error"], "tool_error")


if __name__ == "__main__":
    unittest.main()
