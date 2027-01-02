"""Test de bout en bout par MCP (stdio) : python test_mcp.py
Base et secret temporaires. Un processus serveur est lancé par appel (compte une à deux minutes)."""
import os
import sys
import tempfile
import json

_tmp = tempfile.mkdtemp()
os.environ["MAINT_DB_PATH"] = os.path.join(_tmp, "mcp.db")
os.environ["MAINT_SECRET_FILE"] = os.path.join(_tmp, "secret")
os.environ["MAINT_RATE_LIMIT"] = "1000"

from mcp_client import MaintenanceClient  # noqa: E402

results = []


def check(name, ok):
    results.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name)


alice, bob = MaintenanceClient("alice"), MaintenanceClient("bob")
visiteur, anonyme = MaintenanceClient("visiteur"), MaintenanceClient("")
T = "Contrôler le refroidisseur du C-310"
D = "Deux défauts F11 en 24 h le 18/12. Contrôler le refroidisseur."

tools = alice.list_tools()
print("Outils exposés :", tools)
check("les 3 outils MCP autorisés sont exposés",
      set(tools) == {"get_equipment_history", "get_open_tickets", "create_ticket"})
check("l'agent MCP ne peut pas demander un jeton d'approbation",
      "issue_approval_token" not in tools)
check("aucun outil n'accepte d'identité en argument",
      all(not any("user" in p.lower() for p in params) for params in tools.values()))
check("create_ticket(equipment_id, title, description, approval_token)",
      tools.get("create_ticket") == sorted(["equipment_id", "title", "description", "approval_token"]))

async def unavailable_session(_fn):
    raise OSError("service simulé indisponible")


unavailable = MaintenanceClient("alice")
unavailable._with_session = unavailable_session
check("serveur MCP indisponible retourné proprement",
      unavailable.get_equipment_history("P-200")["error"] == "mcp_unavailable")

r = alice.get_equipment_history("P-200")
check("historique P-200 par MCP", r["ok"] and len(r["interventions"]) == 3)
check("identifiant invalide rejeté par le schéma d'entrée MCP",
      alice.get_equipment_history("../P-200")["error"] == "invalid_input")
os.environ["MAINT_EQUIPMENT_ACCESS"] = json.dumps({"alice": ["P-200"], "bob": ["C-310"]})
check("équipement non autorisé refusé côté serveur",
      alice.get_equipment_history("C-310")["error"] == "equipment_forbidden")
os.environ.pop("MAINT_EQUIPMENT_ACCESS", None)
check("visiteur refusé par MCP", visiteur.get_equipment_history("P-200")["error"] == "forbidden")
check("appelant sans identité refusé", anonyme.get_equipment_history("P-200")["error"] == "unauthorized")
check("création sans jeton refusée", alice.create_ticket("C-310", T, D, "")["error"] == "invalid_token")

token = alice.issue_approval_token("C-310", T, D)["approval_token"]
check("jeton d'alice refusé pour bob", bob.create_ticket("C-310", T, D, token)["error"] == "token_user_mismatch")
check("contenu modifié refusé", alice.create_ticket("C-310", T + "!", D, token)["error"] == "token_content_mismatch")
r = alice.create_ticket("C-310", T, D, token)
check("création MCP avec jeton HMAC valide", r["ok"] and not r["duplicate"])
tid = r["ticket_id"]
r2 = alice.create_ticket("C-310", T, D, token)
check("jeton consommé : rejeu refusé", not r2["ok"] and r2["error"] == "token_reused")
token2 = alice.issue_approval_token("C-310", T, D)["approval_token"]
r3 = alice.create_ticket("C-310", T, D, token2)
check("nouvelle approbation du même contenu reste idempotente",
      r3["ok"] and r3["duplicate"] and r3["ticket_id"] == tid)
check("ticket visible parmi les tickets ouverts",
      any(t["id"] == tid for t in alice.get_open_tickets("C-310")["tickets"]))

os.environ["MAINT_TOKEN_TTL"] = "-1"
expired = alice.issue_approval_token("C-310", T + " expiré", D)["approval_token"]
os.environ.pop("MAINT_TOKEN_TTL", None)
check("jeton expiré refusé", alice.create_ticket("C-310", T + " expiré", D, expired)["error"] == "token_expired")

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)
