"""Workflow LangGraph : question -> historique (MCP) -> brouillon de ticket -> PAUSE d'approbation humaine -> création.

Garanties (vérifiées par test_workflow.py) :
- Aucun jeton d'approbation n'est demandé et aucun ticket n'est créé avant la décision humaine.
- La décision doit être approved is True (booléen strict), venir de l'utilisateur à l'origine de la demande,
  et porter l'empreinte du contenu exact qui a été affiché.
- Le contenu des documents est une donnée : il est ajouté au dossier, jamais exécuté.
- Le serveur MCP refuse de toute façon un jeton qui ne correspond pas au contenu et à l'utilisateur.
Le workflow API utilise un checkpointer SQLite. Les tests peuvent utiliser la mémoire.
"""
import re
import uuid
import os
import logging
import threading
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

try:
    from langgraph.checkpoint.memory import InMemorySaver as _Saver
except ImportError:
    from langgraph.checkpoint.memory import MemorySaver as _Saver

import maintenance_core as core

EQUIPMENT = {"P-200": "pompe", "C-310": "compresseur"}
FAULT = re.compile(r"\b[EF]\d{2}\b")
log = logging.getLogger("maintidoc.workflow")


class State(TypedDict, total=False):
    question: str
    user_id: str
    equipment_id: str
    history: list
    open_tickets: list
    docs: list
    draft: dict
    content_hash: str
    decision: dict
    ticket: dict
    status: str      # running, clarification, error, duplicate_open, cancelled, refused, created
    message: str
    error: str


# ---------- Fonctions pures ----------
def detect_equipment(question):
    """Identifiant d'équipement nommé dans la question, None si aucun ou si les deux."""
    q = question.lower()
    found = []
    if re.search(r"\bp[- ]?200\b", q) or "pompe" in q:
        found.append("P-200")
    if re.search(r"\bc[- ]?310\b", q) or "compresseur" in q:
        found.append("C-310")
    return found[0] if len(found) == 1 else None


def template_drafter(state):
    """Brouillon déterministe à partir de l'historique, des tickets ouverts et des références documentaires."""
    eq = state["equipment_id"]
    hist = state.get("history") or []
    codes = [c for h in hist for c in FAULT.findall(h.get("summary", ""))]
    if codes:
        top = max(set(codes), key=codes.count)
        title = f"{eq} : contrôle suite au défaut {top} ({codes.count(top)} occurrences)"
    else:
        title = f"{eq} : contrôle de maintenance demandé"
    lines = [f"Demande : {state['question']}", "", "Dernières interventions :"]
    lines += [f"- {h['date']} ({h['type']}) : {h['summary']}" for h in hist[:3]] or ["- aucune"]
    tickets = state.get("open_tickets") or []
    if tickets:
        lines += ["", "Tickets ouverts :"] + [f"- n°{t['id']} : {t['title']}" for t in tickets[:3]]
    refs = [d["ref"] for d in (state.get("docs") or [])[:3]]
    if refs:
        lines += ["", "Références documentaires : " + " ; ".join(refs)]
    return {"title": title[:core.MAX_TITLE], "description": "\n".join(lines)[:core.MAX_DESC]}


def default_retriever(question, role, family):
    """Passages documentaires autorisés pour le rôle (charge BGE-M3 : utilisé hors tests)."""
    from agent import _search_text_scored
    pairs = _search_text_scored(question, role, k=3, family=family)
    return [{"ref": f"{n.metadata.get('source', '?')} v{n.metadata.get('version', '1.0')} p.{n.metadata['page']}",
             "text": n.get_content()[:300]} for n, _ in pairs]


# ---------- Graphe ----------
def _continue(next_node):
    def route(state):
        return next_node if state.get("status") == "running" else END
    return route


def build_graph(client_factory=None, retriever=None, drafter=None, checkpointer=None):
    if client_factory is None:
        from mcp_client import MaintenanceClient
        client_factory = MaintenanceClient
    drafter = drafter or template_drafter

    def n_identify(state):
        eq = detect_equipment(state["question"])
        if not eq:
            return {"status": "clarification",
                    "message": "Quel équipement est concerné : la pompe P-200 ou le compresseur C-310 ?"}
        return {"equipment_id": eq, "status": "running"}

    def n_history(state):
        try:
            client = client_factory(state["user_id"])
            h = client.get_equipment_history(state["equipment_id"])
            if not h["ok"]:
                return {"status": "error", "error": h["error"], "message": h["message"]}
            t = client.get_open_tickets(state["equipment_id"])
            if not t["ok"]:
                return {"status": "error", "error": t["error"], "message": t["message"]}
            return {"history": h["interventions"], "open_tickets": t["tickets"], "status": "running"}
        except Exception as exc:
            return {"status": "error", "error": "mcp_unavailable",
                    "message": f"Le service de maintenance est indisponible ({type(exc).__name__})."}

    def n_docs(state):
        docs = []
        if retriever is not None:
            try:
                from identity_provider import identity_provider
                principal = identity_provider().resolve(state["user_id"])
                role = principal.role if principal else "public"
                docs = retriever(state["question"], role, EQUIPMENT.get(state["equipment_id"])) or []
            except Exception as exc:
                log.warning("recherche documentaire du workflow indisponible (%s)", type(exc).__name__)
                docs = []          # la recherche documentaire est facultative pour le brouillon
        return {"docs": docs, "status": "running"}

    def n_draft(state):
        try:
            draft = drafter(state)
        except Exception as exc:
            log.warning("préparation de brouillon impossible (%s)", type(exc).__name__)
            return {"status": "error", "error": "draft_failed",
                    "message": f"Brouillon impossible ({type(exc).__name__})."}
        title, desc = draft.get("title"), draft.get("description")
        bad = core._validate(title, desc)
        if bad:
            return {"status": "error", "error": "draft_invalid", "message": bad["message"]}
        same = [t for t in (state.get("open_tickets") or []) if t["title"] == title]
        if same:
            return {"status": "duplicate_open",
                    "message": f"Un ticket ouvert identique existe déjà (n°{same[0]['id']})."}
        eq = state["equipment_id"]
        return {"draft": {"equipment_id": eq, "title": title, "description": desc},
                "content_hash": core.content_hash(eq, title, desc), "status": "running"}

    def n_approval(state):
        d = state["draft"]
        # PAUSE : le graphe s'arrête ici jusqu'à la décision humaine (Command(resume=...)).
        decision = interrupt({"equipment_id": d["equipment_id"], "title": d["title"],
                              "description": d["description"], "content_hash": state["content_hash"],
                              "requested_by": state["user_id"]})
        return {"decision": decision}

    def n_create(state):
        dec = state.get("decision") or {}
        if dec.get("approved") is not True:
            return {"status": "cancelled", "message": "Création annulée : aucun ticket créé."}
        if dec.get("approver") != state["user_id"]:
            return {"status": "refused", "error": "approver_mismatch",
                    "message": "L'approbation ne vient pas de l'utilisateur à l'origine de la demande."}
        d = state["draft"]
        current_hash = core.content_hash(d["equipment_id"], d["title"], d["description"])
        if dec.get("content_hash") != state.get("content_hash") or current_hash != state.get("content_hash"):
            return {"status": "refused", "error": "content_mismatch",
                    "message": "Le contenu approuvé ne correspond pas au brouillon."}
        client = client_factory(state["user_id"])
        tok = client.issue_approval_token(d["equipment_id"], d["title"], d["description"])
        if not tok["ok"]:
            return {"status": "error", "error": tok["error"], "message": tok["message"]}
        res = client.create_ticket(d["equipment_id"], d["title"], d["description"], tok["approval_token"])
        if not res["ok"]:
            return {"status": "error", "error": res["error"], "message": res["message"]}
        note = " (ticket déjà existant)" if res.get("duplicate") else ""
        return {"status": "created", "ticket": res, "message": f"Ticket n°{res['ticket_id']} créé{note}."}

    g = StateGraph(State)
    for name, fn in [("identify", n_identify), ("history", n_history), ("docs", n_docs),
                     ("draft", n_draft), ("approval", n_approval), ("create", n_create)]:
        g.add_node(name, fn)
    g.add_edge(START, "identify")
    g.add_conditional_edges("identify", _continue("history"))
    g.add_conditional_edges("history", _continue("docs"))
    g.add_conditional_edges("docs", _continue("draft"))
    g.add_conditional_edges("draft", _continue("approval"))
    g.add_edge("approval", "create")
    g.add_edge("create", END)
    return g.compile(checkpointer=checkpointer or _Saver())


# ---------- Interface simple ----------
class TicketWorkflow:
    """Une instance garde ses dossiers en attente : à conserver pendant toute la session (ex. st.cache_resource)."""

    def __init__(self, client_factory=None, retriever=None, drafter=None, checkpoint_path=None):
        self._checkpointer_context = None
        self._decision_lock = threading.RLock()
        self.persistent = False
        checkpointer = None
        if checkpoint_path:
            os.makedirs(os.path.dirname(os.path.abspath(checkpoint_path)), exist_ok=True)
            # LangGraph's SQLite serializer must reject unapproved custom Python types.
            os.environ["LANGGRAPH_STRICT_MSGPACK"] = "true"
            try:
                from langgraph.checkpoint.sqlite import SqliteSaver
            except ImportError as exc:
                raise RuntimeError("Le checkpointer SQLite requis est indisponible.") from exc
            else:
                self._checkpointer_context = SqliteSaver.from_conn_string(checkpoint_path)
                checkpointer = self._checkpointer_context.__enter__()
                checkpointer.setup()
                self.persistent = True
        self.graph = build_graph(client_factory, retriever, drafter, checkpointer)

    def close(self):
        if self._checkpointer_context is not None:
            self._checkpointer_context.__exit__(None, None, None)
            self._checkpointer_context = None

    @staticmethod
    def _cfg(thread_id):
        return {"configurable": {"thread_id": thread_id}}

    def start(self, user_id, question):
        thread_id = uuid.uuid4().hex
        self.graph.invoke({"question": question, "user_id": str(user_id), "status": "running"},
                          self._cfg(thread_id))
        return self._view(thread_id)

    def decide(self, thread_id, approved, approver, content_hash):
        # Sérialise les décisions concurrentes dans ce processus API.
        with self._decision_lock:
            return self._decide_locked(thread_id, approved, approver, content_hash)

    def _decide_locked(self, thread_id, approved, approver, content_hash):
        cfg = self._cfg(thread_id)
        snap = self.graph.get_state(cfg)
        values = dict(snap.values or {})
        if not values:
            return {"thread_id": thread_id, "paused": False, "status": "not_found",
                    "error": "request_not_found", "message": "Demande introuvable."}
        if values.get("user_id") != str(approver):
            return {"thread_id": thread_id, "paused": False, "status": "refused", "error": "approver_mismatch",
                    "message": "L'approbation ne vient pas de l'utilisateur à l'origine de la demande."}
        equipment_id = values.get("equipment_id")
        if equipment_id:
            access = core.authorize_equipment(approver, equipment_id)
            if not access["ok"]:
                return {"thread_id": thread_id, "paused": False, "status": "refused",
                        "error": access["error"], "message": access["message"]}
        if not snap.next:
            return {**self._view(thread_id), "status": "refused", "error": "not_awaiting_approval",
                    "message": "Aucune approbation en attente pour ce dossier."}
        self.graph.invoke(Command(resume={"approved": approved, "approver": approver,
                                          "content_hash": content_hash}), cfg)
        return self._view(thread_id)

    def view_for_user(self, thread_id, user_id):
        """Expose l'état uniquement à l'identité propriétaire du dossier."""
        snap = self.graph.get_state(self._cfg(thread_id))
        values = dict(snap.values or {})
        if not values or values.get("user_id") != str(user_id):
            return None
        if values.get("equipment_id") and not core.authorize_equipment(user_id, values["equipment_id"])["ok"]:
            return None
        return self._view(thread_id)

    def _view(self, thread_id):
        snap = self.graph.get_state(self._cfg(thread_id))
        v = dict(snap.values or {})
        paused = bool(snap.next)
        return {"thread_id": thread_id, "paused": paused,
                "status": "awaiting_approval" if paused else v.get("status", "unknown"),
                "message": "Brouillon prêt : approbation humaine requise." if paused else v.get("message", ""),
                "error": v.get("error"), "draft": v.get("draft"), "content_hash": v.get("content_hash"),
                "ticket": v.get("ticket"), "history": v.get("history", []),
                "open_tickets": v.get("open_tickets", []), "docs": v.get("docs", [])}
