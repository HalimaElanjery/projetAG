"""Serveur MCP du service de maintenance simulé (transport stdio).

L'identité de l'appelant n'est PAS un argument des outils : l'application la fixe au lancement du
serveur (variable d'environnement MAINT_USER). Un modèle de langage ne peut donc pas choisir l'utilisateur.
Rien ne doit être écrit sur stdout (canal du protocole) : les journaux vont sur stderr.
Compatible mcp 2.x (MCPServer) et mcp 1.x (FastMCP).
"""
import logging
import os
import sys
from pydantic import BaseModel, ConfigDict, Field, ValidationError

try:
    from mcp.server.mcpserver import MCPServer as _Server      # mcp 2.x
except ImportError:
    from mcp.server.fastmcp import FastMCP as _Server          # mcp 1.x

import maintenance_core as core
from maintenance_backend import maintenance_backend

logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
mcp = _Server("maintenance")


class EquipmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    equipment_id: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


class TicketInput(EquipmentInput):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=2000)
    approval_token: str = Field(max_length=1000)


class ToolError(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    error: str
    message: str


class Intervention(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: str
    type: str
    summary: str
    technician: str


class HistoryResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    equipment_id: str
    interventions: list[Intervention]


class OpenTicketsResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    equipment_id: str
    tickets: list[dict]


class CreatedTicketResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    ticket_id: int
    equipment_id: str
    title: str
    status: str
    created_by: str
    duplicate: bool


def _user():
    return os.environ.get("MAINT_USER", "")


def _call(action, schema, *args):
    try:
        result = getattr(maintenance_backend(), action)(_user(), *args)
    except Exception as exc:
        logging.getLogger(__name__).warning("Service maintenance indisponible (%s)", type(exc).__name__)
        result = core._err("backend_unavailable", "Le service de maintenance est indisponible.")
    return _out(result, schema)


def _out(result, success_schema):
    try:
        validated = (success_schema.model_validate(result) if result.get("ok")
                     else ToolError.model_validate(result))
        return validated.model_dump_json()
    except (AttributeError, ValidationError):
        logging.getLogger(__name__).error("Réponse interne MCP non conforme au schéma.")
        return ToolError(ok=False, error="invalid_response",
                         message="Réponse structurée invalide.").model_dump_json()


@mcp.tool()
def get_equipment_history(equipment_id: str) -> str:
    """Historique des interventions d'un équipement, les plus récentes d'abord. Rôle minimal : technicien."""
    try:
        args = EquipmentInput(equipment_id=equipment_id)
    except ValidationError:
        return _out({"ok": False, "error": "invalid_input", "message": "Identifiant d'équipement invalide."}, HistoryResult)
    return _call("get_equipment_history", HistoryResult, args.equipment_id)


@mcp.tool()
def get_open_tickets(equipment_id: str) -> str:
    """Tickets de maintenance ouverts pour un équipement. Rôle minimal : technicien."""
    try:
        args = EquipmentInput(equipment_id=equipment_id)
    except ValidationError:
        return _out({"ok": False, "error": "invalid_input", "message": "Identifiant d'équipement invalide."}, OpenTicketsResult)
    return _call("get_open_tickets", OpenTicketsResult, args.equipment_id)


@mcp.tool()
def create_ticket(equipment_id: str, title: str, description: str, approval_token: str) -> str:
    """Crée un ticket. Refusé sans jeton valide pour ce contenu exact et cet utilisateur.
    Idempotent : le même contenu approuvé ne crée jamais deux tickets."""
    try:
        args = TicketInput(equipment_id=equipment_id, title=title,
                           description=description, approval_token=approval_token)
    except ValidationError:
        return _out({"ok": False, "error": "invalid_input", "message": "Contenu du ticket invalide."}, CreatedTicketResult)
    return _call("create_ticket", CreatedTicketResult, args.equipment_id, args.title,
                 args.description, args.approval_token)


if __name__ == "__main__":
    mcp.run(transport="stdio")
