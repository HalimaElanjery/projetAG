"""Serveur MCP du service de maintenance simulé (transport stdio).

L'identité de l'appelant n'est PAS un argument des outils : l'application la fixe au lancement du
serveur (variable d'environnement MAINT_USER). Un modèle de langage ne peut donc pas choisir l'utilisateur.
Rien ne doit être écrit sur stdout (canal du protocole) : les journaux vont sur stderr.
Compatible mcp 2.x (MCPServer) et mcp 1.x (FastMCP).
"""
import json
import logging
import os
import sys

try:
    from mcp.server.mcpserver import MCPServer as _Server      # mcp 2.x
except ImportError:
    from mcp.server.fastmcp import FastMCP as _Server          # mcp 1.x

import maintenance_core as core

logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
mcp = _Server("maintenance")


def _user():
    return os.environ.get("MAINT_USER", "")


def _out(result):
    return json.dumps(result, ensure_ascii=False)


@mcp.tool()
def get_equipment_history(equipment_id: str, limit: int = 10) -> str:
    """Historique des interventions d'un équipement, les plus récentes d'abord. Rôle minimal : technicien."""
    return _out(core.get_equipment_history(_user(), equipment_id, limit))


@mcp.tool()
def get_open_tickets(equipment_id: str) -> str:
    """Tickets de maintenance ouverts pour un équipement. Rôle minimal : technicien."""
    return _out(core.get_open_tickets(_user(), equipment_id))


@mcp.tool()
def issue_approval_token(equipment_id: str, title: str, description: str) -> str:
    """Délivre un jeton d'approbation lié au contenu exact du ticket et à l'utilisateur.
    À appeler uniquement après une approbation humaine explicite de ce contenu."""
    return _out(core.issue_approval_token(_user(), equipment_id, title, description))


@mcp.tool()
def create_ticket(equipment_id: str, title: str, description: str, approval_token: str) -> str:
    """Crée un ticket. Refusé sans jeton valide pour ce contenu exact et cet utilisateur.
    Idempotent : le même contenu approuvé ne crée jamais deux tickets."""
    return _out(core.create_ticket(_user(), equipment_id, title, description, approval_token))


if __name__ == "__main__":
    mcp.run(transport="stdio")