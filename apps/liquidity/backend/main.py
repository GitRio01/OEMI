"""API OEMI Liquidité Orange Money (FastAPI, lecture seule) : sert les données de la base Neon à l'interface React.

Lancement (depuis la racine de ce dossier, environnement virtuel actif) :
    uvicorn backend.main:app --port 8010
L'interface (frontend/dist) est servie sur http://localhost:8010 ; la documentation de l'API est sur /docs.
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
app = FastAPI(title="OEMI — Liquidité Orange Money", version="1.0")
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
    """Chiffres clés de la liquidité Orange Money : base source simulée et résultats des modèles publiés."""
    def safe(sql):
        try:
            return one(sql)
        except HTTPException:
            return None
    return {
        "zones": safe("SELECT COUNT(*) AS n, COUNT(*) FILTER (WHERE mode_usage='URBAN') AS urbaines, "
                      "COUNT(*) FILTER (WHERE mode_usage='RURAL') AS rurales FROM zones_geographiques WHERE mode_usage IS NOT NULL"),
        "points_simules": safe("SELECT COUNT(*) AS n, COUNT(DISTINCT zone) AS zones FROM sim_y1_points"),
        "transactions_simulees": safe("SELECT COUNT(*) AS n, MIN(date) AS debut, MAX(date) AS fin, "
                                      "ROUND(100.0*AVG(rupture),1) AS taux_rupture_pct FROM sim_y1_transactions_daily"),
        "resultats": {
            "itl_lignes": (safe("SELECT COUNT(*) AS n FROM resultats.liquidity_urban_predictions") or {}).get("n"),
            "ips_lignes": (safe("SELECT COUNT(*) AS n FROM resultats.liquidity_rural_scores") or {}).get("n"),
        },
    }


# ---------------------------------------------------------------- liquidité Orange Money (ITL urbain · IPS rural)
@app.get("/api/rural/hierarchie")
def hierarchie():
    """Départements et sous-préfectures (RGPH 2021) avec le nombre de localités OSM rattachées : alimente les filtres en cascade."""
    return rows("SELECT zone_code, departement, sous_prefecture, population_total, n_localites, n_villes, n_villages, n_hameaux "
                "FROM v_om_localites_par_sous_prefecture ORDER BY departement, sous_prefecture")


@app.get("/api/rural/localites")
def localites(departement: str | None = None, sous_prefecture: str | None = None, type_lieu: str | None = None, q: str | None = None,
              limit: int = Query(3000, le=20000)):
    """Villes, villages et hameaux (OpenStreetMap) d'une sous-préfecture ou d'un département."""
    return rows("SELECT osm_id, nom, type_lieu, population_osm, latitude AS lat, longitude AS lon, departement, sous_prefecture, "
                "sous_prefecture_chef_lieu FROM v_om_localites WHERE (CAST(:d AS text) IS NULL OR departement = :d) "
                "AND (CAST(:s AS text) IS NULL OR sous_prefecture = :s) AND (CAST(:t AS text) IS NULL OR type_lieu = :t) "
                "AND (CAST(:q AS text) IS NULL OR nom ILIKE '%' || :q || '%') ORDER BY population_osm DESC NULLS LAST, nom LIMIT :l",
                d=departement, s=sous_prefecture, t=type_lieu, q=q, l=limit)


FAM = ['effet_Jour de paie', 'effet_Fêtes et jours fériés', 'effet_Jour de marché', 'effet_Jour de la semaine',
       'effet_Flux de population prévu', 'effet_Historique du point', 'effet_Profil du point']


@app.get("/api/liquidity/urban/dates")
def urban_dates():
    return one('SELECT MIN(date)::date AS min, MAX(date)::date AS max, MAX(horizon) AS horizon_max, '
               'COUNT(DISTINCT point_id) AS points FROM resultats.liquidity_urban_predictions')


@app.get("/api/liquidity/urban/ranking")
def urban_ranking(jour: date, horizon: int = Query(1, ge=1, le=7), limit: int = Query(50, le=500)):
    return rows('SELECT point_id, commune, type, lat, lon, "ITL" AS itl, prev_cash_out, fonds_caisse_fcfa, besoin_complement_fcfa, '
                'excedent_fcfa, taux_rupture28, cash_out_fcfa, rupture FROM resultats.liquidity_urban_predictions '
                'WHERE date = :j AND horizon = :h ORDER BY "ITL" DESC LIMIT :l', j=jour, h=horizon, l=limit)


@app.get("/api/liquidity/urban/point/{point_id}")
def urban_point(point_id: str, horizon: int = Query(1, ge=1, le=7), debut: date | None = None, fin: date | None = None):
    serie = rows('SELECT date, "ITL" AS itl, prev_cash_out, cash_out_fcfa, fonds_caisse_fcfa, rupture FROM resultats.liquidity_urban_predictions '
                 'WHERE point_id=:p AND horizon=:h AND (CAST(:d AS date) IS NULL OR date>=:d) AND (CAST(:f AS date) IS NULL OR date<=:f) ORDER BY date',
                 p=point_id, h=horizon, d=debut, f=fin)
    if not serie:
        raise HTTPException(404, "Point inconnu ou sans prévision sur cette période")
    return {"point_id": point_id, "serie": serie}


@app.get("/api/liquidity/urban/explication")
def urban_explication(point_id: str, jour: date, horizon: int = Query(1, ge=1, le=7)):
    cols = ", ".join(f'"{c}"' for c in FAM)
    r = one(f'SELECT {cols} FROM resultats.liquidity_urban_predictions WHERE point_id=:p AND date=:j AND horizon=:h', p=point_id, j=jour, h=horizon)
    return [{"famille": k.removeprefix("effet_"), "effet": v} for k, v in r.items()]


@app.get("/api/liquidity/urban/communes")
def urban_communes(jour: date, horizon: int = Query(1, ge=1, le=7)):
    return rows('SELECT commune, COUNT(*) AS points, ROUND(AVG("ITL")::numeric,3) AS itl_moyen, COUNT(*) FILTER (WHERE "ITL">=0.5) AS alertes, '
                'SUM(besoin_complement_fcfa) AS besoin_total FROM resultats.liquidity_urban_predictions WHERE date=:j AND horizon=:h '
                'GROUP BY commune ORDER BY itl_moyen DESC', j=jour, h=horizon)


def _urban_day(jour: date, horizon: int) -> pd.DataFrame:
    d = pd.DataFrame(rows('SELECT point_id, commune, type, lat, lon, cash_out_fcfa, fonds_caisse_fcfa, cashin_ref, rupture, prev_cash_out, rmean28, '
                          '"ITL" AS itl, "ITL_naive" AS itl_naive, besoin_complement_fcfa, excedent_fcfa, taux_rupture28 '
                          'FROM resultats.liquidity_urban_predictions WHERE date=:j AND horizon=:h', j=jour, h=horizon))
    if d.empty:
        raise HTTPException(404, "Aucune prévision pour cette date et cet horizon")
    return d


@app.get("/api/liquidity/urban/jour")
def urban_jour(jour: date, horizon: int = Query(1, ge=1, le=7)):
    """Tous les points d'une journée avec leurs facteurs : le filtrage (communes, seuil) se fait dans l'interface."""
    cols = ", ".join(f'"{c}"' for c in FAM)
    r = rows('SELECT point_id, commune, type, lat, lon, cash_out_fcfa, fonds_caisse_fcfa, cashin_ref, rupture, prev_cash_out, rmean28, "ITL" AS itl, '
             '"ITL_naive" AS itl_naive, besoin_complement_fcfa, excedent_fcfa, taux_rupture28, periode_paie, veille_fete, prochaine_fete, ' + cols +
             ' FROM resultats.liquidity_urban_predictions WHERE date=:j AND horizon=:h ORDER BY "ITL" DESC', j=jour, h=horizon)
    if not r:
        raise HTTPException(404, "Aucune prévision pour cette date et cet horizon")
    return {"contexte": {"periode_paie": bool(r[0]["periode_paie"]), "veille_fete": bool(r[0]["veille_fete"]), "prochaine_fete": r[0]["prochaine_fete"]},
            "familles": FAM, "points": r}


@app.get("/api/liquidity/urban/reequilibrage")
def urban_reequilibrage(jour: date, horizon: int = Query(1, ge=1, le=7), km: float = Query(3.0, ge=0.5, le=10), seuil: float = Query(0.5, ge=0.05, le=0.95)):
    """Appariement glouton : points en tension <- points voisins excédentaires (algorithme du dashboard Streamlit)."""
    import numpy as np
    day = _urban_day(jour, horizon)
    need = day[(day.itl >= seuil) & (day.besoin_complement_fcfa > 0)].sort_values("itl", ascending=False)
    give = day[(day.itl < 0.15) & (day.excedent_fcfa > 0)].copy()
    stock = give.set_index("point_id").excedent_fcfa.to_dict()
    out = []
    for r in need.itertuples():
        done = False
        if not give.empty:
            dist = _km(r.lat, r.lon, give.lat.values, give.lon.values)
            for j in np.argsort(dist):
                if dist[j] > km:
                    break
                pid = give.point_id.iloc[j]
                if stock[pid] <= 0:
                    continue
                amount = min(stock[pid], r.besoin_complement_fcfa)
                stock[pid] -= amount
                out.append({"point_en_tension": r.point_id, "commune": r.commune, "itl": r.itl, "point_donneur": pid,
                            "distance_km": round(float(dist[j]), 2), "montant_fcfa": round(amount, -4)})
                done = True
                break
        if not done:
            out.append({"point_en_tension": r.point_id, "commune": r.commune, "itl": r.itl, "point_donneur": "Super-distributeur / banque",
                        "distance_km": None, "montant_fcfa": round(r.besoin_complement_fcfa, -4)})
    return out


@app.get("/api/liquidity/urban/zones-sous-desservies")
def urban_zones(jour: date, horizon: int = Query(1, ge=1, le=7)):
    """Cellules d'environ 1,3 km où la tension et la demande par point sont les plus élevées."""
    d = _urban_day(jour, horizon)
    cell = 0.012
    d["cell_lat"] = (d.lat / cell).round() * cell
    d["cell_lon"] = (d.lon / cell).round() * cell
    z = d.groupby(["cell_lat", "cell_lon"]).agg(commune=("commune", lambda s: s.mode().iat[0]), nb_points=("point_id", "size"),
                                                 demande_prevue_fcfa=("prev_cash_out", "sum"), itl_moyen=("itl", "mean")).reset_index()
    z["demande_par_point"] = z.demande_prevue_fcfa / z.nb_points
    z["score_ouverture"] = 100 * (z.itl_moyen.rank(pct=True) * 0.6 + z.demande_par_point.rank(pct=True) * 0.4)
    z = z.sort_values("score_ouverture", ascending=False).head(10)
    return json.loads(z.rename(columns={"cell_lat": "lat", "cell_lon": "lon"}).round(4).to_json(orient="records"))


@app.get("/api/liquidity/rural/semaines")
def rural_semaines():
    return [r["semaine"] for r in rows("SELECT DISTINCT semaine FROM resultats.liquidity_rural_scores ORDER BY 1")]


@app.get("/api/liquidity/rural/ranking")
def rural_ranking(semaine: str):
    return rows('SELECT localite, zone, filiere, lat, lon, "IPS" AS ips, score_priorite, besoin_liquidite_fcfa, prev_besoin, prev_bas, prev_haut, '
                'completude, n_calendrier, n_flux_saisonniers, n_revenus_attendus, n_cooperatives, n_accessibilite '
                'FROM resultats.liquidity_rural_scores WHERE semaine = CAST(:s AS timestamp) ORDER BY score_priorite DESC', s=semaine)


@app.get("/api/liquidity/rural/tout")
def rural_tout():
    """Toutes les localités et semaines (environ 2 700 lignes) : l'IPS est recalculé dans l'interface selon les pondérations choisies."""
    return rows('SELECT semaine, localite, zone, filiere, lat, lon, besoin_liquidite_fcfa, prev_besoin, prev_bas, prev_haut, completude, '
                'n_calendrier, n_flux_saisonniers, n_revenus_attendus, n_cooperatives, n_accessibilite FROM resultats.liquidity_rural_scores ORDER BY semaine, localite')


@app.get("/api/liquidity/rural/rattachement")
def rural_rattachement():
    """Sous-préfecture de chaque localité scorée : par le nom (RGPH) sinon par la localité OSM la plus proche (≤ 10 km)."""
    return rows("""
        WITH l AS (SELECT DISTINCT localite, lat, lon FROM resultats.liquidity_rural_scores)
        SELECT l.localite,
               COALESCE(n.departement, o.departement) AS departement, COALESCE(n.sous_prefecture, o.sous_prefecture) AS sous_prefecture,
               CASE WHEN n.sous_prefecture IS NOT NULL THEN 'nom (RGPH)' WHEN o.sous_prefecture IS NOT NULL THEN 'localité OSM la plus proche' END AS methode,
               CASE WHEN n.sous_prefecture IS NULL THEN ROUND(o.dist_km::numeric, 1) END AS dist_km
        FROM l
        LEFT JOIN LATERAL (SELECT departement, sous_prefecture FROM rgph_population_2021 r WHERE lower(r.sous_prefecture) = lower(l.localite)
                           ORDER BY population_total DESC NULLS LAST LIMIT 1) n ON true
        LEFT JOIN LATERAL (SELECT * FROM (SELECT departement, sous_prefecture,
                                  ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(l.lon, l.lat), 4326)::geography) / 1000 AS dist_km
                           FROM localites_osm ORDER BY geom <-> ST_SetSRID(ST_MakePoint(l.lon, l.lat), 4326) LIMIT 1) z WHERE z.dist_km <= 10) o ON true
        ORDER BY l.localite""")


@app.get("/api/liquidity/rural/localite/{nom}")
def rural_localite(nom: str):
    return rows('SELECT semaine, "IPS" AS ips, besoin_liquidite_fcfa, prev_besoin, prev_bas, prev_haut FROM resultats.liquidity_rural_scores '
                'WHERE localite=:n ORDER BY semaine', n=nom)


@app.get("/api/liquidity/metrics")
def liquidity_metrics():
    return json.loads(one('SELECT contenu FROM resultats.liquidity_metrics')["contenu"])


def _km(lat1, lon1, lat2, lon2):
    import numpy as np
    p = np.pi / 180
    a = np.sin((lat2 - lat1) * p / 2) ** 2 + np.cos(lat1 * p) * np.cos(lat2 * p) * np.sin((lon2 - lon1) * p / 2) ** 2
    return 12742 * np.arcsin(np.sqrt(a))


# ---------------------------------------------------------------- priorité, IPS par zone et recommandations (modèle de Yeo = référence)
# Tables chargées par src/load_yeo_resultats.py. Toutes les lignes sont SYNTHETIC : positions fictives, transactions simulées.
@app.get("/api/liquidity/priorite/dates")
def prio_dates():
    """Période couverte, horizons, zones et nombre de points du modèle."""
    r = one("SELECT MIN(date)::date AS min, MAX(date)::date AS max, COUNT(DISTINCT point_id) AS points, MAX(status) AS statut, "
            "MAX(data_version) AS version FROM resultats.liquidity_priorite")
    r["horizons"] = [x["h"] for x in rows("SELECT DISTINCT horizon_days AS h FROM resultats.liquidity_priorite ORDER BY 1")]
    r["zones"] = [x["z"] for x in rows("SELECT DISTINCT zone AS z FROM resultats.liquidity_priorite ORDER BY 1")]
    return r


@app.get("/api/liquidity/priorite/classement")
def prio_classement(jour: date, horizon: int = Query(1, ge=1, le=7), zone: str | None = None, limit: int = Query(200, le=500)):
    """Points classés par priorité pour une date et un horizon (ITL 60 % · IPS 20 % · exposition 20 %)."""
    r = rows("SELECT point_id, zone, mode, point_type, commune, lat, lon, p_rupture, itl_pct, score_itl, score_ips, score_exp, "
             "volume_habituel_fcfa_j, priority_score, priority_rank, priority_level, itl_level, alert_itl, completude, composition_score, "
             "facteurs_itl_hausse, facteurs_itl_baisse, donnees_manquantes, observed_rupture, unmet_volume_fcfa, positions "
             "FROM resultats.liquidity_priorite WHERE date = :j AND horizon_days = :h AND (CAST(:z AS text) IS NULL OR zone = :z) "
             "ORDER BY priority_rank LIMIT :l", j=jour, h=horizon, z=zone, l=limit)
    if not r:
        raise HTTPException(404, "Aucune priorité pour cette date et cet horizon")
    return r


@app.get("/api/liquidity/priorite/point/{point_id}")
def prio_point(point_id: str, horizon: int = Query(1, ge=1, le=7)):
    """Évolution de la probabilité de rupture et de la priorité d'un point, avec la rupture réellement observée (jeu simulé)."""
    s = rows("SELECT date, p_rupture, priority_score, priority_rank, itl_level, observed_rupture FROM resultats.liquidity_priorite "
             "WHERE point_id = :p AND horizon_days = :h ORDER BY date", p=point_id, h=horizon)
    if not s:
        raise HTTPException(404, "Point inconnu ou sans prévision sur cet horizon")
    return {"point_id": point_id, "serie": s}


@app.get("/api/liquidity/priorite/facteurs")
def prio_facteurs(point_id: str, jour: date, horizon: int = Query(1, ge=1, le=7)):
    """Facteurs qui font monter ou baisser la probabilité de rupture (contributions TreeSHAP, en points de probabilité)."""
    return rows("SELECT sens, rang, libelle, valeur, effet_points_proba FROM resultats.liquidity_itl_facteurs "
                "WHERE point_id = :p AND date = :j AND horizon_days = :h ORDER BY sens, rang", p=point_id, j=jour, h=horizon)


@app.get("/api/liquidity/priorite/recommandations")
def prio_recommandations(jour: date, horizon: int = Query(1, ge=1, le=7)):
    """Rééquilibrages proposés : receveur en risque, donneur voisin excédentaire, montant, distance et commission indicative."""
    return rows("SELECT action, kind, zone, mode, recipient, recipient_p, recipient_rank, donor, donor_p, donor_ips, distance_km, amount_fcfa, "
                "need_fcfa, volume_evite_fcfa, commission_min_fcfa, commission_max_fcfa, justification, reserves, origine "
                "FROM resultats.liquidity_recommandations WHERE date = :j AND horizon_days = :h ORDER BY recipient_rank, donor", j=jour, h=horizon)


@app.get("/api/liquidity/priorite/recommandations/dates")
def prio_reco_dates():
    return rows("SELECT date::date AS date, COUNT(*) AS n, MAX(origine) AS origine FROM resultats.liquidity_recommandations GROUP BY date ORDER BY date DESC")


@app.get("/api/liquidity/ips-zones")
def ips_zones():
    """IPS hebdomadaire des zones rurales (Korhogo, San-Pédro, Soubré) avec les critères disponibles et ceux qui manquent."""
    return rows('SELECT zone, week_start::date AS semaine, ips, niveau, completude, raw_C1, score_C1, raw_C2, score_C2, facteurs_favorables, '
                'facteurs_defavorables, donnees_manquantes FROM resultats.liquidity_ips_zones ORDER BY zone, week_start')


@app.get("/api/liquidity/modele")
def modele():
    """Versions, poids, paramètres et fiches de scoring et de recommandation."""
    return {r["nom"]: r["contenu"] for r in rows("SELECT nom, contenu FROM resultats.liquidity_modele_meta")}


# ---------------------------------------------------------------- interface
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = (DIST / path).resolve()
        if path and DIST in f.parents and f.is_file():
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
