"""Frontière de maintenance. Aucun connecteur industriel n'est installé par défaut."""
import logging
import os
from typing import Protocol

from pydantic import BaseModel, ConfigDict

import maintenance_core as core

log = logging.getLogger(__name__)


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Intervention(Contract):
    date: str
    type: str
    summary: str
    technician: str


class History(Contract):
    ok: bool
    equipment_id: str
    interventions: list[Intervention]


class OpenTickets(Contract):
    ok: bool
    equipment_id: str
    tickets: list[dict]


class CreatedTicket(Contract):
    ok: bool
    ticket_id: int
    equipment_id: str
    title: str
    status: str
    created_by: str
    duplicate: bool


class IndustrialConnector(Protocol):
    """Implémentation de confiance avec délais bornés et idempotence côté distant.

    create_ticket doit retourner le même ticket pour une même clé, y compris
    après une réponse perdue. Le connecteur ne reçoit aucun jeton d'approbation.
    """
    def get_equipment_history(self, equipment_id: str, *, timeout: float) -> dict: ...
    def get_open_tickets(self, equipment_id: str, *, timeout: float) -> dict: ...
    def create_ticket(self, equipment_id: str, title: str, description: str, *,
                      user_id: str, idempotency_key: str, timeout: float) -> dict: ...


class SimulatedBackend:
    def get_equipment_history(self, user, equipment):
        return core.get_equipment_history(user, equipment)

    def get_open_tickets(self, user, equipment):
        return core.get_open_tickets(user, equipment)

    def create_ticket(self, user, equipment, title, description, token):
        return core.create_ticket(user, equipment, title, description, token)


class IndustrialBackend:
    def __init__(self, connector: IndustrialConnector, timeout=10.0):
        if timeout <= 0 or timeout > 60:
            raise ValueError("Délai du connecteur invalide.")
        self.connector, self.timeout = connector, timeout

    @staticmethod
    def unavailable(exc):
        log.warning("Connecteur maintenance indisponible (%s)", type(exc).__name__)
        return core._err("backend_unavailable", "Le service de maintenance est indisponible.")

    def _read(self, user, equipment, action, schema):
        allowed = core.authorize_external_read(user, equipment, action)
        if not allowed["ok"]:
            return allowed
        try:
            result = schema.model_validate(getattr(self.connector, action)(equipment, timeout=self.timeout))
            if not result.ok or result.equipment_id != equipment:
                raise ValueError("Réponse incohérente.")
            return result.model_dump()
        except Exception as exc:
            return self.unavailable(exc)

    def get_equipment_history(self, user, equipment):
        return self._read(user, equipment, "get_equipment_history", History)

    def get_open_tickets(self, user, equipment):
        return self._read(user, equipment, "get_open_tickets", OpenTickets)

    def create_ticket(self, user, equipment, title, description, token):
        reservation = core.reserve_external_ticket(user, equipment, title, description, token)
        if not reservation["ok"]:
            return reservation
        if reservation["result"] is not None:
            return {**reservation["result"], "duplicate": True}
        key = reservation["idempotency_key"]
        try:
            raw = self.connector.create_ticket(equipment, title, description, user_id=user,
                                               idempotency_key=key, timeout=self.timeout)
            result = CreatedTicket.model_validate(raw)
            if (not result.ok or result.equipment_id != equipment or result.title != title
                    or result.created_by != user):
                raise ValueError("Réponse incohérente.")
        except Exception as exc:
            core.record_external_ticket(user, equipment, key)
            # Une réponse perdue peut masquer une création distante. Réutiliser la
            # même clé avec une nouvelle approbation, sans nouvelle création distante.
            return self.unavailable(exc)
        core.record_external_ticket(user, equipment, key, result.model_dump())
        return result.model_dump()


_backends = {"simulated": SimulatedBackend}


def register_industrial_backend(name, connector_factory, timeout=10.0):
    """À appeler au démarrage par une intégration serveur explicitement installée."""
    if name in _backends:
        raise ValueError("Adaptateur déjà enregistré.")
    _backends[name] = lambda: IndustrialBackend(connector_factory(), timeout)


def maintenance_backend():
    from adapter_bootstrap import load_adapters
    load_adapters()
    factory = _backends.get(os.getenv("MAINT_BACKEND", "simulated"))
    if factory is None:
        raise RuntimeError("Adaptateur de maintenance inconnu.")
    return factory()
