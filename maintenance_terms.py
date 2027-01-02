"""Expansion facultative de termes de maintenance français vers l’anglais."""
import re
import unicodedata

# Vocabulaire générique, sans valeur technique ni référence d’équipement.
VISUAL_TERMS = {
    "schéma": "diagram", "schémas": "diagrams", "profil": "side view",
    "composant": "component", "composants": "components", "emplacement": "location",
    "plaques signalétiques": "nameplates data plates", "plaque signalétique": "nameplate data plate",
    "numéros": "numbers", "repérés": "labelled", "locomotive": "locomotive",
    "connexion": "connection", "tuyauterie": "piping", "câble": "cable",
}

TERMS = {
    "air comprimé": "compressed air", "alimentation électrique": "power supply",
    "moteur": "engine motor", "moteurs": "engines motors",
    "générateur": "generator", "générateurs": "generators",
    "batterie": "battery", "batteries": "batteries",
    "pression": "pressure", "température": "temperature",
    "huile": "oil lube", "traction": "traction", "essieu": "axle",
    "essieux": "axles", "commutateur": "switch", "arrêt": "shutdown stop",
    "sécurité": "safety", "ventilation": "ventilation",
    "générateur principal": "main generator", "générateurs principaux": "main generators",
    "circuit": "circuit", "circuits": "circuits", "relais": "relay",
    "pompe": "pump", "pompes": "pumps", "compresseur": "compressor",
    "roulement": "bearing", "roulements": "bearings", "graissage": "lubrication",
    "débit": "flow rate", "puissance": "power", "vanne": "valve",
}


def _plain(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


def expand_query(query, *, visual=False):
    plain = _plain(query)
    matches = []
    terms = TERMS | VISUAL_TERMS if visual else TERMS
    for term, translation in sorted(terms.items(), key=lambda item: -len(item[0])):
        pattern = r"\b" + re.escape(_plain(term)) + r"\b"
        if re.search(pattern, plain):
            for word in translation.split():
                if word not in matches and not re.search(r"\b" + re.escape(word) + r"\b", plain):
                    matches.append(word)
    return query + " | " + " ".join(matches) if matches else query
