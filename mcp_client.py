"""Client MCP du service de maintenance : lance le serveur (stdio) au nom d'un utilisateur donné.

Un processus serveur est lancé par appel ; l'état (base SQLite, secret) est partagé par fichiers.
asyncio.run() : à utiliser depuis du code synchrone sans boucle asyncio active
(Streamlit, nœuds LangGraph synchrones, endpoints FastAPI définis avec `def`).
Compatible mcp 2.x (snake_case : input_schema, is_error) et 1.x (camelCase : inputSchema, isError).
"""
import asyncio
import json
import logging
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel, ConfigDict, Field, ValidationError
import maintenance_core as core

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "mcp_server.py")
log = logging.getLogger("maintidoc.mcp_client")


class EquipmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    equipment_id: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


class TicketInput(EquipmentInput):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=2000)
    approval_token: str = Field(max_length=1000)


def _attr(obj, *names, default=None):
    """Premier attribut existant parmi les noms donnés (snake_case ou camelCase)."""
    for n in names:
        if hasattr(obj, n):
            return getattr(obj, n)
    return default


class MaintenanceClient:
    def __init__(self, user_id, timeout=None):
        self.user_id = user_id
        self.timeout = float(timeout or os.getenv("MAINT_MCP_TIMEOUT_SECONDS", "15"))

    def _params(self):
        env = {**os.environ, "MAINT_USER": str(self.user_id)}
        return StdioServerParameters(command=sys.executable, args=[SERVER], env=env, cwd=HERE)

    async def _with_session(self, fn):
        async with stdio_client(self._params()) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await fn(session)

    async def _run_with_timeout(self, fn):
        return await asyncio.wait_for(self._with_session(fn), timeout=self.timeout)

    def _call(self, tool, **arguments):
        async def run(session):
            return await session.call_tool(tool, arguments)
        try:
            res = asyncio.run(self._run_with_timeout(run))
        except asyncio.TimeoutError:
            log.warning("délai dépassé pour l'outil MCP %s", tool)
            return {"ok": False, "error": "mcp_timeout", "message": "Délai MCP dépassé."}
        except Exception as exc:
            log.warning("outil MCP %s indisponible (%s)", tool, type(exc).__name__)
            return {"ok": False, "error": "mcp_unavailable",
                    "message": f"Serveur MCP indisponible ({type(exc).__name__})."}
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
        try:
            res = asyncio.run(self._run_with_timeout(run))
        except asyncio.TimeoutError:
            log.warning("délai dépassé pendant la découverte des outils MCP")
            return {}
        except Exception as exc:
            log.warning("découverte MCP indisponible (%s)", type(exc).__name__)
            return {}
        out = {}
        for t in res.tools:
            schema = _attr(t, "input_schema", "inputSchema", default={}) or {}
            out[t.name] = sorted((schema.get("properties") or {}).keys())
        return out

    def get_equipment_history(self, equipment_id, limit=10):
        # Contrat MCP métier : equipment_id seulement. Le serveur borne lui-même l'historique.
        try:
            args = EquipmentInput(equipment_id=equipment_id)
        except ValidationError:
            return {"ok": False, "error": "invalid_input", "message": "Identifiant d'équipement invalide."}
        return self._call("get_equipment_history", **args.model_dump())

    def get_open_tickets(self, equipment_id):
        try:
            args = EquipmentInput(equipment_id=equipment_id)
        except ValidationError:
            return {"ok": False, "error": "invalid_input", "message": "Identifiant d'équipement invalide."}
        return self._call("get_open_tickets", **args.model_dump())

    def issue_approval_token(self, equipment_id, title, description):
        """Émission locale réservée au workflow après sa décision humaine explicite.

        Cette opération n'est pas exposée comme outil MCP à l'agent. La création reste
        effectuée par MCP et vérifie le jeton HMAC, son utilisateur et le contenu exact.
        """
        return core.issue_approval_token(self.user_id, equipment_id, title, description)

    def create_ticket(self, equipment_id, title, description, approval_token):
        try:
            args = TicketInput(equipment_id=equipment_id, title=title,
                               description=description, approval_token=approval_token)
        except ValidationError:
            return {"ok": False, "error": "invalid_input", "message": "Contenu du ticket invalide."}
        return self._call("create_ticket", **args.model_dump())
