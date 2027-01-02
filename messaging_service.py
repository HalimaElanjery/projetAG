"""Passerelle Discord vers les contrats FastAPI existants."""
import json
import os
import re
from urllib.parse import urlparse

import httpx

MAX_PHOTO = 10 * 1024 * 1024


class MessagingError(Exception):
    pass


def account_token(discord_id, guild_id):
    """Association administrée côté bot, réservée au serveur Discord configuré."""
    allowed_guild = os.getenv("DISCORD_GUILD_ID", "")
    if not allowed_guild or str(guild_id) != allowed_guild or not str(discord_id).isdigit():
        raise MessagingError("Compte ou serveur non autorisé.")
    try:
        mapping = json.loads(os.getenv("DISCORD_ACCOUNT_MAP", "{}"))
        token = mapping.get(str(discord_id)) if isinstance(mapping, dict) else None
    except ValueError:
        token = None
    if not isinstance(token, str) or not token.isascii() or len(token) < 32:
        raise MessagingError("Compte ou serveur non autorisé.")
    return token


class MessagingService:
    def __init__(self, transport=None):
        self.transport = transport
        self.base = os.getenv("MAINTIDOC_API_URL", "http://127.0.0.1:8000").rstrip("/")
        parsed = urlparse(self.base)
        if (parsed.username or parsed.password or parsed.query or parsed.fragment or
                not (parsed.scheme == "https" and parsed.hostname or
                     parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1", "api"))):
            raise MessagingError("Adresse API non sécurisée ou invalide.")

    async def call(self, discord_id, guild_id, action, **data):
        token = account_token(discord_id, guild_id)
        headers = {"Authorization": "Bearer " + token}
        try:
            async with httpx.AsyncClient(base_url=self.base, headers=headers, transport=self.transport,
                                         timeout=600, follow_redirects=False, trust_env=False) as client:
                identity = await client.get("/identity")
                if identity.status_code != 200:
                    raise MessagingError("Identité refusée par MAINTiDOC.")
                role = identity.json()["role"]
                if role not in ("technicien", "responsable"):
                    raise MessagingError("Rôle de maintenance requis.")
                if action == "start":
                    return identity.json()
                if action == "ask":
                    response = await client.post("/ask", json={"question": data["question"], "role": role})
                elif action == "photo":
                    content, name, mime = data["content"], data["name"], data["mime"]
                    if not content or len(content) > MAX_PHOTO or mime not in (
                            "image/jpeg", "image/png", "image/webp"):
                        raise MessagingError("Photographie invalide ou trop volumineuse.")
                    response = await client.post("/ask-photo", data={"question": data.get("question", ""),
                        "role": role, "visual_description": data.get("description", "")},
                        files={"photo": (name, content, mime)})
                elif action in ("history", "tickets"):
                    equipment = data["equipment"]
                    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", equipment):
                        raise MessagingError("Équipement invalide.")
                    response = await client.get(f"/maintenance/equipment/{equipment}/{action}")
                elif action == "draft":
                    response = await client.post("/agent/requests", json={"question": data["question"]})
                elif action in ("view", "approve", "cancel"):
                    thread = data["thread"]
                    if not re.fullmatch(r"[0-9a-f]{32}", thread):
                        raise MessagingError("Dossier invalide.")
                    path = "/agent/requests/" + thread
                    if action == "view":
                        response = await client.get(path)
                    else:
                        digest = data["content_hash"]
                        if not re.fullmatch(r"[0-9a-f]{64}", digest):
                            raise MessagingError("Empreinte invalide.")
                        response = await client.post(path + "/decision", json={
                            "approved": action == "approve", "content_hash": digest})
                else:
                    raise MessagingError("Commande inconnue.")
                if response.status_code >= 400:
                    raise MessagingError(f"Demande refusée ou service indisponible (HTTP {response.status_code}).")
                return response.json()
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise MessagingError("Service MAINTiDOC indisponible ou réponse invalide.") from exc
