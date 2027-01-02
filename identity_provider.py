"""Identité serveur. Le fournisseur configuré utilise des jetons opaques préprovisionnés.

Un fournisseur OIDC peut implémenter IdentityProvider après vérification des jetons
par le fournisseur d'identité. Les rôles transmis par le client ne font pas autorité.
"""
import json
import math
import os
import secrets
import time
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field
from roles import ROLES


class Principal(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    user_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.@-]{0,63}$")
    role: str
    permissions: frozenset[str] = frozenset()
    equipment_ids: frozenset[str] = frozenset()


class IdentityProvider(Protocol):
    def authenticate(self, bearer: str) -> Principal | None: ...
    def resolve(self, user_id: str) -> Principal | None: ...


PERMISSIONS = frozenset({"maintenance:read", "maintenance:approve", "maintenance:create"})


class DemoIdentityProvider:
    """Comptes fictifs. Les jetons sont fournis par l'environnement du serveur."""
    def resolve(self, user_id):
        roles = {"visiteur": "public", "alice": "technicien", "bob": "responsable"}
        role = roles.get(user_id)
        if role is None:
            return None
        raw = os.getenv("MAINT_EQUIPMENT_ACCESS")
        try:
            acl = json.loads(raw) if raw else {
                "alice": ["P-200", "C-310"], "bob": ["P-200", "C-310"]}
            equipment = acl.get(user_id, []) if isinstance(acl, dict) else []
            if not isinstance(equipment, list):
                equipment = []
            return Principal(user_id=user_id, role=role,
                             permissions=PERMISSIONS if role != "public" else frozenset(),
                             equipment_ids=frozenset(equipment))
        except (ValueError, TypeError):
            return None

    def authenticate(self, bearer):
        return _authenticate_tokens(bearer, self)


def _authenticate_tokens(bearer, provider):
    if not isinstance(bearer, str) or not bearer.isascii():
        return None
    try:
        tokens = json.loads(os.getenv("MAINT_API_TOKENS", "{}"))
        if not isinstance(tokens, dict) or any(
            not isinstance(k, str) or not k.isascii() or len(k) < 32 for k in tokens
        ):
            return None
        match = None
        for token, record in tokens.items():
            if secrets.compare_digest(token, bearer):
                match = record
        if isinstance(match, dict):
            expiry = match.get("expires_at")
            if not isinstance(expiry, (int, float)) or not math.isfinite(expiry) or expiry <= time.time():
                return None
            match = match.get("user_id")
        return provider.resolve(match) if isinstance(match, str) else None
    except (ValueError, TypeError):
        return None


class ConfiguredIdentityProvider:
    """Annuaire administré côté serveur. Les permissions et ACL sont explicites."""
    def resolve(self, user_id):
        try:
            records = json.loads(os.getenv("MAINT_IDENTITIES_JSON", "{}"))
            data = records.get(user_id) if isinstance(records, dict) else None
            if not isinstance(data, dict):
                return None
            principal = Principal.model_validate({**data, "user_id": user_id})
            if principal.role not in ROLES or not principal.permissions <= PERMISSIONS:
                return None
            return principal
        except (ValueError, TypeError):
            return None

    def authenticate(self, bearer):
        return _authenticate_tokens(bearer, self)


_providers = {"demo": DemoIdentityProvider, "configured": ConfiguredIdentityProvider}


def register_identity_provider(name, factory):
    """Enregistrement par le code serveur de confiance, jamais par une requête."""
    if name in _providers:
        raise ValueError("Fournisseur déjà enregistré.")
    _providers[name] = factory


def identity_provider():
    from adapter_bootstrap import load_adapters
    load_adapters()
    factory = _providers.get(os.getenv("MAINT_IDENTITY_PROVIDER", "demo"))
    if factory is None:
        raise RuntimeError("Fournisseur d'identité inconnu.")
    return factory()
