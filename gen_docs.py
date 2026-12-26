"""Génère 8 documents de maintenance fictifs (2 familles x 4 documents) et un catalogue JSON."""
import json
import os
import pymupdf

OUT = "data/docs"

DOCS = [
    # ---------------- Famille pompe P-200 ----------------
    dict(file="manuel_pompe_p200.pdf", title="Manuel d'utilisation - Pompe centrifuge P-200",
         family="pompe", access="public", version="1.0", pages=[
        "1. Description\nLa pompe centrifuge P-200 transfère de l'eau industrielle.\n"
        "Débit nominal : 40 m3/h. Pression nominale de refoulement : 6 bar. Puissance du moteur : 7,5 kW.\n\n"
        "2. Démarrage\nVérifier que la vanne d'aspiration est ouverte, amorcer la pompe, puis ouvrir "
        "progressivement la vanne de refoulement. Ne jamais faire fonctionner la pompe à sec.",
        "3. Arrêt\nFermer lentement la vanne de refoulement, puis couper le moteur.\n\n"
        "4. Consignes de sécurité\nPorter des gants et des lunettes. Consigner l'équipement avant toute "
        "intervention. Seul un technicien habilité peut ouvrir le carter.\n\n"
        "5. Plaque signalétique\nLe numéro de série se trouve sur le carter moteur, côté ventilateur."]),
    dict(file="procedure_preventive_p200.pdf", title="Procédure de maintenance préventive - Pompe P-200",
         family="pompe", access="technicien", version="2.0", pages=[
        "1. Périodicité\nGraissage des paliers toutes les 500 heures de fonctionnement avec une graisse "
        "polyurée de grade NLGI 2. Contrôle de l'alignement de l'accouplement toutes les 2000 heures.\n\n"
        "2. Garniture mécanique\nContrôler l'absence de fuite. Une fuite supérieure à 10 gouttes par minute "
        "impose le remplacement de la garniture.",
        "3. Contrôle vibratoire\nRelever la vibration sur chaque palier. Valeur normale : inférieure à "
        "4,5 mm/s. Au-delà, planifier une inspection des roulements.\n\n"
        "4. Enregistrement\nConsigner chaque intervention dans l'historique de l'équipement."]),
    dict(file="depannage_p200.pdf", title="Guide de dépannage - Pompe P-200",
         family="pompe", access="technicien", version="1.3", pages=[
        "Codes défaut\nE12 : surchauffe du palier côté moteur. Arrêter la pompe, laisser refroidir 30 minutes, "
        "puis vérifier le graissage.\n\n"
        "E15 : cavitation (bruit de gravier). Vérifier le niveau d'aspiration et le filtre.\n\n"
        "E21 : défaut d'étanchéité de la garniture mécanique. Contrôler la fuite et remplacer si nécessaire."]),
    dict(file="decisions_arret_p200.pdf", title="Décisions d'arrêt et budget - Pompe P-200",
         family="pompe", access="responsable", version="1.0", pages=[
        "Seuil d'arrêt définitif : vibration supérieure à 7,1 mm/s. La décision d'arrêt prolongé est "
        "réservée au responsable maintenance.\n\n"
        "Coût de remplacement complet de la pompe : 18 500 euros. Toute dépense supérieure à 5 000 euros "
        "nécessite la validation du responsable."]),
    # ---------------- Famille compresseur C-310 ----------------
    dict(file="manuel_compresseur_c310.pdf", title="Manuel d'utilisation - Compresseur à vis C-310",
         family="compresseur", access="public", version="1.2", pages=[
        "1. Description\nLe compresseur à vis C-310 fournit de l'air comprimé à l'atelier.\n"
        "Pression de service : 8 bar. Débit : 5,2 m3/min. Puissance du moteur : 30 kW.\n"
        "Température de refoulement normale : 85 °C.\n\n"
        "2. Démarrage\nVérifier le niveau d'huile, purger le condensat, puis lancer le cycle de démarrage "
        "depuis le panneau de commande.",
        "3. Arrêt\nUtiliser l'arrêt normal du panneau de commande. L'arrêt d'urgence est réservé aux "
        "situations dangereuses.\n\n"
        "4. Consignes de sécurité\nNe jamais ouvrir le compresseur sous pression. Consigner l'équipement "
        "avant toute intervention."]),
    dict(file="procedure_preventive_c310.pdf", title="Procédure de maintenance préventive - Compresseur C-310",
         family="compresseur", access="technicien", version="3.0", pages=[
        "1. Périodicité\nVidange de l'huile toutes les 4000 heures. Remplacement du filtre à air toutes les "
        "1000 heures. Remplacement du séparateur d'huile toutes les 8000 heures.\n\n"
        "2. Contrôles\nVérifier chaque semaine l'absence de fuite d'huile et la propreté du refroidisseur.",
        "3. Enregistrement\nConsigner les heures de fonctionnement et les remplacements dans l'historique "
        "de l'équipement."]),
    dict(file="depannage_c310.pdf", title="Guide de dépannage - Compresseur C-310",
         family="compresseur", access="technicien", version="1.1", pages=[
        "Codes défaut\nF07 : pression d'huile basse. Vérifier le niveau d'huile et le filtre à huile.\n\n"
        "F11 : température de refoulement supérieure à 105 °C, arrêt automatique. Vérifier le refroidisseur.\n\n"
        "F19 : pression de service non atteinte. Rechercher des fuites et contrôler la vanne d'aspiration."]),
    dict(file="decisions_arret_c310.pdf", title="Décisions d'arrêt et budget - Compresseur C-310",
         family="compresseur", access="responsable", version="1.0", pages=[
        "Règle d'immobilisation : trois défauts F11 en 24 heures imposent une immobilisation décidée par "
        "le responsable maintenance.\n\n"
        "Coût d'une révision majeure du compresseur : 12 000 euros, sous validation du responsable."]),
]


def build():
    os.makedirs(OUT, exist_ok=True)
    catalog = []
    for d in DOCS:
        doc = pymupdf.open()
        header = f"{d['title']}\nVersion {d['version']} - Accès : {d['access']}\n\n"
        for text in d["pages"]:
            page = doc.new_page()
            rc = page.insert_textbox(pymupdf.Rect(50, 50, 545, 790), header + text,
                                     fontsize=11, fontname="helv")
            if rc < 0:
                raise RuntimeError(f"Texte trop long dans {d['file']}")
        doc.save(os.path.join(OUT, d["file"]))
        doc.close()
        catalog.append({k: d[k] for k in ("file", "family", "access", "version")})
        print("créé :", d["file"], d["access"], "v" + d["version"])
    with open(os.path.join(OUT, "catalog.json"), "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    build()