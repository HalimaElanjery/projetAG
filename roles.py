"""Rôles et niveaux d'accès : public < technicien < responsable."""
ROLES = {"public": 0, "technicien": 1, "responsable": 2}


def normalize_role(role):
    """Tout rôle inconnu est ramené au moins privilégié (refus par défaut)."""
    return role if role in ROLES else "public"