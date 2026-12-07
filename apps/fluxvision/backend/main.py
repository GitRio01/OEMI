"""API OEMI Flux Vision adapté (FastAPI, lecture seule) : sert les données de la base Neon à l'interface React.

Lancement (depuis la racine de ce dossier, environnement virtuel actif) :
    uvicorn backend.main:app --port 8020
L'interface (frontend/dist) est servie sur http://localhost:8020 ; la documentation de l'API est sur /docs.
Connexion : fichier .env à la racine de ce dossier (DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD), voir .env.example.
Lecture seule : chaque requête est indépendante ; une table absente renvoie une erreur 503 pour cet écran seulement.
"""
import json
from datetime import date
from pathlib import Path

import pandas as pd
import logging

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pandas.errors import DatabaseError as PandasDBError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from . import db

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"
app = FastAPI(title="OEMI — Atlas", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], allow_methods=["GET"], allow_headers=["*"])


def rows(sql: str, **params) -> list[dict]:
    """Exécute une requête en lecture seule et renvoie une liste de dictionnaires JSON-compatibles (NaN -> null)."""
    try:
        with db.engine().connect() as c:
            df = pd.read_sql(text(sql), c, params=params)
    except (SQLAlchemyError, PandasDBError) as e:
        logging.getLogger("oemi").warning("Lecture des données impossible : %s", str(getattr(e, "orig", e)).splitlines()[-1][:300])   # détail réservé au journal serveur
        raise HTTPException(503, "Les données sont momentanément indisponibles. Réessayez dans quelques instants.") from e
    for col in df.select_dtypes(include="datetime").columns:  # minuit partout -> date seule (AAAA-MM-JJ)
        if (df[col].dropna() == df[col].dropna().dt.normalize()).all():
            df[col] = df[col].dt.strftime("%Y-%m-%d")
    return json.loads(df.to_json(orient="records", date_format="iso"))


def one(sql: str, **params) -> dict:
    r = rows(sql, **params)
    return r[0] if r else {}


# ---------------------------------------------------------------- général
@app.get("/api/health")
def health():
    info = one("SELECT current_database() AS base, version() AS version, now() AS heure")
    tables = rows("SELECT table_schema AS schema, table_name AS nom FROM information_schema.tables "
                  "WHERE table_schema IN ('public','resultats') AND table_type='BASE TABLE' ORDER BY 1,2")
    return {"ok": True, "base": info.get("base"), "tables": tables}

@app.get("/api/overview")
def overview():
    """Chiffres clés du flux de population : lignes d'estimation publiées et période couverte."""
    try:
        flux = one("SELECT COUNT(*) AS n, MIN(date)::date AS debut, MAX(date)::date AS fin FROM resultats.flux_estimations")
    except HTTPException:
        flux = None
    return {"flux": flux}


# ---------------------------------------------------------------- flux de population (Abidjan)
@app.get("/api/flux/dates")
def flux_dates():
    return one("SELECT MIN(date)::date AS min, MAX(date)::date AS max FROM resultats.flux_estimations")


K_ANONYMITY = 50  # seuil de confidentialité FluxVision : aucune cellule < 50 personnes n'est diffusée


METRO_STATIONS = {  # tracé indicatif (config FluxVision)
    "Abobo Nord": (5.4350, -4.0200), "Abobo Centre": (5.4180, -4.0190), "Adjamé Nord": (5.3720, -4.0200),
    "Adjamé Gare": (5.3600, -4.0220), "Plateau": (5.3250, -4.0200), "Treichville": (5.2990, -4.0060),
    "Marcory": (5.2960, -3.9880), "Koumassi": (5.2900, -3.9600), "Port-Bouët": (5.2580, -3.9320),
}


def _flux_day(jour: date) -> pd.DataFrame:
    d = pd.DataFrame(rows("SELECT h3, commune, lat, lon, sim_orange_observees, estim_france, estim_recalibree, presence_reelle, "
                          "masque_confidentialite, residents_presents, navetteurs, visiteurs, transfrontaliers, om_retraits_nb, "
                          "om_paiements_marchands_nb, om_volume_fcfa FROM resultats.flux_estimations WHERE date=:j", j=jour))
    if d.empty:
        raise HTTPException(404, "Aucune donnée pour ce jour")
    raw = 0.6 * d.om_paiements_marchands_nb.rank(pct=True) + 0.4 * d.om_volume_fcfa.rank(pct=True)
    d["indice_activite"] = 100 * raw.rank(pct=True)  # même définition que FluxVision (rang centile, tous hexagones du jour)
    d["part_navetteurs"] = 100 * d.navetteurs / d.presence_reelle
    return d


@app.get("/api/flux/jour")
def flux_jour(jour: date):
    """Écran Fréquentation : KPI, hexagones affichables (seuil de confidentialité appliqué ici), profils par commune."""
    d = _flux_day(jour)
    shown = d[~d.masque_confidentialite.astype(bool)]
    prof = d.groupby("commune")[["residents_presents", "navetteurs", "visiteurs", "transfrontaliers"]].sum()
    prof = prof.div(prof.sum(axis=1), axis=0) * 100
    an = rows("SELECT COUNT(*) AS n FROM resultats.flux_anomalies WHERE date=:j AND alerte", j=jour)[0]["n"]
    cols = ["h3", "commune", "estim_recalibree", "estim_france", "sim_orange_observees", "indice_activite", "part_navetteurs"]
    return {
        "kpi": {"redresse": float(shown.estim_recalibree.sum()), "france": float(d.estim_france.sum()), "redresse_tous": float(d.estim_recalibree.sum()),
                "hex_affiches": int(len(shown)), "hex_masques": int(len(d) - len(shown)), "seuil": K_ANONYMITY, "alertes": int(an)},
        "vmax": {"estim_recalibree": float(d.estim_france.quantile(0.98)), "estim_france": float(d.estim_france.quantile(0.98)),
                 "sim_orange_observees": float(d.sim_orange_observees.quantile(0.98)), "indice_activite": 100.0, "part_navetteurs": 100.0},
        "hexagones": json.loads(shown[cols].round(1).to_json(orient="records")),
        "profils": [{"commune": c, "Résidents": r.residents_presents, "Navetteurs": r.navetteurs, "Visiteurs": r.visiteurs,
                     "Transfrontaliers": r.transfrontaliers} for c, r in prof.round(1).iterrows()],
    }


def _km(lat1, lon1, lat2, lon2):
    import numpy as np
    p = np.pi / 180
    a = np.sin((lat2 - lat1) * p / 2) ** 2 + np.cos(lat1 * p) * np.cos(lat2 * p) * np.sin((lon2 - lon1) * p / 2) ** 2
    return 12742 * np.arcsin(np.sqrt(a))


@app.get("/api/flux/scenario")
def flux_scenario(jour: date = date(2026, 9, 15), uplift: float = Query(0.15, ge=0, le=1), rayon: float = Query(0.8, ge=0.2, le=5)):
    """Scénario « ligne de métro » : hausse de fréquentation décroissante avec la distance aux stations (même formule que FluxVision)."""
    import numpy as np
    d = _flux_day(jour)
    dist = np.stack([_km(la, lo, d.lat.values, d.lon.values) for la, lo in METRO_STATIONS.values()])
    d["dist"] = dist.min(axis=0)
    d["station"] = np.array(list(METRO_STATIONS))[dist.argmin(axis=0)]
    eff = uplift * np.exp(-d.dist / (rayon / 2)) * (d.dist <= 2.5 * rayon)
    d["gain_presence"] = d.estim_recalibree * eff
    d["gain_volume"] = d.om_volume_fcfa * eff * 0.8
    d = d[~d.masque_confidentialite.astype(bool)]
    st = d.groupby("station").agg(gain_presence=("gain_presence", "sum"), gain_volume=("gain_volume", "sum")).sort_values("gain_presence", ascending=False)
    return {
        "kpi": {"gain_presence": float(d.gain_presence.sum()), "gain_volume": float(d.gain_volume.sum()),
                "hex_impactes": int((d.gain_presence / d.estim_recalibree > 0.02).sum())},
        "vmax": float(d.gain_presence.quantile(0.99)) or 1.0,
        "hexagones": json.loads(d[d.gain_presence > 0][["h3", "commune", "gain_presence"]].round(1).to_json(orient="records")),
        "stations": [{"station": k, "gain_presence": v.gain_presence, "gain_volume": v.gain_volume, "lat": METRO_STATIONS[k][0], "lon": METRO_STATIONS[k][1]}
                     for k, v in st.round(0).iterrows()],
    }


ABIDJAN = "ABIDJAN (communes)"


@app.get("/api/flux/localites")
def flux_localites(jour: date, sous_prefecture: str | None = None, type_lieu: str | None = None, q: str | None = None,
                   rayon: float = Query(1.5, ge=0.3, le=5), zone: str = "pays"):
    """Communes d'Abidjan + villes et villages OSM autour d'Abidjan, rattachés à leur sous-préfecture, avec la fréquentation FluxVision de l'hexagone le plus proche
    (dans `rayon` km). Les hexagones masqués (< 50 personnes) ne diffusent aucune valeur."""
    import numpy as np

    d = _flux_day(jour)
    if zone == "abidjan":   # Abidjan et ~33 km autour de l'emprise des hexagones (Dabou, Grand-Bassam, Jacqueville…)
        marge = 0.3
        bb = (float(d.lat.min() - marge), float(d.lat.max() + marge), float(d.lon.min() - marge), float(d.lon.max() + marge))
    else:                   # tout le pays : toutes les villes et villages OSM, les communes d'Abidjan en plus
        bb = (4.0, 11.0, -9.0, -2.0)
    loc = pd.DataFrame(rows("SELECT osm_id, nom, type_lieu, population_osm, latitude AS lat, longitude AS lon, departement, sous_prefecture "
                            "FROM v_om_localites WHERE latitude BETWEEN :a AND :b AND longitude BETWEEN :c AND :e "
                            "AND (CAST(:t AS text) IS NULL OR type_lieu = :t) AND (CAST(:q AS text) IS NULL OR nom ILIKE '%' || :q || '%')",
                            a=bb[0], b=bb[1], c=bb[2], e=bb[3],
                            t=type_lieu, q=q))
    sps = sorted(loc.sous_prefecture.dropna().unique().tolist()) if len(loc) else []
    if len(loc) and sous_prefecture:
        loc = loc[loc.sous_prefecture == sous_prefecture]
    sp = []
    if len(loc):
        la, lo = np.radians(loc.lat.to_numpy())[:, None], np.radians(loc.lon.to_numpy())[:, None]
        ha, ho = np.radians(d.lat.to_numpy())[None, :], np.radians(d.lon.to_numpy())[None, :]
        a = np.sin((ha - la) / 2) ** 2 + np.cos(la) * np.cos(ha) * np.sin((ho - lo) / 2) ** 2
        dist = 2 * 6371 * np.arcsin(np.sqrt(a))
        i = dist.argmin(axis=1)
        loc = loc.assign(dist_km=dist[np.arange(len(loc)), i].round(2), h3=d.h3.to_numpy()[i], commune=d.commune.to_numpy()[i],
                         masque=d.masque_confidentialite.astype(bool).to_numpy()[i], presence=d.estim_recalibree.to_numpy()[i])
        loc["couvert"] = loc.dist_km <= rayon
        loc.loc[~loc.couvert, ["h3", "commune"]] = None
        loc["presence"] = loc.presence.where(loc.couvert & ~loc.masque).round(0)
        for name, g in loc.groupby("sous_prefecture"):
            hx = g[g.couvert].h3.dropna().unique()
            sub = d[d.h3.isin(hx) & ~d.masque_confidentialite.astype(bool)]
            sp.append({"sous_prefecture": name, "n_localites": int(len(g)), "n_couvertes": int(g.couvert.sum()), "n_hexagones": int(len(hx)),
                       "presence": float(sub.estim_recalibree.sum()), "residents": float(sub.residents_presents.sum()), "navetteurs": float(sub.navetteurs.sum()),
                       "visiteurs": float(sub.visiteurs.sum())})
    # Communes d'Abidjan : la zone FluxVision est urbaine, OSM n'y a presque aucun village. Chaque commune de la table de flux est ajoutée
    # comme « lieu » de type commune (position = centre de ses hexagones, fréquentation = somme de ses hexagones non masqués).
    if type_lieu in (None, "", "commune") and sous_prefecture in (None, "", ABIDJAN):
        vis = d[~d.masque_confidentialite.astype(bool)]
        g = d.groupby("commune")
        com = pd.DataFrame({"nom": g.lat.mean().index, "lat": g.lat.mean().to_numpy(), "lon": g.lon.mean().to_numpy()})
        com["presence"] = com.nom.map(vis.groupby("commune").estim_recalibree.sum()).round(0)
        com["masque"] = com.presence.isna()
        com = com[com.nom.str.contains(q, case=False, regex=False)] if q else com
        if len(com):
            com = com.assign(osm_id=None, type_lieu="commune", population_osm=None, sous_prefecture=ABIDJAN, commune=com.nom, dist_km=0.0, couvert=True)
            loc = pd.concat([loc, com], ignore_index=True) if len(loc) else com
            sps = sorted(set(sps) | {ABIDJAN})
            sp.append({"sous_prefecture": ABIDJAN, "n_localites": int(len(com)), "n_couvertes": int(len(com)), "n_hexagones": int(d.h3.nunique()),
                       "presence": float(vis.estim_recalibree.sum()), "residents": float(vis.residents_presents.sum()),
                       "navetteurs": float(vis.navetteurs.sum()), "visiteurs": float(vis.visiteurs.sum())})
    if loc.empty:
        return {"sous_prefectures": sps, "localites": [], "resume": [], "rayon": rayon}
    sp.sort(key=lambda r: -r["presence"])
    cols = ["osm_id", "nom", "type_lieu", "population_osm", "lat", "lon", "sous_prefecture", "commune", "dist_km", "couvert", "masque", "presence"]
    out = loc.sort_values(["couvert", "presence"], ascending=False)[cols]
    return {"sous_prefectures": sps, "rayon": rayon, "resume": sp, "localites": json.loads(out.to_json(orient="records"))}


@app.get("/api/flux/communes")
def flux_communes(jour: date):
    return rows("SELECT commune, SUM(estim_recalibree) AS presence_estimee, SUM(residents_presents) AS residents, SUM(navetteurs) AS navetteurs, "
                "SUM(visiteurs) AS visiteurs, SUM(transfrontaliers) AS transfrontaliers, SUM(om_volume_fcfa) AS volume_om_fcfa, "
                "AVG(lat) AS lat, AVG(lon) AS lon FROM resultats.flux_estimations WHERE date=:j GROUP BY commune ORDER BY presence_estimee DESC", j=jour)


@app.get("/api/flux/serie")
def flux_serie(commune: str):
    return rows("SELECT date, SUM(estim_recalibree) AS presence_estimee, SUM(presence_reelle) AS presence_reelle "
                "FROM resultats.flux_estimations WHERE commune=:c GROUP BY date ORDER BY date", c=commune)


@app.get("/api/flux/previsions")
def flux_previsions(commune: str, depuis: date = date(2026, 6, 1)):
    return rows("SELECT date, SUM(estim_recalibree) AS observe, SUM(prev) AS prevu, SUM(\"prev_naif_J14\") AS naif "
                "FROM resultats.flux_previsions WHERE commune=:c AND date >= :d GROUP BY date ORDER BY date", c=commune, d=depuis)


@app.get("/api/flux/anomalies")
def flux_anomalies(commune: str | None = None):
    """Scores z de toutes les commune-jours dont |z| >= 2 (le seuil d'alerte est choisi dans l'interface)."""
    return rows("SELECT date, commune, anomalie, presence, prev, z, alerte, ecart_pct FROM resultats.flux_anomalies "
                "WHERE ABS(z) >= 2 AND (CAST(:c AS text) IS NULL OR commune = :c) ORDER BY date", c=commune)


@app.get("/api/flux/iae")
def flux_iae():
    return rows('SELECT mois, commune, presence, paiements, volume, paiements_pour_1000, "IAE" AS iae FROM resultats.flux_indice_activite ORDER BY mois, commune')


@app.get("/api/flux/redressement")
def flux_redressement():
    return {"metrics": json.loads(one("SELECT contenu FROM resultats.flux_metrics")["contenu"]),
            "communes": rows("SELECT * FROM resultats.flux_redressement_commune ORDER BY commune")}


@app.get("/api/flux/maxit")
def flux_maxit(commune: str):
    """Données de la maquette mobile : IAE du dernier mois et fréquentation prévue sur les 7 derniers jours de prévision."""
    iae = rows('SELECT mois, "IAE" AS iae FROM resultats.flux_indice_activite WHERE commune=:c ORDER BY mois', c=commune)
    prev = rows("SELECT date, SUM(prev) AS prevu FROM resultats.flux_previsions WHERE commune=:c GROUP BY date ORDER BY date DESC LIMIT 7", c=commune)
    return {"iae_now": iae[-1]["iae"] if iae else None, "iae_prev": iae[-2]["iae"] if len(iae) > 1 else None, "prochains": prev[::-1]}


@app.get("/api/flux/metrics")
def flux_metrics():
    return json.loads(one("SELECT contenu FROM resultats.flux_metrics")["contenu"])


# ---------------------------------------------------------------- domaine 4 : économie locale, collectivité, validation
from .economie import ROUTES as _ROUTES_ECONOMIE  # noqa: E402

for _chemin, _f in _ROUTES_ECONOMIE:
    app.add_api_route(_chemin, _f, methods=["GET"])


# ---------------------------------------------------------------- IPET et fréquentation par carreau
from .zones import ROUTES as _ROUTES_ZONES  # noqa: E402

for _chemin, _f in _ROUTES_ZONES:
    app.add_api_route(_chemin, _f, methods=["GET"])


# ---------------------------------------------------------------- interface
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = (DIST / path).resolve()
        if path and DIST in f.parents and f.is_file():
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
