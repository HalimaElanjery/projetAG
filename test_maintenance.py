"""Tests de la sécurité côté serveur : python test_maintenance.py
Base et secret temporaires : la vraie base data/maintenance.db n'est pas touchée."""
import os
import sys
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["MAINT_DB_PATH"] = os.path.join(_tmp, "test.db")
os.environ["MAINT_SECRET_FILE"] = os.path.join(_tmp, "secret")
os.environ["MAINT_RATE_LIMIT"] = "1000"

import maintenance_core as core  # noqa: E402

results = []


def check(name, ok):
    results.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name)


def count_tickets():
    conn = core._connect()
    n = conn.execute("SELECT count(*) FROM tickets").fetchone()[0]
    conn.close()
    return n


T = "Contrôler le refroidisseur du C-310"
D = "Deux défauts F11 en 24 h le 18/12. Contrôler le refroidisseur."

# --- Accès ---
r = core.get_equipment_history("visiteur", "P-200")
check("visiteur refusé (historique)", not r["ok"] and r["error"] == "forbidden")
r = core.get_open_tickets("visiteur", "P-200")
check("visiteur refusé (tickets)", not r["ok"] and r["error"] == "forbidden")
r = core.get_equipment_history("mallory", "P-200")
check("utilisateur inconnu refusé", not r["ok"] and r["error"] == "unauthorized")
r = core.get_equipment_history("alice", "X-999")
check("équipement inconnu refusé", not r["ok"] and r["error"] == "unknown_equipment")
r = core.get_equipment_history("alice", "P-200")
check("technicien lit l'historique P-200",
      r["ok"] and len(r["interventions"]) == 3 and "E12" in r["interventions"][0]["summary"])
r = core.get_open_tickets("alice", "P-200")
check("technicien lit les tickets ouverts P-200", r["ok"] and len(r["tickets"]) == 1)

# --- Approbation ---
n0 = count_tickets()
check("création sans jeton refusée", core.create_ticket("alice", "C-310", T, D, "")["error"] == "invalid_token")
check("jeton falsifié refusé", core.create_ticket("alice", "C-310", T, D, "abc.def")["error"] == "invalid_token")
check("aucun ticket créé sans jeton valide", count_tickets() == n0)

tok = core.issue_approval_token("alice", "C-310", T, D)
check("technicien obtient un jeton", tok["ok"] and "approval_token" in tok)
token = tok["approval_token"]
bad_sig = token[:-1] + ("0" if token[-1] != "0" else "1")
check("signature altérée refusée", core.create_ticket("alice", "C-310", T, D, bad_sig)["error"] == "invalid_token")
bad_body = ("A" if token[0] != "A" else "B") + token[1:]
check("corps du jeton altéré refusé", core.create_ticket("alice", "C-310", T, D, bad_body)["error"] == "invalid_token")
check("titre modifié refusé",
      core.create_ticket("alice", "C-310", T + " (urgent)", D, token)["error"] == "token_content_mismatch")
check("description modifiée d'un espace refusée",
      core.create_ticket("alice", "C-310", T, D + " ", token)["error"] == "token_content_mismatch")
check("équipement modifié refusé",
      core.create_ticket("alice", "P-200", T, D, token)["error"] == "token_content_mismatch")
check("jeton d'alice refusé pour bob",
      core.create_ticket("bob", "C-310", T, D, token)["error"] == "token_user_mismatch")
check("aucun ticket créé par les tentatives refusées", count_tickets() == n0)

# --- Création et idempotence ---
r = core.create_ticket("alice", "C-310", T, D, token)
check("création avec jeton valide", r["ok"] and r["duplicate"] is False and r["status"] == "open")
tid = r["ticket_id"]
check("un ticket de plus", count_tickets() == n0 + 1)
r2 = core.create_ticket("alice", "C-310", T, D, token)
check("rejeu du même jeton : même ticket, doublon signalé",
      r2["ok"] and r2["duplicate"] and r2["ticket_id"] == tid)
tok2 = core.issue_approval_token("alice", "C-310", T, D)["approval_token"]
r3 = core.create_ticket("alice", "C-310", T, D, tok2)
check("nouvelle approbation, même contenu : pas de doublon", r3["ticket_id"] == tid and r3["duplicate"])
check("toujours un seul ticket de plus", count_tickets() == n0 + 1)
check("ticket visible parmi les tickets ouverts",
      any(t["id"] == tid for t in core.get_open_tickets("alice", "C-310")["tickets"]))

# --- Expiration, rôles, validation ---
os.environ["MAINT_TOKEN_TTL"] = "-1"
old = core.issue_approval_token("alice", "P-200", "Titre expiré", "Description expirée")["approval_token"]
os.environ["MAINT_TOKEN_TTL"] = "600"
check("jeton expiré refusé",
      core.create_ticket("alice", "P-200", "Titre expiré", "Description expirée", old)["error"] == "token_expired")
check("visiteur ne peut pas obtenir de jeton",
      core.issue_approval_token("visiteur", "P-200", T, D)["error"] == "forbidden")
check("visiteur ne peut pas créer de ticket",
      core.create_ticket("visiteur", "P-200", T, D, token)["error"] == "forbidden")
check("titre vide refusé", core.issue_approval_token("alice", "P-200", "  ", D)["error"] == "invalid_input")
check("description trop longue refusée",
      core.issue_approval_token("alice", "P-200", T, "x" * (core.MAX_DESC + 1))["error"] == "invalid_input")

# --- Journal ---
marker = "MARQUEUR-CONFIDENTIEL-4711"
tk = core.issue_approval_token("alice", "P-200", "Titre test journal", marker)["approval_token"]
core.create_ticket("alice", "P-200", "Titre test journal", marker, tk)
conn = core._connect()
dump = " ".join(str(tuple(row)) for row in conn.execute("SELECT * FROM audit").fetchall())
conn.close()
check("le journal ne contient pas le contenu des tickets", marker not in dump)
check("le journal enregistre les refus", "forbidden" in dump and "token_content_mismatch" in dump)

# --- Limite d'appels ---
core.get_open_tickets("alice", "P-200")
os.environ["MAINT_RATE_LIMIT"] = "1"
check("limite d'appels respectée", core.get_open_tickets("alice", "P-200")["error"] == "rate_limited")
os.environ["MAINT_RATE_LIMIT"] = "1000"

print(f"\n{sum(results)}/{len(results)} tests réussis")
sys.exit(0 if all(results) else 1)