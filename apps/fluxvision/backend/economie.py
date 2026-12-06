"""Domaine 4 du challenge — « Économie locale » : indicateurs d'activité Orange Money par commune, équipement en points de service,
opportunités pour un commerçant, synthèse pour une collectivité, et validation des indicateurs.

Tout est calculé à partir des tables déjà présentes dans Neon (lecture seule) :
  resultats.flux_estimations (présence, Orange Money par hexagone et par jour), resultats.flux_previsions,
  points_om (points Orange Money), lieux_osm (commerces et services OpenStreetMap), rgph_population_2021 (recensement ANStat).
Principe de confidentialité inchangé : aucun hexagone de moins de 50 personnes n'est diffusé, aucune donnée individuelle.
Les fonctions de calcul (préfixe `calc_`) ne touchent pas la base : elles reçoivent des DataFrames et se testent seules.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import HTTPException

SEUIL_BESOIN = 40            # tension demande/offre (0-100) à partir de laquelle un hexagone est dit « sous-équipé »
RAYON_OFFRE_KM = 1.5         # un point de service est rattaché à l'hexagone le plus proche, s'il est à moins de 1,5 km

# Définition OSM des catégories d'offre (colonnes amenity / shop de lieux_osm)
AMENITY_FIN = ("bank", "atm", "money_transfer", "bureau_de_change", "payment_centre")
AMENITY_COM = ("marketplace", "restaurant", "cafe", "fast_food", "pharmacy")
CAT_FIN = ("banque",)                                                        # catégories OEMI (osm_category) : banques et distributeurs
CAT_COM = ("marche", "commerce_alimentaire", "commerce_autre", "pharmacie")  # commerces recensés
# Points Orange Money d'Abidjan fournis avec Liquidity OM (monde simulé) : repli quand points_om (Neon) n'a rien dans la zone
CSV_POINTS = Path(__file__).resolve().parents[2] / "liquidityom" / "moteur_ia" / "data" / "points_om.csv"


def _norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def _pct(s: pd.Series) -> pd.Series:
    """Rang centile 0-100 (1 valeur -> 50)."""
    return 100 * s.rank(pct=True, method="average") if len(s) > 1 else s * 0 + 50


def _plus_proche(lat, lon, hlat, hlon, pas=4000):
    """Indice et distance (km) de l'hexagone le plus proche pour chaque point (calcul par blocs : peu de mémoire)."""
    lat, lon = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    ha, ho = np.radians(np.asarray(hlat, float))[None, :], np.radians(np.asarray(hlon, float))[None, :]
    idx, dist = [], []
    for i in range(0, len(lat), pas):
        la, lo = lat[i:i + pas, None], lon[i:i + pas, None]
        a = np.sin((ha - la) / 2) ** 2 + np.cos(la) * np.cos(ha) * np.sin((ho - lo) / 2) ** 2
        d = 2 * 6371 * np.arcsin(np.sqrt(a))
        j = d.argmin(axis=1)
        idx.append(j)
        dist.append(d[np.arange(len(j)), j])
    return (np.concatenate(idx), np.concatenate(dist)) if idx else (np.array([], int), np.array([]))


def _compter(d: pd.DataFrame, pts: pd.DataFrame | None, rayon=RAYON_OFFRE_KM) -> pd.Series:
    """Nombre de points (lat, lon) rattachés à chaque hexagone de `d` (index h3)."""
    out = pd.Series(0, index=d.h3, dtype=int)
    if pts is None or pts.empty:
        return out
    i, dist = _plus_proche(pts.lat, pts.lon, d.lat, d.lon)
    ok = dist <= rayon
    vc = pd.Series(d.h3.to_numpy()[i[ok]]).value_counts()
    out.loc[vc.index] = vc.to_numpy()
    return out


# ---------------------------------------------------------------- calculs purs
def calc_hexagones(d: pd.DataFrame, points_om: pd.DataFrame | None, lieux: pd.DataFrame | None) -> pd.DataFrame:
    """Un hexagone par ligne, hexagones masqués (< 50 personnes) exclus. Colonnes ajoutées :
    n_points_om, n_commerces, n_services_fin, demande_om, besoin (tension demande/offre 0-100), score_opportunite (0-100)."""
    d = d.copy()
    masque = d.masque_confidentialite.astype(bool)
    if lieux is not None and len(lieux):
        cat = lieux["category"] if "category" in lieux else pd.Series(None, index=lieux.index, dtype=object)
        fin = lieux[lieux.amenity.isin(AMENITY_FIN) | cat.isin(CAT_FIN)]
        com = lieux[lieux.shop.notna() | lieux.amenity.isin(AMENITY_COM) | cat.isin(CAT_COM)]
    else:
        fin = com = None
    d["n_points_om"] = d.h3.map(_compter(d, points_om)).to_numpy()
    d["n_services_fin"] = d.h3.map(_compter(d, fin)).to_numpy()
    d["n_commerces"] = d.h3.map(_compter(d, com)).to_numpy()
    d = d[~masque].copy()
    if d.empty:
        return d
    d["demande_om"] = d.om_retraits_nb + d.om_paiements_marchands_nb
    offre = d.n_points_om + d.n_services_fin
    d["besoin"] = (_pct(d.demande_om) - _pct(offre)).clip(lower=0).round(1)
    # Opportunité pour un commerçant : beaucoup de monde (40 %), clientèle qui paie par Orange Money (30 %), peu de concurrence visible (30 %)
    d["score_opportunite"] = (0.4 * _pct(d.estim_recalibree) + 0.3 * _pct(d.om_paiements_marchands_nb) + 0.3 * (100 - _pct(d.n_commerces))).round(1)
    return d


def calc_communes(d: pd.DataFrame, hex_pub: pd.DataFrame, rgph: pd.DataFrame | None = None) -> pd.DataFrame:
    """Synthèse par commune (sur les seuls hexagones publiables) : population présente, activité Orange Money, équipement, besoins."""
    if hex_pub.empty:
        return pd.DataFrame()
    g = hex_pub.groupby("commune")
    w = lambda x: float(np.average(x, weights=hex_pub.loc[x.index, "estim_recalibree"].clip(lower=1e-9)))   # moyenne pondérée par la présence
    c = pd.DataFrame({
        "presence": g.estim_recalibree.sum(), "residents": g.residents_presents.sum(), "navetteurs": g.navetteurs.sum(),
        "visiteurs": g.visiteurs.sum(), "transfrontaliers": g.transfrontaliers.sum(),
        "volume_om": g.om_volume_fcfa.sum(), "paiements_marchands": g.om_paiements_marchands_nb.sum(), "retraits": g.om_retraits_nb.sum(),
        "score_activite": g.indice_activite.apply(w), "besoin_moyen": g.besoin.mean(),
        "n_points_om": g.n_points_om.sum(), "n_services_fin": g.n_services_fin.sum(), "n_commerces": g.n_commerces.sum(),
        "hex_publies": g.h3.count(), "hex_sous_equipes": g.besoin.apply(lambda s: int((s >= SEUIL_BESOIN).sum())),
    })
    c["hex_total"] = d.groupby("commune").h3.count().reindex(c.index)
    c["part_navetteurs"] = 100 * c.navetteurs / c.presence
    c["paiements_pour_1000"] = 1000 * c.paiements_marchands / c.presence
    c["points_pour_10000"] = 1e4 * (c.n_points_om + c.n_services_fin) / c.presence
    c["rang_activite"] = c.score_activite.rank(ascending=False, method="min").astype(int)
    if rgph is not None and len(rgph):
        r = rgph.assign(cle=rgph.sous_prefecture.map(_norm)).drop_duplicates("cle").set_index("cle").population_total
        c["population_rgph"] = [r.get(_norm(n)) for n in c.index]
        c["presence_sur_rgph"] = c.presence / c.population_rgph
    else:
        c["population_rgph"], c["presence_sur_rgph"] = np.nan, np.nan
    med = c.points_pour_10000.median()
    besoins = []
    for n, r in c.iterrows():
        b = []
        if r.hex_publies and r.hex_sous_equipes / r.hex_publies >= 0.3:
            b.append("Renforcer le maillage de points de service (hexagones sous-équipés)")
        elif r.points_pour_10000 < 0.5 * med:
            b.append("Offre de points de service faible par rapport à la population présente")
        if r.part_navetteurs >= 35:
            b.append("Forte pression en journée : services pour navetteurs")
        if r.score_activite >= 66:
            b.append("Zone commerciale très active : sécuriser la liquidité Orange Money")
        elif r.score_activite <= 33:
            b.append("Activité économique faible : potentiel d'animation commerciale")
        besoins.append(b or ["Aucun besoin prioritaire détecté"])
    c["besoins"] = besoins
    return c.reset_index().rename(columns={"index": "commune"}).sort_values("score_activite", ascending=False)


def _mape(est, ref):
    ok = ref > 0
    return float((np.abs(est[ok] - ref[ok]) / ref[ok]).mean()) if ok.any() else None


def calc_validation_prevision(serie: pd.DataFrame, par_commune: pd.DataFrame) -> dict:
    """Prévision à 14 jours comparée à l'observé et à une prévision naïve (même jour 14 jours avant)."""
    s = serie.dropna(subset=["prevu"]).copy()
    pc = par_commune.dropna(subset=["prevu"])
    com = []
    for n, g in pc.groupby("commune"):
        com.append({"commune": n, "mape_modele": _mape(g.prevu, g.observe),
                    "mape_naif": _mape(g.naif.dropna(), g.observe[g.naif.notna()]) if g.naif.notna().any() else None})
    m, nv = _mape(s.prevu, s.observe), (_mape(s.naif.dropna(), s.observe[s.naif.notna()]) if s.naif.notna().any() else None)
    return {"mape_modele": m, "mape_naif": nv, "gain": (1 - m / nv) if m is not None and nv else None, "n_jours": int(len(s)),
            "serie": json.loads(s.round(0).to_json(orient="records")), "communes": com}


def calc_validation_redressement(par_jour: pd.DataFrame, par_commune_jour: pd.DataFrame) -> dict:
    """Estimation de présence (redressée / méthode France) comparée à la présence de référence de la simulation."""
    p = par_commune_jour
    com = []
    for n, g in p.groupby("commune"):
        com.append({"commune": n, "mape_redresse": _mape(g.estim_recalibree, g.presence_reelle), "mape_france": _mape(g.estim_france, g.presence_reelle),
                    "biais_redresse": float((g.estim_recalibree.sum() / g.presence_reelle.sum() - 1)) if g.presence_reelle.sum() else None})
    corr = float(p.estim_recalibree.corr(p.presence_reelle)) if len(p) > 2 else None
    return {"mape_redresse": _mape(p.estim_recalibree, p.presence_reelle), "mape_france": _mape(p.estim_france, p.presence_reelle),
            "correlation": corr, "n": int(len(p)), "communes": com, "serie": json.loads(par_jour.round(0).to_json(orient="records")),
            "nature_reference": "présence de référence simulée (pas de mesure terrain)"}


def calc_validation_rgph(residents: pd.DataFrame, rgph: pd.DataFrame) -> dict:
    """Contrôle externe sur des données publiques réelles : population résidente estimée par commune vs recensement RGPH 2021 (ANStat)."""
    if rgph is None or rgph.empty:
        return {"ok": False, "message": "Table rgph_population_2021 vide ou absente de la base."}
    r = rgph.assign(cle=rgph.sous_prefecture.map(_norm)).drop_duplicates("cle").set_index("cle")
    t = residents.assign(cle=residents.commune.map(_norm))
    t["population_rgph"] = t.cle.map(r.population_total)
    ok = t.dropna(subset=["population_rgph"])
    manque = sorted(t[t.population_rgph.isna()].commune.tolist())
    if len(ok) < 3:
        return {"ok": False, "message": f"Seulement {len(ok)} commune(s) rapprochée(s) du RGPH : noms à aligner.", "non_rapprochees": manque}
    ok = ok.assign(ratio=ok.residents_moy / ok.population_rgph)
    rho = float(ok.residents_moy.rank().corr(ok.population_rgph.rank()))
    return {"ok": True, "spearman": rho, "ratio_median": float(ok.ratio.median()), "n_communes": int(len(ok)), "non_rapprochees": manque,
            "communes": json.loads(ok[["commune", "residents_moy", "population_rgph", "ratio"]].round(3).to_json(orient="records")),
            "lecture": "Le rang des communes (du plus au moins peuplé) doit être proche du recensement ; le niveau absolu peut différer (population présente ≠ population de résidence)."}


URL_BCEAO_2024 = "https://www.bceao.int/sites/default/files/2026-03/Rapport%20annuel%20sur%20les%20services%20financiers%20num%C3%A9riques%20dans%20l%27UEMOA%20-%202024.pdf"
URL_BCEAO_2025 = "https://www.bceao.int/sites/default/files/2026-10/Tableau%20de%20bord%20de%20l%27inclusion%20financi%C3%A8re%20dans%20l%27UEMOA-2025.pdf"
URL_ARTCI = "https://www.koaci.com/article/2025/09/11/cote-divoire/societe/cote-divoire-telephonie-mobile-59942676-dabonnes-au-30-juin-2025-et-un-chiffre-daffaires-de-plus-de-257-milliards-ht_190072.html"
URL_FINDEX = "https://www.incotedivoire.net/article-flash/C%C3%B4te%20d%E2%80%99Ivoire:%20Mobile%20Money%20Drives%20Financial%20Inclusion,%20but%20Access%20to%20Credit%20Remains%20Limited"
_B24, _B25 = "BCEAO — Rapport annuel sur les services financiers numériques dans l'UEMOA 2024", "BCEAO — Tableau de bord de l'inclusion financière dans l'UEMOA 2025"
_ART, _FIN = "ARTCI — marché des télécoms T2 2025 (relayé par Koaci)", "Banque mondiale — Global Findex 2025 (relayé par InCôted'Ivoire)"

# Chiffres nationaux publics (commune = « NATIONAL »). Extraits des documents cités ; les sources relayées (ARTCI, Findex) sont à re-vérifier dans le document d'origine.
REFERENCES = [
    dict(source_name=_B24, source_url=URL_BCEAO_2024, indicator="Comptes de monnaie électronique ouverts", year=2024, value=99649204, unit="comptes", notes="Côte d'Ivoire ; annexes 2 et 4 du rapport"),
    dict(source_name=_B24, source_url=URL_BCEAO_2024, indicator="Transactions de monnaie électronique (nombre)", year=2024, value=2549268326, unit="transactions", notes="Côte d'Ivoire ; annexe 2"),
    dict(source_name=_B24, source_url=URL_BCEAO_2024, indicator="Transactions de monnaie électronique (valeur)", year=2024, value=55728543, unit="millions FCFA",
         notes="Côte d'Ivoire ; annexe 4 (l'annexe 2 donne 55 728 689 : écart de quelques unités à l'arrondi ; unité à re-vérifier dans le PDF)"),
    dict(source_name=_B24, source_url=URL_BCEAO_2024, indicator="Points de service de monnaie électronique", year=2024, value=424562, unit="points",
         notes="Côte d'Ivoire ; 347 GAB + 422 631 sous-distributeurs + 1 584 distributeurs principaux (annexes 2 et 4)"),
    dict(source_name=_B24, source_url=URL_BCEAO_2024, indicator="Commerces inscrits au paiement marchand (QR code)", year=2024, value=2719463, unit="commerces", notes="Côte d'Ivoire ; annexe 4, rubrique Acceptation"),
    dict(source_name=_B25, source_url=URL_BCEAO_2025, indicator="Comptes de monnaie électronique ouverts", year=2025, value=109646789, unit="comptes", notes="Côte d'Ivoire ; tableau 3.6, p. 12 (38,51 % de l'UEMOA)"),
    dict(source_name=_B25, source_url=URL_BCEAO_2025, indicator="Comptes de monnaie électronique actifs (90 jours)", year=2025, value=33298129, unit="comptes", notes="Côte d'Ivoire ; tableau 3.6, p. 12 (35,92 % de l'UEMOA)"),
    dict(source_name=_ART, source_url=URL_ARTCI, indicator="Abonnés à la téléphonie mobile", year=2025, value=59942676, unit="abonnés", notes="Au 30 juin 2025 ; 57 195 791 un an plus tôt ; Orange 30 865 164, MTN 17 116 804, Moov 11 960 708"),
    dict(source_name=_ART, source_url=URL_ARTCI, indicator="Abonnés mobile money (tous opérateurs)", year=2025, value=26521575, unit="abonnés", notes="Au 30 juin 2025"),
    dict(source_name=_ART, source_url=URL_ARTCI, indicator="Abonnés Orange Money", year=2025, value=16216656, unit="abonnés", notes="Au 30 juin 2025 ; MTN MoMo 7 990 791 ; Moov Money 2 314 128"),
    dict(source_name=_FIN, source_url=URL_FINDEX, indicator="Adultes avec un compte mobile money", year=2024, value=60.5, unit="% des adultes",
         notes="Enquête 2024 ; chiffre cité par un article : à re-vérifier dans GlobalFindexDatabase2025.xlsx (thedocs.worldbank.org)"),
]
for _r in REFERENCES:
    _r["commune"] = "NATIONAL"


SOURCES = [
    {"source": "RGPH 2021 — ANStat (ex-INS)", "usage": "Population officielle par commune et sous-préfecture : contrôle externe des populations estimées", "etat": "Utilisée ici",
     "dans_neon": "rgph_population_2021", "licence": "Publication officielle ; citer la source", "url": "https://plan.gouv.ci/uploads/publications/RGPH2021-RESULTATS-GLOBAUX-VF.pdf"},
    {"source": "WorldPop (grille 100 m, 2015-2030)", "usage": "Seconde estimation de population (modélisée) pour recouper le RGPH", "etat": "Disponible en base",
     "dans_neon": "rural_estime_worldpop, population_grille", "licence": "CC BY 4.0 (à confirmer)", "url": "https://hub.worldpop.org/geodata/listing?id=100"},
    {"source": "OpenStreetMap", "usage": "Commerces, marchés, banques/ATM, villes et villages : offre de services et concurrence", "etat": "Utilisée ici",
     "dans_neon": "lieux_osm, localites_osm", "licence": "ODbL (attribution + partage à l'identique)", "url": "https://www.openstreetmap.org/copyright"},
    {"source": "Overture Maps — Places", "usage": "Recoupement de la complétude des commerces OSM", "etat": "À collecter", "dans_neon": "lieux_overture",
     "licence": "À vérifier pour la release utilisée", "url": "https://docs.overturemaps.org/"},
    {"source": "BCEAO — Rapport annuel sur les services financiers numériques dans l'UEMOA (2024) et Tableau de bord de l'inclusion financière (2025)",
     "usage": "Ordre de grandeur national : comptes, transactions et points de service de monnaie électronique ; contrôle de l'échelle des volumes Orange Money",
     "etat": "Chiffres extraits, à vérifier", "dans_neon": "indicateurs_externes (à charger avec load_extra.py)", "licence": "Publication officielle ; citer",
     "url": "https://www.bceao.int/fr/publications/rapport-annuel-sur-les-services-financiers-numeriques-dans-luemoa-2024"},
    {"source": "Banque mondiale — Global Findex 2025", "usage": "Part des adultes possédant un compte mobile money en Côte d'Ivoire : valide l'ordre de grandeur de la clientèle potentielle",
     "etat": "Chiffre relayé, à vérifier", "dans_neon": "indicateurs_externes (à charger avec load_extra.py)", "licence": "Données ouvertes Banque mondiale (CC BY 4.0, à confirmer)", "url": "https://www.worldbank.org/en/publication/globalfindex"},
    {"source": "ARTCI — statistiques du marché des télécoms", "usage": "Parc de SIM et abonnés mobile money : valide le coefficient multi-SIM et la part de marché d'Orange Money", "etat": "Chiffres relayés, à vérifier",
     "dans_neon": "indicateurs_externes (à charger avec load_extra.py)", "licence": "Publication officielle ; citer", "url": "https://www.artci.ci/"},
    {"source": "Les transports en chiffres (DPSPP, Ministère des Transports)", "usage": "Passagers SOTRA et lagunaires à Abidjan : ordre de grandeur de la mobilité quotidienne",
     "etat": "Disponible en base", "dans_neon": "observations issues de PDF (source_catalog)", "licence": "Publication officielle ; licence de réutilisation à confirmer", "url": ""},
    {"source": "GTFS Abidjan (Digital Transport for Africa)", "usage": "Accessibilité des zones (arrêts, lignes)", "etat": "Non utilisable en commercial",
     "dans_neon": "arrets_transport", "licence": "Creative Commons non commerciale", "url": "https://hub.tumidata.org/dataset/gtfs"},
    {"source": "Orange D4D (2011-2012)", "usage": "Référence historique de la couverture réseau (sanity check)", "etat": "Non vérifiée", "dans_neon": "antennes_reseau",
     "licence": "Conditions du challenge : pas de redistribution ; données de plus de 14 ans", "url": "https://arxiv.org/abs/1210.0137"},
    {"source": "Orange — Flux Vision et Orange Money réels (agrégés)", "usage": "Seule vraie mesure de la fréquentation et de l'activité : validation finale", "etat": "Non accordée",
     "dans_neon": "—", "licence": "Autorisation écrite d'Orange obligatoire ; loi 2013-450 / ARTCI", "url": ""},
]


def calc_ordre_grandeur(ref: dict, vol_jour_om: float | None, pop_abidjan: float | None, pop_nationale: float | None) -> dict:
    """Compare le monde simulé aux chiffres nationaux publics (BCEAO, ARTCI). `ref` : {(indicateur, année): valeur}.
    Trois contrôles : valeur Orange Money par habitant, abonnés mobile par habitant (coefficient multi-SIM), points de service pour 10 000 habitants."""
    g = lambda ind, an: ref.get((ind, an))
    val_nat = g("Transactions de monnaie électronique (valeur)", 2024)
    om, mm = g("Abonnés Orange Money", 2025), g("Abonnés mobile money (tous opérateurs)", 2025)
    abonnes, points = g("Abonnés à la téléphonie mobile", 2025), g("Points de service de monnaie électronique", 2024)
    out = {"controles": [], "references": [{"indicateur": k[0], "annee": k[1], "valeur": v} for k, v in sorted(ref.items(), key=lambda kv: (kv[0][1], kv[0][0]))]}
    part_om = om / mm if om and mm else None
    if val_nat and pop_nationale and pop_abidjan and vol_jour_om:
        sim_hab = vol_jour_om * 365 / pop_abidjan
        nat_hab = val_nat * 1e6 / pop_nationale
        attendu = nat_hab * (part_om or 1)
        r = sim_hab / attendu
        out["controles"].append({
            "nom": "Valeur Orange Money par habitant et par an", "simule": sim_hab, "reference": attendu, "rapport": r, "unite": "FCFA / hab.",
            "plausible": 0.5 <= r <= 4,
            "lecture": "Référence = valeur nationale BCEAO 2024 (tous opérateurs) par habitant, × part d'Orange Money dans les abonnés mobile money" + (f" ({part_om * 100:.0f} %, ARTCI 2025)" if part_om else "") +
                       ". Abidjan étant plus actif que la moyenne, un rapport de 0,5 à 4 est jugé cohérent (seuil indicatif).",
        })
    if abonnes and pop_nationale:
        out["controles"].append({"nom": "Abonnés mobile par habitant (multi-SIM)", "simule": None, "reference": abonnes / pop_nationale, "rapport": None, "unite": "SIM / hab.",
                                 "plausible": None, "lecture": "Abonnés ARTCI 2025 / population RGPH 2021 : sert à vérifier l'hypothèse « environ 2 SIM par habitant » du redressement."})
    if points and pop_nationale:
        out["controles"].append({"nom": "Points de service monnaie électronique pour 10 000 habitants", "simule": None, "reference": points / pop_nationale * 1e4, "rapport": None,
                                 "unite": "points / 10 000 hab.", "plausible": None, "lecture": "Niveau national BCEAO 2024 (agents, GAB, distributeurs, tous opérateurs) : repère pour juger l'équipement des communes."})
    out["part_orange_money"] = part_om
    return out


# ---------------------------------------------------------------- accès base
def _m():
    from . import main as m          # import tardif : main.py inclut ce routeur
    return m


def _points_om() -> tuple[pd.DataFrame | None, dict]:
    """Points Orange Money : Neon d'abord (vue v_om_point_features puis points_om), puis le fichier d'Abidjan de Liquidity OM. Renvoie aussi le détail des sources."""
    info, frames = {"neon": None, "erreur_neon": None, "csv": None}, []
    for sql in ("SELECT latitude AS lat, longitude AS lon FROM v_om_point_features",
                "SELECT ST_Y(geom) AS lat, ST_X(geom) AS lon FROM points_om"):
        try:
            df = pd.DataFrame(_m().rows(sql))
            info["neon"], info["erreur_neon"] = int(len(df)), None
            if len(df):
                frames.append(df[["lat", "lon"]])
            break
        except HTTPException as e:
            info["erreur_neon"] = str(e.detail)
    try:
        if CSV_POINTS.exists():
            c = pd.read_csv(CSV_POINTS, usecols=["lat", "lon"])
            info["csv"] = int(len(c))
            frames.append(c)
    except (OSError, ValueError):
        pass
    return (pd.concat(frames, ignore_index=True).astype(float) if frames else None), info


def _lieux(d: pd.DataFrame) -> pd.DataFrame | None:
    """Commerces et services : lieux_osm, plus les points d'intérêt Geofabrik (osm_geofabrik_features) s'ils sont chargés ; doublons retirés."""
    m = _m()
    marge = 0.1
    bb = dict(a=float(d.lat.min() - marge), b=float(d.lat.max() + marge), c=float(d.lon.min() - marge), e=float(d.lon.max() + marge))
    frames = []
    # Chaque source a des variantes : lieux_osm n'a pas toujours les colonnes amenity / shop (seule `category` est sûre).
    sources = (
        ("SELECT latitude AS lat, longitude AS lon, category, amenity, shop FROM lieux_osm "
         "WHERE latitude BETWEEN :a AND :b AND longitude BETWEEN :c AND :e",
         "SELECT latitude AS lat, longitude AS lon, category, NULL::text AS amenity, NULL::text AS shop FROM lieux_osm "
         "WHERE latitude BETWEEN :a AND :b AND longitude BETWEEN :c AND :e"),
        ("SELECT ST_Y(ST_Centroid(geom)) AS lat, ST_X(ST_Centroid(geom)) AS lon, category, NULL::text AS amenity, NULL::text AS shop "
         "FROM osm_geofabrik_features WHERE layer_name = 'gis_osm_pois_free' "
         "AND geom && ST_MakeEnvelope(:c, :a, :e, :b, 4326)",),
    )
    for variantes in sources:
        for sql in variantes:
            try:
                df = pd.DataFrame(m.rows(sql, **bb))
            except HTTPException:
                continue          # variante suivante
            if len(df):
                frames.append(df)
            break
    if not frames:
        return None
    out = pd.concat(frames, ignore_index=True)
    if "category" not in out:
        out["category"] = None
    return out.assign(_k=out.lat.round(5).astype(str) + out.lon.round(5).astype(str) + out.category.astype(str)).drop_duplicates("_k").drop(columns="_k")


def _rgph() -> pd.DataFrame | None:
    m = _m()
    for sql in ("SELECT sous_prefecture, population_total FROM rgph_population_2021 WHERE departement ILIKE '%ABIDJAN%' OR district ILIKE '%ABIDJAN%' OR region ILIKE '%ABIDJAN%'",
                "SELECT sous_prefecture, population_total FROM rgph_population_2021"):
        try:
            r = pd.DataFrame(m.rows(sql))
        except HTTPException:
            return None
        if len(r):
            return r
    return None


def _construire(jour: date):
    m = _m()
    d = m._flux_day(jour)
    pts, info = _points_om()
    lieux = _lieux(d)
    hexa = calc_hexagones(d, pts, lieux)
    communes = calc_communes(d, hexa, _rgph())
    # « points_om » = au moins un point Orange Money rattaché à un hexagone de la zone ; « detail » explique d'où viennent les points
    dispo = {"points_om": bool(len(hexa) and hexa.n_points_om.sum() > 0), "osm": bool(lieux is not None and len(lieux) > 0),
             "detail": {**info, "n_commerces": int(hexa.n_commerces.sum()) if len(hexa) else 0, "n_points_rattaches": int(hexa.n_points_om.sum()) if len(hexa) else 0}}
    return d, hexa, communes, dispo


def _json(df: pd.DataFrame):
    return json.loads(df.to_json(orient="records"))


def eco_local(jour: date, commune: str | None = None):
    """Économie locale : score d'activité Orange Money par commune, zones sous-équipées, opportunités pour un commerçant (hexagones publiables seulement)."""
    d, hexa, com, dispo = _construire(jour)
    h = hexa if not commune else hexa[hexa.commune == commune]
    cols = ["h3", "commune", "lat", "lon", "estim_recalibree", "indice_activite", "demande_om", "n_points_om", "n_services_fin", "n_commerces", "besoin", "score_opportunite"]
    h = h[cols].round(1)
    kpi = {"communes": int(len(com)), "hex_publies": int(len(hexa)), "hex_masques": int(len(d) - len(hexa)),
           "hex_sous_equipes": int((hexa.besoin >= SEUIL_BESOIN).sum()) if len(hexa) else 0,
           "commune_plus_active": com.iloc[0].commune if len(com) else None}
    return {"kpi": kpi, "disponibilite": dispo, "seuil_besoin": SEUIL_BESOIN,
            "communes": _json(com.drop(columns=["besoins"])), "hexagones": _json(h),
            "sous_equipes": _json(h.sort_values("besoin", ascending=False).head(25)),
            "opportunites": _json(h.sort_values("score_opportunite", ascending=False).head(25))}


def eco_collectivite(jour: date):
    """Synthèse par commune pour une collectivité : population présente, activité, équipement et besoins en services."""
    d, hexa, com, dispo = _construire(jour)
    return {"jour": str(jour), "disponibilite": dispo, "seuil_besoin": SEUIL_BESOIN, "communes": _json(com)}


def _propre(x):
    """NaN / infini -> null (JSON valide) dans toute la structure."""
    if isinstance(x, dict):
        return {k: _propre(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_propre(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return float(x) if np.isfinite(x) else None
    return x


def _bloc(f):
    try:
        return _propre(f())
    except HTTPException as e:
        return {"erreur": e.detail}


def eco_validation(depuis: date = date(2026, 6, 1)):
    m = _m()

    def prevision():
        pc = pd.DataFrame(m.rows("SELECT date, commune, SUM(estim_recalibree) AS observe, SUM(prev) AS prevu, SUM(\"prev_naif_J14\") AS naif "
                                 "FROM resultats.flux_previsions WHERE date >= :d GROUP BY date, commune", d=depuis))
        s = pc.groupby("date")[["observe", "prevu", "naif"]].sum(min_count=1).reset_index()
        return calc_validation_prevision(s, pc)

    def redressement():
        pcj = pd.DataFrame(m.rows("SELECT date, commune, SUM(estim_recalibree) AS estim_recalibree, SUM(estim_france) AS estim_france, SUM(presence_reelle) AS presence_reelle "
                                  "FROM resultats.flux_estimations GROUP BY date, commune"))
        pj = pcj.groupby("date")[["estim_recalibree", "estim_france", "presence_reelle"]].sum().reset_index()
        return calc_validation_redressement(pj, pcj)

    def externe():
        res = pd.DataFrame(m.rows("SELECT commune, AVG(r) AS residents_moy FROM (SELECT date, commune, SUM(residents_presents) AS r "
                                  "FROM resultats.flux_estimations GROUP BY date, commune) t GROUP BY commune"))
        return calc_validation_rgph(res, _rgph())

    def ordre_grandeur():
        ref, origine = {}, "fichier du dépôt"
        try:
            for r in m.rows("SELECT indicator, year_ref, value FROM indicateurs_externes WHERE commune = 'NATIONAL'"):
                ref[(r["indicator"], int(r["year_ref"]))] = float(r["value"])
            origine = "table indicateurs_externes" if ref else origine
        except HTTPException:
            pass
        if not ref:
            ref = {(r["indicator"], r["year"]): float(r["value"]) for r in REFERENCES}
        v = m.rows("SELECT AVG(v) AS vol FROM (SELECT date, SUM(om_volume_fcfa) AS v FROM resultats.flux_estimations GROUP BY date) t")
        rg, pop_abj = _rgph(), None
        nat = m.rows("SELECT SUM(population_total) AS n FROM rgph_population_2021")
        res = pd.DataFrame(m.rows("SELECT DISTINCT commune FROM resultats.flux_estimations"))
        if rg is not None and len(rg) and len(res):
            cles = set(res.commune.map(_norm))
            pop_abj = float(rg[rg.sous_prefecture.map(_norm).isin(cles)].drop_duplicates("sous_prefecture").population_total.sum()) or None
        out = calc_ordre_grandeur(ref, v[0]["vol"] if v else None, pop_abj, float(nat[0]["n"]) if nat and nat[0]["n"] else None)
        out["origine"] = origine
        out["simule"] = {"volume_om_par_jour_fcfa": v[0]["vol"] if v else None, "population_abidjan_rgph": pop_abj}
        return out

    return {"prevision": _bloc(prevision), "redressement": _bloc(redressement), "externe": _bloc(externe), "ordre_grandeur": _bloc(ordre_grandeur), "sources": SOURCES}


def eco_diagnostic():
    """Aide au dépannage : ce que la base contient réellement dans la zone des hexagones (points Orange Money, commerces, banques, RGPH)."""
    m = _m()
    d = m._flux_day(date(2026, 9, 15))
    marge = 0.1
    bb = dict(a=float(d.lat.min() - marge), b=float(d.lat.max() + marge), c=float(d.lon.min() - marge), e=float(d.lon.max() + marge))

    def essai(sql, **p):
        try:
            return m.rows(sql, **p)
        except HTTPException as e:
            return {"erreur": e.detail}
    pts, info = _points_om()
    return _propre({
        "zone_hexagones": bb,
        "points_om": {**info, "rattaches_aux_hexagones": int(_compter(d, pts).sum()) if pts is not None else 0},
        "lieux_osm_par_categorie": essai("SELECT category, COUNT(*) AS n FROM lieux_osm WHERE latitude BETWEEN :a AND :b AND longitude BETWEEN :c AND :e GROUP BY category ORDER BY n DESC", **bb),
        "lieux_osm_total": essai("SELECT COUNT(*) AS n, COUNT(DISTINCT zone_code) AS zones FROM lieux_osm"),
        "geofabrik_par_categorie": essai("SELECT category, COUNT(*) AS n FROM osm_geofabrik_features WHERE layer_name = 'gis_osm_pois_free' "
                                         "AND geom && ST_MakeEnvelope(:c, :a, :e, :b, 4326) GROUP BY category ORDER BY n DESC", **bb),
        "rgph_abidjan": essai("SELECT departement, sous_prefecture, population_total FROM rgph_population_2021 WHERE departement ILIKE '%ABIDJAN%' OR district ILIKE '%ABIDJAN%' ORDER BY population_total DESC LIMIT 20"),
        "communes_flux": sorted(d.commune.unique().tolist()),
    })


# Routes à enregistrer par main.py avec app.add_api_route (routes ordinaires : visibles dans app.routes, quelle que soit la version de FastAPI)
ROUTES = [("/api/eco/local", eco_local), ("/api/eco/collectivite", eco_collectivite), ("/api/eco/validation", eco_validation), ("/api/eco/diagnostic", eco_diagnostic)]
