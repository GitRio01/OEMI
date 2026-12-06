"""Paramètres globaux du MVP OEMI (Orange EcoMobility Intelligence).

Toutes les données produites par ce projet sont SYNTHÉTIQUES. Les paramètres
ci-dessous (coordonnées, calendriers, ordres de grandeur) servent uniquement à
rendre la simulation réaliste ; ils ne proviennent pas de données Orange.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
MODEL_DIR = ROOT / "models"
REPORT_DIR = ROOT / "reports"
FIG_DIR = REPORT_DIR / "figures"

SEED = 42

# ---------------------------------------------------------------- Mode urbain
URBAN_START = "2025-01-01"
URBAN_END = "2026-10-31"
URBAN_TEST_START = "2026-07-01"   # validation chronologique : 4 derniers mois en test
N_POINTS = 240                     # points de vente Orange Money simulés
HORIZON_MAX = 7                    # horizon de prévision (jours)

# Communes pilotes d'Abidjan : (lat, lon, population relative, jour de marché principal 0=lundi)
COMMUNES = {
    "Plateau":     (5.3236, -4.0197, 0.55, 2),
    "Adjamé":      (5.3600, -4.0230, 1.30, 5),
    "Abobo":       (5.4180, -4.0200, 1.60, 6),
    "Yopougon":    (5.3450, -4.0800, 1.80, 5),
    "Cocody":      (5.3600, -3.9900, 1.10, 3),
    "Treichville": (5.2950, -4.0050, 0.90, 4),
    "Marcory":     (5.3000, -3.9850, 0.85, 1),
    "Koumassi":    (5.2950, -3.9500, 1.00, 0),
    "Port-Bouët":  (5.2550, -3.9300, 0.80, 6),
    "Attécoubé":   (5.3350, -4.0400, 0.75, 2),
}

# Type de point : (multiplicateur de demande, sensibilité au jour de marché)
POINT_TYPES = {
    "Marché":       (1.35, 0.45),
    "Gare routière": (1.25, 0.20),
    "Bureaux":      (1.05, 0.05),
    "Résidentiel":  (0.85, 0.10),
}

# Jours fériés / fêtes (Côte d'Ivoire). Les retraits augmentent les 3 jours qui précèdent.
EVENTS = {
    "2025-01-01": "Nouvel An", "2025-03-31": "Korité", "2025-04-21": "Lundi de Pâques",
    "2025-05-01": "Fête du Travail", "2025-05-29": "Ascension", "2025-06-07": "Tabaski",
    "2025-06-09": "Lundi de Pentecôte", "2025-08-07": "Fête de l'Indépendance",
    "2025-08-15": "Assomption", "2025-09-05": "Maouloud", "2025-11-01": "Toussaint",
    "2025-11-15": "Journée de la Paix", "2025-12-25": "Noël",
    "2026-01-01": "Nouvel An", "2026-03-20": "Korité", "2026-04-06": "Lundi de Pâques",
    "2026-05-01": "Fête du Travail", "2026-05-14": "Ascension", "2026-05-25": "Lundi de Pentecôte",
    "2026-05-27": "Tabaski", "2026-08-07": "Fête de l'Indépendance", "2026-08-15": "Assomption",
    "2026-08-25": "Maouloud", "2026-11-01": "Toussaint", "2026-11-15": "Journée de la Paix",
    "2026-12-25": "Noël",
}
MAJOR_EVENTS = {"Korité", "Tabaski", "Noël", "Nouvel An", "Fête de l'Indépendance"}

# ---------------------------------------------------------------- Mode rural
RURAL_START = "2023-01-02"
RURAL_END = "2026-11-30"
RURAL_TEST_START = "2025-09-01"   # test = une campagne cacao complète + une campagne anacarde
RURAL_HORIZON_WEEKS = 4

# Localités : (zone, filière, lat, lon, production relative, densité coopératives, accessibilité 0-1)
LOCALITIES = {
    "San-Pédro":       ("San-Pédro", "cacao",    4.7485, -6.6363, 1.00, 0.80, 0.90),
    "Méagui":          ("San-Pédro", "cacao",    5.4050, -6.5590, 1.15, 0.65, 0.55),
    "Grand-Béréby":    ("San-Pédro", "cacao",    4.6500, -6.9200, 0.55, 0.40, 0.45),
    "Tabou":           ("San-Pédro", "cacao",    4.4230, -7.3530, 0.60, 0.35, 0.40),
    "Soubré":          ("Soubré",    "cacao",    5.7856, -6.6083, 1.40, 0.90, 0.75),
    "Buyo":            ("Soubré",    "cacao",    6.2470, -7.0090, 0.80, 0.50, 0.50),
    "Okrouyo":         ("Soubré",    "cacao",    5.6500, -6.4500, 0.70, 0.45, 0.40),
    "Grand-Zattry":    ("Soubré",    "cacao",    5.9300, -6.4900, 0.65, 0.40, 0.35),
    "Korhogo":         ("Korhogo",   "anacarde", 9.4580, -5.6296, 1.30, 0.85, 0.85),
    "Sinématiali":     ("Korhogo",   "anacarde", 9.5830, -5.3830, 0.75, 0.45, 0.50),
    "Ferkessédougou":  ("Korhogo",   "anacarde", 9.5930, -5.1940, 0.90, 0.55, 0.70),
    "M'Bengué":        ("Korhogo",   "anacarde", 10.0020, -5.9000, 0.60, 0.35, 0.40),
    "Dikodougou":      ("Korhogo",   "anacarde", 9.0670, -5.7730, 0.55, 0.30, 0.35),
}

# Pondérations par défaut du moteur de fusion (modifiables dans le dashboard)
IPS_WEIGHTS = {
    "calendrier": 0.35,     # intensité de la campagne (calendrier officiel)
    "flux_saisonniers": 0.20,
    "revenus_attendus": 0.25,
    "cooperatives": 0.10,
    "accessibilite": 0.10,
}
PRIORITY_WEIGHTS = {"indice": 0.85, "completude": 0.15}
