"""Service de maintenance simulé (données fictives) : historique, tickets, approbation, idempotence.

Toute la sécurité est ici, côté serveur. mcp_server.py ne fait que l'exposer par MCP.
- Identité : l'utilisateur doit être connu du serveur (USERS) ; un inconnu est refusé.
- Autorisation : rôle minimal par action.
- Approbation : jeton signé (HMAC) lié à l'utilisateur, au titre et à la description EXACTS
  (l'équipement est inclus dans l'empreinte), avec expiration.
- Idempotence : un même contenu approuvé par le même utilisateur ne crée jamais deux tickets.
- Journal minimal : date, utilisateur, action, équipement, résultat. Jamais le contenu des tickets.
Variables d'environnement : MAINT_DB_PATH, MAINTIDOC_SECRET ou MAINT_SECRET_FILE,
MAINT_TOKEN_TTL (600 s), MAINT_RATE_LIMIT (30 appels par minute et par utilisateur).
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time

from roles import ROLES
from identity_provider import identity_provider

# Registre d'identités de démonstration. L'étape 4 associera les comptes Telegram/Discord à ces identités.
USERS = {"visiteur": "public", "alice": "technicien", "bob": "responsable"}
MAX_TITLE = 120
MAX_DESC = 2000
MAX_TOKEN = 1000

SEED_EQUIPMENT = [("P-200", "Pompe centrifuge P-200", "pompe"),
                  ("C-310", "Compresseur à vis C-310", "compresseur")]
SEED_INTERVENTIONS = [
    ("P-200", "2026-09-14", "préventive",
     "Graissage des paliers (500 h). Vibration relevée : 3,9 mm/s.", "alice"),
    ("P-200", "2026-11-02", "corrective",
     "Code E12 (surchauffe du palier côté moteur). Arrêt de 30 minutes, graissage vérifié.", "alice"),
    ("P-200", "2026-12-10", "corrective",
     "Code E12 de nouveau. Vibration relevée : 5,2 mm/s, au-dessus de la valeur normale de 4,5 mm/s.", "alice"),
    ("C-310", "2026-10-05", "préventive", "Remplacement du filtre à air (1000 h).", "alice"),
    ("C-310", "2026-12-01", "corrective",
     "Code F11 (température de refoulement supérieure à 105 °C). Refroidisseur nettoyé.", "alice"),
    ("C-310", "2026-12-18", "corrective", "Code F11 à deux reprises en 24 heures.", "alice"),
]
SEED_TICKETS = [
    ("P-200", "Surveiller la vibration du palier moteur",
     "Vibration à 5,2 mm/s le 10/12. Nouveau relevé à prévoir.", "alice", "2026-12-10 09:00:00", "seed-1"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS equipment (id TEXT PRIMARY KEY, name TEXT NOT NULL, family TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS interventions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, equipment_id TEXT NOT NULL, date TEXT NOT NULL,
    type TEXT NOT NULL, summary TEXT NOT NULL, technician TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT, equipment_id TEXT NOT NULL, title TEXT NOT NULL,
    description TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', created_by TEXT NOT NULL,
    created_at TEXT NOT NULL, idem_key TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS consumed_approval_tokens (
    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, content_hash TEXT NOT NULL,
    consumed_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, user_id TEXT NOT NULL,
    action TEXT NOT NULL, equipment_id TEXT, outcome TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS external_operations (
    idem_key TEXT PRIMARY KEY, result TEXT);
"""


# ---------- Base et secret ----------
def _connect():
    path = os.getenv("MAINT_DB_PATH", "data/maintenance.db")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    if conn.execute("SELECT count(*) FROM equipment").fetchone()[0] == 0:
        with conn:
            conn.executemany("INSERT INTO equipment VALUES (?,?,?)", SEED_EQUIPMENT)
            conn.executemany("INSERT INTO interventions (equipment_id,date,type,summary,technician) "
                             "VALUES (?,?,?,?,?)", SEED_INTERVENTIONS)
            conn.executemany("INSERT INTO tickets (equipment_id,title,description,created_by,created_at,idem_key) "
                             "VALUES (?,?,?,?,?,?)", SEED_TICKETS)
    return conn


def _secret():
    """Secret de signature : variable d'environnement, sinon fichier créé au premier usage (non versionné)."""
    s = os.getenv("MAINTIDOC_SECRET")
    if s:
        return s.encode()
    path = os.getenv("MAINT_SECRET_FILE", "data/.maint_secret")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip().encode()


# ---------- Utilitaires ----------
def _ok(**kw):
    return {"ok": True, **kw}


def _err(code, message):
    return {"ok": False, "error": code, "message": message}


def _uid(user_id):
    return user_id if isinstance(user_id, str) and len(user_id) <= 64 else ""


def _audit(conn, uid, action, equipment_id, outcome):
    with conn:
        conn.execute("INSERT INTO audit (ts,user_id,action,equipment_id,outcome) VALUES (?,?,?,?,?)",
                     (time.time(), uid, action, str(equipment_id or "")[:32], outcome))


def _guard(conn, uid, action, equipment_id=None, min_role="technicien"):
    """Retourne None si l'appel est autorisé, sinon une erreur. Chaque appel est journalisé."""
    limit = int(os.getenv("MAINT_RATE_LIMIT", "30"))
    recent = conn.execute("SELECT count(*) FROM audit WHERE user_id=? AND ts>?",
                          (uid, time.time() - 60)).fetchone()[0]
    if recent >= limit:
        _audit(conn, uid, action, equipment_id, "rate_limited")
        return _err("rate_limited", "Trop d'appels : réessayez dans une minute.")
    principal = identity_provider().resolve(uid)
    role = principal.role if principal else None
    if role is None or role not in ROLES:
        _audit(conn, uid, action, equipment_id, "unauthorized")
        return _err("unauthorized", "Utilisateur inconnu.")
    permission = ("maintenance:approve" if action == "issue_approval_token" else
                  "maintenance:create" if action == "create_ticket" else "maintenance:read")
    if ROLES[role] < ROLES[min_role] or permission not in principal.permissions:
        _audit(conn, uid, action, equipment_id, "forbidden")
        return _err("forbidden", f"Le rôle « {role} » n'a pas accès à cette action.")
    if equipment_id is not None:
        equipment_id = str(equipment_id)
        if (os.getenv("MAINT_BACKEND", "simulated") == "simulated" and
                conn.execute("SELECT 1 FROM equipment WHERE id=?", (equipment_id,)).fetchone() is None):
            _audit(conn, uid, action, equipment_id, "unknown_equipment")
            return _err("unknown_equipment", "Équipement inconnu.")
        if equipment_id not in principal.equipment_ids:
            _audit(conn, uid, action, equipment_id, "equipment_forbidden")
            return _err("equipment_forbidden", "Cet utilisateur n'est pas autorisé pour cet équipement.")
    return None


def _validate(title, description):
    if not isinstance(title, str) or not title.strip() or len(title) > MAX_TITLE:
        return _err("invalid_input", f"Titre obligatoire, {MAX_TITLE} caractères au plus.")
    if not isinstance(description, str) or not description.strip() or len(description) > MAX_DESC:
        return _err("invalid_input", f"Description obligatoire, {MAX_DESC} caractères au plus.")
    return None


def authorize_equipment(user_id, equipment_id):
    """Vérifie les droits courants avant de rendre un dossier de maintenance."""
    conn = _connect()
    try:
        error = _guard(conn, _uid(user_id), "view_request", equipment_id)
        return error or _ok()
    finally:
        conn.close()


def content_hash(equipment_id, title, description):
    """Empreinte du contenu EXACT (aucune normalisation : un espace de plus change l'empreinte)."""
    raw = json.dumps([equipment_id, title, description], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _sign(body):
    return hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()


def _verify_token(token, uid, equipment_id, title, description):
    """None si le jeton est valable pour CE contenu et CET utilisateur, sinon (code, message)."""
    invalid = ("invalid_token", "Jeton d'approbation absent ou invalide.")
    if not isinstance(token, str) or not token or len(token) > MAX_TOKEN or "." not in token:
        return invalid
    body, sig = token.rsplit(".", 1)
    if not hmac.compare_digest(sig.encode("utf-8", "ignore"), _sign(body).encode()):
        return invalid
    try:
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if not isinstance(payload, dict):
            return invalid
    except Exception:
        return invalid
    if payload.get("x", 0) < time.time():
        return ("token_expired", "Le jeton d'approbation a expiré.")
    if payload.get("u") != uid:
        return ("token_user_mismatch", "Ce jeton a été délivré à un autre utilisateur.")
    if payload.get("h") != content_hash(equipment_id, title, description):
        return ("token_content_mismatch", "Le contenu du ticket diffère de celui qui a été approuvé.")
    return None


# ---------- Actions exposées ----------
def get_equipment_history(user_id, equipment_id, limit=10):
    uid = _uid(user_id)
    conn = _connect()
    try:
        err = _guard(conn, uid, "get_equipment_history", equipment_id)
        if err:
            return err
        try:
            limit = max(1, min(int(limit), 50))
        except (TypeError, ValueError):
            limit = 10
        rows = conn.execute("SELECT date,type,summary,technician FROM interventions "
                            "WHERE equipment_id=? ORDER BY date DESC, id DESC LIMIT ?",
                            (equipment_id, limit)).fetchall()
        _audit(conn, uid, "get_equipment_history", equipment_id, "ok")
        return _ok(equipment_id=equipment_id, interventions=[dict(r) for r in rows])
    finally:
        conn.close()


def get_open_tickets(user_id, equipment_id):
    uid = _uid(user_id)
    conn = _connect()
    try:
        err = _guard(conn, uid, "get_open_tickets", equipment_id)
        if err:
            return err
        rows = conn.execute("SELECT id,title,description,created_by,created_at FROM tickets "
                            "WHERE equipment_id=? AND status='open' ORDER BY id", (equipment_id,)).fetchall()
        _audit(conn, uid, "get_open_tickets", equipment_id, "ok")
        return _ok(equipment_id=equipment_id, tickets=[dict(r) for r in rows])
    finally:
        conn.close()


def issue_approval_token(user_id, equipment_id, title, description):
    """À n'appeler qu'après une approbation humaine explicite du contenu exact."""
    uid = _uid(user_id)
    conn = _connect()
    try:
        err = _guard(conn, uid, "issue_approval_token", equipment_id)
        if err:
            return err
        bad = _validate(title, description)
        if bad:
            _audit(conn, uid, "issue_approval_token", equipment_id, "invalid_input")
            return bad
        h = content_hash(equipment_id, title, description)
        exp = int(time.time()) + int(os.getenv("MAINT_TOKEN_TTL", "600"))
        payload = {"u": uid, "h": h, "x": exp, "n": secrets.token_hex(8)}
        body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
        _audit(conn, uid, "issue_approval_token", equipment_id, "ok")
        return _ok(approval_token=f"{body}.{_sign(body)}", expires_at=exp, content_hash=h)
    finally:
        conn.close()


def create_ticket(user_id, equipment_id, title, description, approval_token):
    uid = _uid(user_id)
    conn = _connect()
    try:
        err = _guard(conn, uid, "create_ticket", equipment_id)
        if err:
            return err
        bad = _validate(title, description)
        if bad:
            _audit(conn, uid, "create_ticket", equipment_id, "invalid_input")
            return bad
        problem = _verify_token(approval_token, uid, equipment_id, title, description)
        if problem:
            _audit(conn, uid, "create_ticket", equipment_id, problem[0])
            return _err(*problem)

        draft_hash = content_hash(equipment_id, title, description)
        key = hashlib.sha256(f"{uid}|{draft_hash}".encode()).hexdigest()
        token_hash = hashlib.sha256(approval_token.encode("utf-8")).hexdigest()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    "INSERT INTO consumed_approval_tokens (token_hash,user_id,content_hash,consumed_at) "
                    "VALUES (?,?,?,?)", (token_hash, uid, draft_hash, time.time()))
            except sqlite3.IntegrityError:
                conn.rollback()
                _audit(conn, uid, "create_ticket", equipment_id, "token_reused")
                return _err("token_reused", "Ce jeton d'approbation a déjà été utilisé.")

            row = conn.execute("SELECT id FROM tickets WHERE idem_key=?", (key,)).fetchone()
            duplicate = row is not None
            if duplicate:
                ticket_id = row["id"]
            else:
                cur = conn.execute(
                    "INSERT INTO tickets (equipment_id,title,description,created_by,created_at,idem_key) "
                    "VALUES (?,?,?,?,?,?)",
                    (equipment_id, title, description, uid, time.strftime("%Y-%m-%d %H:%M:%S"), key))
                ticket_id = cur.lastrowid
            conn.execute("INSERT INTO audit (ts,user_id,action,equipment_id,outcome) VALUES (?,?,?,?,?)",
                         (time.time(), uid, "create_ticket", equipment_id,
                          "duplicate" if duplicate else "ok"))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return _ok(ticket_id=ticket_id, equipment_id=equipment_id, title=title, status="open",
                   created_by=uid, duplicate=duplicate)
    finally:
        conn.close()


def authorize_external_read(user_id, equipment_id, action):
    """Contrôle commun avant un appel à un connecteur industriel."""
    if action not in ("get_equipment_history", "get_open_tickets"):
        return _err("invalid_input", "Action invalide.")
    conn = _connect()
    try:
        err = _guard(conn, _uid(user_id), action, equipment_id)
        return err or _ok()
    finally:
        conn.close()


def reserve_external_ticket(user_id, equipment_id, title, description, token):
    """Consomme l'approbation avant l'appel externe et réserve une clé stable."""
    uid = _uid(user_id)
    conn = _connect()
    try:
        err = _guard(conn, uid, "create_ticket", equipment_id) or _validate(title, description)
        if err:
            return err
        problem = _verify_token(token, uid, equipment_id, title, description)
        if problem:
            _audit(conn, uid, "create_ticket", equipment_id, problem[0])
            return _err(*problem)
        digest = content_hash(equipment_id, title, description)
        key = hashlib.sha256(f"{uid}|{digest}".encode()).hexdigest()
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT INTO consumed_approval_tokens VALUES (?,?,?,?)",
                         (token_hash, uid, digest, time.time()))
            conn.execute("INSERT OR IGNORE INTO external_operations (idem_key) VALUES (?)", (key,))
            row = conn.execute("SELECT result FROM external_operations WHERE idem_key=?", (key,)).fetchone()
            conn.commit()
        except sqlite3.IntegrityError:
            conn.rollback()
            _audit(conn, uid, "create_ticket", equipment_id, "token_reused")
            return _err("token_reused", "Ce jeton d'approbation a déjà été utilisé.")
        except Exception:
            conn.rollback()
            raise
        return _ok(idempotency_key=key, result=json.loads(row["result"]) if row["result"] else None)
    finally:
        conn.close()


def record_external_ticket(user_id, equipment_id, key, result=None):
    conn = _connect()
    try:
        with conn:
            if result is not None:
                conn.execute("UPDATE external_operations SET result=? WHERE idem_key=? AND result IS NULL",
                             (json.dumps(result), key))
            conn.execute("INSERT INTO audit (ts,user_id,action,equipment_id,outcome) VALUES (?,?,?,?,?)",
                         (time.time(), _uid(user_id), "external_create_ticket", equipment_id,
                          "ok" if result is not None else "unavailable"))
    finally:
        conn.close()
