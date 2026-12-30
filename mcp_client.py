"""Client MCP du service de maintenance : lance le serveur (stdio) au nom d'un utilisateur donné.

Un processus serveur est lancé par appel ; l'état (base SQLite, secret) est partagé par fichiers.
asyncio.run() : à utiliser depuis du code synchrone sans boucle asyncio active
(Streamlit, nœuds LangGraph synchrones, endpoints FastAPI définis avec `def`).
Compatible mcp 2.x (snake_case : input_schema, is_error) et 1.x (camelCase : inputSchema, isError).
"""
import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "mcp_server.py")


def _attr(obj, *names, default=None):
    """Premier attribut existant parmi les noms donnés (snake_case ou camelCase)."""
    for n in names:
        if hasattr(obj, n):
            return getattr(obj, n)
    return default


class MaintenanceClient:
    def __init__(self, user_id):
        self.user_id = user_id

    def _params(self):
        env = {**os.environ, "MAINT_USER": str(self.user_id)}
        return StdioServerParameters(command=sys.executable, args=[SERVER], env=env, cwd=HERE)

    async def _with_session(self, fn):
        async with stdio_client(self._params()) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await fn(session)

    def _call(self, tool, **arguments):
        async def run(session):
            return await session.call_tool(tool, arguments)
        res = asyncio.run(self._with_session(run))
        text = "".join(getattr(c, "text", "") or "" for c in (_attr(res, "content", default=[]) or []))
        if _attr(res, "is_error", "isError", default=False):
            return {"ok": False, "error": "tool_error", "message": text[:300]}
        try:
            return json.loads(text)
        except ValueError:
            return {"ok": False, "error": "bad_response", "message": text[:300]}

    def list_tools(self):
        """{nom de l'outil: [noms des paramètres]}"""
        async def run(session):
            return await session.list_tools()
        res = asyncio.run(self._with_session(run))
        out = {}
        for t in res.tools:
            schema = _attr(t, "input_schema", "inputSchema", default={}) or {}
            out[t.name] = sorted((schema.get("properties") or {}).keys())
        return out

    def get_equipment_history(self, equipment_id, limit=10):
        return self._call("get_equipment_history", equipment_id=equipment_id, limit=limit)

    def get_open_tickets(self, equipment_id):
        return self._call("get_open_tickets", equipment_id=equipment_id)

    def issue_approval_token(self, equipment_id, title, description):
        return self._call("issue_approval_token", equipment_id=equipment_id, title=title, description=description)

    def create_ticket(self, equipment_id, title, description, approval_token):
        return self._call("create_ticket", equipment_id=equipment_id, title=title,
                          description=description, approval_token=approval_token)