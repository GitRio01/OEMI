"""ETL OEMI Membre 1 : normalise, contrôle (qualité), charge dans PostgreSQL/PostGIS et trace l'exécution.

Ordre : schéma -> zones (ANStat) -> population (ANStat) -> limites (geoBoundaries) -> OSM -> équipements
publics -> enquêtes terrain -> Orange (si autorisé) -> synthétique -> contrôles qualité -> rapport.

Principes : le brut n'est jamais modifié ; chaque rejet est exporté dans data/rejected/ avec sa raison ;
une famille dont le fichier est absent est SIGNALÉE (« non fournie »), jamais remplacée par des valeurs
inventées. Les valeurs synthétiques sont chargées avec data_status='SYNTHETIC'.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import uuid
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError

from oemi_common import (PROC, RAW, REF, REJ, ROOT, db_engine, log, norm_name, osm_category, pilot_communes,
                         sha256_file, upsert_source, utcnow)
from sql_utils import run_sql_file

DATA_STALE_YEARS = 3  # fraîcheur : une source de plus de N ans est signalée (WARNING)


class Run:
    def __init__(self):
        self.id = uuid.uuid4().hex[:12]
        self.checks: list[dict] = []
        self.loaded = self.rejected = 0

    def check(self, dataset, name, checked, failed, status=None, details=""):
        status = status or ("PASS" if not failed else "WARNING")
        self.checks.append(dict(dataset=dataset, check=name, checked=int(checked), failed=int(failed),
                                status=status, details=details))


def clean(v):
    """NaN / NA / NaT pandas -> None (sinon PostgreSQL stocke 'NaN' dans les colonnes NUMERIC)."""
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


def clean_row(r: dict) -> dict:
    return {k: clean(v) for k, v in r.items()}


def point_wkt(lat, lon):
    return f"POINT({lon} {lat})" if lat is not None and lon is not None else None


def valid_wkt(w) -> bool:
    if w is None or (isinstance(w, float) and pd.isna(w)) or str(w).strip() == "":
        return True  # absence de géométrie = autorisée (le point lat/lon sert alors)
    from shapely import wkt as _wkt
    try:
        return _wkt.loads(str(w)).is_valid
    except Exception:
        return False


GEOM_SQL = ("CASE WHEN CAST(:geom_final AS text) IS NULL THEN NULL "
            "ELSE ST_SetSRID(ST_GeomFromText(CAST(:geom_final AS text)),4326) END")


def set_zone_geometry(conn, zone_code: str, geojson: str, origin: str, only_if_null: bool = False) -> int:
    """Écrit la géométrie d'une zone (GeoJSON -> PostGIS, SRID 4326, rendue valide) + centroïde interne."""
    res = conn.execute(text(
        """UPDATE zones_geographiques z SET geom=g.gm, geom_wkt=ST_AsText(g.gm), geom_source=:o,
                  latitude=ROUND(ST_Y(ST_PointOnSurface(g.gm))::numeric,7),
                  longitude=ROUND(ST_X(ST_PointOnSurface(g.gm))::numeric,7)
           FROM (SELECT ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(CAST(:gj AS text)),4326)) AS gm) g
           WHERE z.zone_code=:z""" + (" AND z.geom IS NULL" if only_if_null else "")),
        {"gj": geojson, "z": zone_code, "o": origin})
    return res.rowcount


def save_reject(df: pd.DataFrame, name: str, run_id: str):
    if df is not None and len(df):
        df.to_csv(REJ / f"{name}_rejected_{run_id}.csv", index=False, encoding="utf-8-sig")


# ---------------------------------------------------------------- ANStat : zones + population
def load_anstat(conn, run: Run):
    pop_path = PROC / "anstat_rgph2021_abidjan.csv"
    zones_path = REF / "zones_abidjan.csv"
    tot_path = PROC / "anstat_rgph2021_abidjan_totaux.csv"
    if not (pop_path.exists() and zones_path.exists()):
        run.check("anstat_rgph", "fichier_present", 1, 1, "FAIL", "Lancer src/extract_anstat.py")
        return
    meta = json.loads((PROC / "anstat_extraction_meta.json").read_text(encoding="utf-8"))
    sid = upsert_source(
        conn, "ANSTAT_RGPH", "ANStat / RGPH 2021 — résultats globaux (district d'Abidjan)",
        "ANStat (ex-INS) / ministère du Plan et du Développement", "OFFICIAL_STATISTICS",
        "Publication officielle ; réutilisation avec mention de la source (à confirmer avec l'ANStat)",
        meta["pdf_url"], "RGPH2021-resultats-globaux-22/07/2022", "commune / sous-préfecture",
        "2021-12-14", meta.get("pdf_sha256"), "ACTIVE", f"Origine de l'extraction : {meta['origin']}")
    zones = pd.read_csv(zones_path, encoding="utf-8-sig")
    pilots = pilot_communes()
    for z in zones.to_dict("records"):
        conn.execute(text(
            """INSERT INTO zones_geographiques(zone_code,zone_name,zone_level,commune,departement,district,is_pilot,source_id)
               VALUES(:zone_code,:zone_name,:zone_level,:commune,:departement,:district,:p,:sid)
               ON CONFLICT (zone_code) DO UPDATE SET zone_name=EXCLUDED.zone_name, zone_level=EXCLUDED.zone_level,
                 commune=EXCLUDED.commune, departement=EXCLUDED.departement, district=EXCLUDED.district,
                 is_pilot=EXCLUDED.is_pilot, source_id=EXCLUDED.source_id"""),
            {**z, "p": bool(norm_name(z["commune"]) in pilots), "sid": sid})
    pops = pd.read_csv(pop_path, encoding="utf-8-sig")
    for r in pops.to_dict("records"):
        demo = {"hommes": int(r["population_male"]), "femmes": int(r["population_female"]),
                "rapport_masculinite": int(r["masculinity_ratio"]), "taille_moyenne_menage": float(r["avg_household_size"]),
                "page_pdf": int(r["source_page"])}
        conn.execute(text(
            """INSERT INTO population_territoriale(zone_code,year_ref,population_total,population_male,population_female,
                 masculinity_ratio,households,avg_household_size,demographic_json,source_id,dataset_version,loaded_at)
               VALUES(:zone_code,:year_ref,:population_total,:population_male,:population_female,:masculinity_ratio,
                 :households,:avg_household_size,:dj,:sid,'RGPH2021',:ts)
               ON CONFLICT (zone_code, year_ref) DO UPDATE SET population_total=EXCLUDED.population_total,
                 population_male=EXCLUDED.population_male, population_female=EXCLUDED.population_female,
                 masculinity_ratio=EXCLUDED.masculinity_ratio, households=EXCLUDED.households,
                 avg_household_size=EXCLUDED.avg_household_size, demographic_json=EXCLUDED.demographic_json,
                 source_id=EXCLUDED.source_id, loaded_at=EXCLUDED.loaded_at"""),
            {**r, "dj": json.dumps(demo, ensure_ascii=False), "sid": sid, "ts": utcnow()})
    run.loaded += len(pops) + len(zones)

    # --- contrôles qualité sur données réelles
    n = len(pops)
    run.check("anstat_rgph", "unites_attendues_14", 14, abs(14 - n))
    bad_sum = pops[(pops.population_male + pops.population_female - pops.population_total).abs() > 2]
    run.check("anstat_rgph", "hommes+femmes=total (tolérance 2)", n, len(bad_sum))
    off = pops[(pops.population_male + pops.population_female) != pops.population_total]
    run.check("anstat_rgph", "hommes+femmes=total exact", n, len(off), "WARNING" if len(off) else "PASS",
              "Écarts de 1 unité dans le tableau officiel : " + ", ".join(off.zone_code) if len(off) else "")
    calc = (100 * pops.population_male / pops.population_female).round()
    bad_ratio = pops[(calc - pops.masculinity_ratio).abs() > 1]
    run.check("anstat_rgph", "rapport_masculinite_recalcule (±1)", n, len(bad_ratio), details=
              "Confirme l'ordre des colonnes (1re = femmes, 2e = hommes)")
    ratio_hh = pops.population_total / pops.households
    bad_hh = pops[(ratio_hh - pops.avg_household_size) < -0.06]
    run.check("anstat_rgph", "taille_moyenne<=population/ménages", n, len(bad_hh))
    if tot_path.exists():
        tot = pd.read_csv(tot_path, encoding="utf-8-sig").set_index("total_key")
        communes = pops[~pops.zone_code.isin([z for z in zones[zones.zone_level != "COMMUNE"].zone_code])]
        sp = pops[pops.zone_code.isin(zones[zones.zone_level == "SOUS_PREFECTURE"].zone_code)]
        for label, sub, key in [("Total-Ville (10 communes)", communes, "TOTAL_VILLE"),
                                ("Total sous-préfectures", sp, "TOTAL_SP"),
                                ("District (14 unités)", pops, "TOTAL_DISTRICT")]:
            if key not in tot.index:
                continue
            for col in ("population_total", "households"):
                gap = int(sub[col].sum() - tot.loc[key, col])
                st = "PASS" if gap == 0 else ("WARNING" if abs(gap) <= 2 else "FAIL")
                run.check("anstat_rgph", f"somme {col} = {label}", len(sub), 0 if st == "PASS" else abs(gap), st,
                          f"somme={int(sub[col].sum())} publié={int(tot.loc[key, col])} écart={gap}")
    stale = utcnow().year - 2021 > DATA_STALE_YEARS
    run.check("anstat_rgph", "fraîcheur (millésime 2021)", 1, 1 if stale else 0, "WARNING" if stale else "PASS",
              "Recensement 2021 : population à date de dénombrement (14/12/2021) ; à actualiser par projection si "
              "l'ANStat publie des estimations plus récentes. Ne pas présenter comme population actuelle.")


# ---------------------------------------------------------------- limites géographiques (geoBoundaries)
def load_boundaries(conn, run: Run):
    files = sorted((RAW / "geoboundaries").glob("geoBoundaries-CIV-ADM*_simplified.geojson"))
    if not files:
        run.check("geoboundaries", "fichier_fourni", 0, 0, "WARNING",
                  "Non fournie : lancer harvest_open_portals.py --download-boundaries "
                  "(sinon les limites seront prises dans OSM/Nominatim lors de l'extraction OSM)")
        return
    zones = {norm_name(r[0]): r[1] for r in conn.execute(text("SELECT commune, zone_code FROM zones_geographiques"))}
    matched = set()
    sid = None
    for f in files:
        gj = json.loads(f.read_text(encoding="utf-8"))
        if sid is None:
            sid = upsert_source(conn, "GEOBOUNDARIES", "geoBoundaries CIV (limites administratives)", "geoBoundaries / William & Mary geoLab",
                                "OPEN_DATA", "Licence ouverte indiquée dans les métadonnées de chaque version (vérifier)",
                                "https://www.geoboundaries.org/", f.name, "ADM1-ADM3", None, sha256_file(f))
        for feat in gj.get("features", []):
            name = norm_name(feat["properties"].get("shapeName", ""))
            if name in zones and feat.get("geometry"):
                set_zone_geometry(conn, zones[name], json.dumps(feat["geometry"]), "GEOBOUNDARIES")
                matched.add(name)
    run.check("geoboundaries", "zones_rapprochées_par_nom", len(zones), len(zones) - len(matched),
              "PASS" if len(matched) >= len(zones) else "WARNING",
              f"{len(matched)}/{len(zones)} zones avec géométrie ; rapprochement par nom normalisé ; les autres "
              "sont complétées par la limite OSM si l'extraction OSM a été faite.")


# ---------------------------------------------------------------- OSM
def load_osm(conn, run: Run):
    files = sorted((RAW / "osm").glob("osm_CI-ABJ-*.json"))
    if not files:
        run.check("osm", "fichier_fourni", 0, 0, "WARNING",
                  "Non fournie : lancer src/extract_osm.py (accès Overpass requis)")
        return
    latest: dict[str, Path] = {}
    for f in files:  # dernier fichier par zone (le nom contient l'horodatage)
        latest[f.name.split("_")[1]] = f
    sid = None
    for zone_code, f in latest.items():
        payload = json.loads(f.read_text(encoding="utf-8"))
        if sid is None:
            sid = upsert_source(conn, "OSM", "OpenStreetMap (Overpass)", "Contributeurs OpenStreetMap", "OPEN_DATA",
                                "ODbL — attribution obligatoire", "https://www.openstreetmap.org/copyright",
                                payload.get("retrieved_at", ""), "objets ponctuels/voies", payload.get("retrieved_at"),
                                sha256_file(f))
        bg = payload.get("boundary_geojson")
        if bg and bg.get("type") in ("Polygon", "MultiPolygon"):
            set_zone_geometry(conn, zone_code, json.dumps(bg), "OSM_NOMINATIM", only_if_null=True)
        good, bad = [], []
        for el in payload.get("elements", []):
            tags = el.get("tags", {})
            c = el.get("center", {})
            lat, lon = el.get("lat", c.get("lat")), el.get("lon", c.get("lon"))
            if lat is None or lon is None or not (-90 <= float(lat) <= 90 and -180 <= float(lon) <= 180):
                bad.append({"osm_id": el.get("id"), "reason": "coordonnées absentes ou hors plage"})
                continue
            good.append(dict(osm_id=int(el["id"]), osm_type=el.get("type", "unknown"), name=tags.get("name"),
                             category=osm_category(tags), amenity=tags.get("amenity"), shop=tags.get("shop"),
                             highway=tags.get("highway"), latitude=float(lat), longitude=float(lon),
                             zone_code=zone_code, query_place=payload.get("query_place"),
                             tags_json=json.dumps(tags, ensure_ascii=False), sid=sid, ts=utcnow()))
        # doublons internes (nœud/voie présents dans plusieurs requêtes)
        df = pd.DataFrame(good).drop_duplicates(["osm_id", "osm_type"]) if good else pd.DataFrame()
        dups = len(good) - len(df)
        if len(df):
            conn.execute(text(
                """INSERT INTO lieux_osm(osm_id,osm_type,name,category,amenity,shop,highway,latitude,longitude,zone_code,
                     query_place,tags_json,geom,source_id,collected_at)
                   VALUES(:osm_id,:osm_type,:name,:category,:amenity,:shop,:highway,:latitude,:longitude,:zone_code,
                     :query_place,:tags_json,ST_SetSRID(ST_MakePoint(:longitude,:latitude),4326),:sid,:ts)
                   ON CONFLICT (osm_id, osm_type) DO UPDATE SET name=EXCLUDED.name, category=EXCLUDED.category,
                     amenity=EXCLUDED.amenity, shop=EXCLUDED.shop, highway=EXCLUDED.highway,
                     latitude=EXCLUDED.latitude, longitude=EXCLUDED.longitude, zone_code=EXCLUDED.zone_code,
                     tags_json=EXCLUDED.tags_json, geom=EXCLUDED.geom, collected_at=EXCLUDED.collected_at"""),
                [{k: (None if (isinstance(v, float) and pd.isna(v)) else v) for k, v in r.items()} for r in df.to_dict("records")])
        save_reject(pd.DataFrame(bad), f"osm_{zone_code}", run.id)
        run.loaded += len(df)
        run.rejected += len(bad)
        run.check(f"osm:{zone_code}", "coordonnées_valides", len(good) + len(bad), len(bad))
        run.check(f"osm:{zone_code}", "doublons_osm_id", len(good), dups, "PASS" if dups == 0 else "WARNING",
                  "Doublons retirés avant chargement" if dups else "")
        if len(df):
            unnamed = int(df.name.isna().sum())
            run.check(f"osm:{zone_code}", "taux_objets_sans_nom", len(df), unnamed,
                      "PASS" if unnamed / len(df) < 0.5 else "WARNING", "Complétude de l'attribut name (information, pas rejet)")


# ---------------------------------------------------------------- CSV génériques
def read_csv_optional(path: Path):
    return pd.read_csv(path, encoding="utf-8-sig") if path.exists() else None


def load_public_assets(conn, run: Run):
    df = read_csv_optional(RAW / "open_portals" / "public_assets.csv")
    if df is None:
        run.check("public_assets", "fichier_fourni", 0, 0, "WARNING",
                  "Non fournie : normaliser un jeu validé de data.gouv.ci vers data/templates/public_assets.csv")
        return
    need = ["external_id", "asset_type", "commune"]
    miss = [c for c in need if c not in df.columns]
    if miss:
        raise ValueError(f"public_assets.csv : colonnes requises absentes {miss}")
    for k in ("latitude", "longitude", "geom_wkt", "asset_name", "address_text", "zone_code", "attributes_json"):
        if k not in df.columns:
            df[k] = None
    for k in ("latitude", "longitude"):
        df[k] = pd.to_numeric(df[k], errors="coerce")
    bad_wkt = ~df.geom_wkt.map(valid_wkt)
    bad = df[df.external_id.isna() | df.asset_type.isna() | df.commune.isna() | bad_wkt |
             (df.latitude.notna() & ((df.latitude.abs() > 90) | (df.longitude.abs() > 180)))]
    good = df.drop(index=bad.index).drop_duplicates(["external_id", "asset_type"])
    save_reject(bad, "public_assets", run.id)
    sid = upsert_source(conn, "PUBLIC_LOCAL", "Collectivités / data.gouv.ci", "Collectivités, administrations", "PUBLIC_DATA",
                        "Licence à vérifier jeu par jeu", "https://data.gouv.ci/", "v1")
    for r in good.to_dict("records"):
        r = clean_row(r)
        r["geom_wkt"] = r.get("geom_wkt") or None
        r["geom_final"] = r["geom_wkt"] or point_wkt(r.get("latitude"), r.get("longitude"))
        r["attributes_json"] = r.get("attributes_json") or "{}"
        r.update(sid=sid, ts=utcnow())
        conn.execute(text(
            """INSERT INTO equipements_publics(external_id,asset_type,asset_name,commune,zone_code,latitude,longitude,
                 address_text,geom_wkt,geom,attributes_json,source_id,collected_at)
               VALUES(:external_id,:asset_type,:asset_name,:commune,:zone_code,:latitude,:longitude,:address_text,:geom_wkt,
                 """ + GEOM_SQL + """,:attributes_json,:sid,:ts)
               ON CONFLICT (external_id, asset_type, source_id) DO UPDATE SET asset_name=EXCLUDED.asset_name,
                 commune=EXCLUDED.commune, latitude=EXCLUDED.latitude, longitude=EXCLUDED.longitude,
                 geom=EXCLUDED.geom, collected_at=EXCLUDED.collected_at"""), r)
    run.loaded += len(good)
    run.rejected += len(bad)
    run.check("public_assets", "colonnes_coordonnées_géométrie_doublons", len(df), len(bad))


def load_surveys(conn, run: Run):
    df = read_csv_optional(RAW / "field_surveys" / "field_surveys.csv")
    if df is None:
        run.check("field_surveys", "fichier_fourni", 0, 0, "WARNING", "Non fournie : enquêtes terrain à réaliser (protocole docs/FIELD_SURVEY_PROTOCOL.md)")
        return
    forbidden = [c for c in df.columns if re.search(r"(nom|name_person|telephone|phone|tel|email|cni|passport)", c, re.I)]
    if forbidden:
        raise ValueError(f"field_surveys.csv contient des colonnes potentiellement personnelles : {forbidden} — à retirer")
    df["observed_at"] = pd.to_datetime(df.observed_at, errors="coerce")
    df["observation_value"] = pd.to_numeric(df.observation_value, errors="coerce")
    for k in ("latitude", "longitude"):
        df[k] = pd.to_numeric(df.get(k), errors="coerce")
    bad = df[df.observed_at.isna() | df.commune.isna() | df.observation_type.isna()]
    good = df.drop(index=bad.index).drop_duplicates("observation_code")
    save_reject(bad, "field_surveys", run.id)
    sid = upsert_source(conn, "FIELD_SURVEY", "Enquêtes de terrain OEMI", "Équipe projet", "FIELD_OBSERVATION",
                        "Protocole et consentement à documenter", "", "v1")
    for k in ("zone_code", "unit", "protocol_version", "notes", "latitude", "longitude"):
        if k not in good.columns:
            good[k] = None
    for r in good.to_dict("records"):
        r = clean_row(r)
        r["geom_final"] = point_wkt(r.get("latitude"), r.get("longitude"))
        r["sid"] = sid
        conn.execute(text(
            """INSERT INTO enquetes_terrain(observation_code,observed_at,commune,zone_code,observation_type,observation_value,
                 unit,latitude,longitude,protocol_version,notes,source_id,geom)
               VALUES(:observation_code,:observed_at,:commune,:zone_code,:observation_type,:observation_value,:unit,:latitude,
                 :longitude,:protocol_version,:notes,:sid,""" + GEOM_SQL + """)
               ON CONFLICT (observation_code) DO UPDATE SET observation_value=EXCLUDED.observation_value, notes=EXCLUDED.notes"""), r)
    run.loaded += len(good)
    run.rejected += len(bad)
    run.check("field_surveys", "dates_commune_type", len(df), len(bad))


def load_mobility(conn, run: Run, path: Path, code: str, name: str, status: str, orange=False):
    df = read_csv_optional(path)
    if df is None:
        run.check(code.lower(), "fichier_fourni", 0, 0, "WARNING", f"Non fournie ({path.name})")
        return
    if orange and os.getenv("ORANGE_DATA_AUTHORIZED", "false").lower() != "true":
        conn.execute(text("SELECT 1"))
        upsert_source(conn, code, name, "Orange Côte d'Ivoire", "RESTRICTED", "Autorisation écrite obligatoire", "", "n/a", status="BLOCKED")
        run.check(code.lower(), "autorisation_orange", 1, 1, "FAIL",
                  "Fichier présent mais BLOQUÉ : ORANGE_DATA_AUTHORIZED=false. Non chargé.")
        return
    for c in ("zone_code", "period_start", "period_end", "visitors_estimate"):
        if c not in df.columns:
            raise ValueError(f"{path.name} : colonne requise absente : {c}")
    df["period_start"] = pd.to_datetime(df.period_start, errors="coerce")
    df["period_end"] = pd.to_datetime(df.period_end, errors="coerce")
    df["visitors_estimate"] = pd.to_numeric(df.visitors_estimate, errors="coerce")
    known = {r[0] for r in conn.execute(text("SELECT zone_code FROM zones_geographiques"))}
    mask = (df[["period_start", "period_end", "visitors_estimate"]].isna().any(axis=1) | (df.visitors_estimate < 0) |
            (df.period_end <= df.period_start) | ~df.zone_code.isin(known))
    bad, good = df[mask], df[~mask].drop_duplicates(["zone_code", "period_start", "period_end"])
    save_reject(bad, code.lower(), run.id)
    sid = upsert_source(conn, code, name, "Orange Côte d'Ivoire" if orange else "Équipe projet (généré)",
                        "RESTRICTED" if orange else "SYNTHETIC",
                        "Autorisation écrite" if orange else "FICTIF — démonstration uniquement", "", path.stem,
                        "zone × période")
    rows = [dict(zone_code=r.zone_code, ps=r.period_start.to_pydatetime(), pe=r.period_end.to_pydatetime(),
                 v=int(r.visitors_estimate), st=status, sid=sid, ver=path.stem, ts=utcnow()) for r in good.itertuples()]
    conn.execute(text(
        """INSERT INTO mobilite_agregee(zone_code,period_start,period_end,visitors_estimate,data_status,source_id,dataset_version,loaded_at)
           VALUES(:zone_code,:ps,:pe,:v,:st,:sid,:ver,:ts)
           ON CONFLICT (zone_code, period_start, period_end, data_status) DO UPDATE SET
             visitors_estimate=EXCLUDED.visitors_estimate, source_id=EXCLUDED.source_id, loaded_at=EXCLUDED.loaded_at"""), rows)
    run.loaded += len(rows)
    run.rejected += len(bad)
    run.check(code.lower(), "zone_connue_periode_valeur", len(df), len(bad), details=f"statut chargé : {status}")


# ---------------------------------------------------------------- contrôles PostGIS
def spatial_checks(conn, run: Run):
    n_zones, n_geom, n_invalid, n_srid = conn.execute(text(
        """SELECT COUNT(*), COUNT(geom), COUNT(*) FILTER (WHERE geom IS NOT NULL AND NOT ST_IsValid(geom)),
                  COUNT(*) FILTER (WHERE geom IS NOT NULL AND ST_SRID(geom) <> 4326) FROM zones_geographiques""")).one()
    run.check("postgis", "zones_avec_géométrie", n_zones, n_zones - n_geom, "PASS" if n_geom == n_zones else "WARNING",
              f"{n_geom}/{n_zones} zones ont une géométrie (geoBoundaries ou limite OSM)")
    run.check("postgis", "géométries_valides_ST_IsValid", n_geom, n_invalid)
    run.check("postgis", "SRID=4326", n_geom, n_srid)
    tot, outside = conn.execute(text(
        """SELECT COUNT(*), COUNT(*) FILTER (WHERE NOT ST_Intersects(z.geom, o.geom))
           FROM lieux_osm o JOIN zones_geographiques z ON z.zone_code = o.zone_code
           WHERE z.geom IS NOT NULL AND o.geom IS NOT NULL""")).one()
    if tot:
        run.check("postgis", "objets_OSM_dans_leur_zone", tot, outside, "PASS" if outside == 0 else "WARNING",
                  "Objets dont le point n'est pas dans le polygone de la zone (ex. centre d'une voie qui déborde)")


# ---------------------------------------------------------------- base de données
def ensure_database():
    """Crée la base DB_NAME si elle n'existe pas (connexion à la base admin « postgres »)."""
    name = os.getenv("DB_NAME", "oemi")
    if not re.fullmatch(r"[A-Za-z0-9_]+", name):
        raise SystemExit(f"DB_NAME invalide : {name!r} (lettres, chiffres, _ uniquement)")
    admin = db_engine(database=False)
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        if not c.execute(text("SELECT 1 FROM pg_database WHERE datname=:n"), {"n": name}).scalar():
            c.execute(text(f'CREATE DATABASE "{name}"'))
            log.info("Base %s créée.", name)


def explain_db_error(e: Exception) -> str:
    m = str(e).lower()
    host, port = os.getenv("DB_HOST", "127.0.0.1"), os.getenv("DB_PORT", "5432")
    if "password authentication failed" in m or "no password supplied" in m:
        return "Mot de passe PostgreSQL refusé : corriger DB_USER / DB_PASSWORD dans le fichier .env (voir guide, étape 5)."
    if "connection refused" in m or "could not connect" in m or "timeout" in m or "10061" in m:
        return (f"PostgreSQL ne répond pas sur {host}:{port} : démarrer le service (Services Windows > postgresql-x64-NN) "
                "et vérifier DB_HOST / DB_PORT dans .env (guide, étape 3).")
    if "postgis" in m and ("not available" in m or "could not open extension" in m or "extension" in m):
        return ("L'extension PostGIS n'est pas installée sur ce serveur PostgreSQL : lancer « Application Stack Builder » "
                "> Spatial Extensions > PostGIS, puis relancer (guide, étape 2).")
    if "permission denied to create extension" in m or "must be superuser" in m:
        return "Le rôle DB_USER doit être superutilisateur (postgres) pour activer PostGIS une première fois."
    if "permission denied to create database" in m:
        return "Le rôle DB_USER ne peut pas créer de base : utiliser postgres ou créer la base oemi manuellement."
    return ""


def safe(conn, run: Run, name: str, fn, *args, **kwargs):
    """Isole chaque famille de sources dans un SAVEPOINT : une famille en erreur n'annule pas les autres."""
    try:
        with conn.begin_nested():
            return fn(conn, run, *args, **kwargs)
    except Exception as ex:  # noqa: BLE001
        run.check(name, "chargement", 1, 1, "FAIL", f"{type(ex).__name__}: {str(ex)[:300]}")
        log.error("Famille %s en échec : %s", name, str(ex)[:300])


# ---------------------------------------------------------------- orchestration
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-schema", action="store_true", help="ne pas rejouer sql/*.sql")
    a = ap.parse_args()
    try:
        ensure_database()
        e = db_engine()
        if not a.no_schema:
            run_sql_file(e, ROOT / "sql" / "01_schema_postgresql.sql")
    except (OperationalError, ProgrammingError) as ex:
        hint = explain_db_error(ex)
        raise SystemExit((hint + "\n\n" if hint else "") + f"Détail technique : {str(ex).splitlines()[0][:300]}")
    run = Run()
    started = utcnow()
    with e.begin() as c:
        c.execute(text("INSERT INTO etl_runs(run_id,started_at,status) VALUES(:r,:s,'RUNNING')"), {"r": run.id, "s": started})
    try:
        with e.begin() as c:
            safe(c, run, "anstat_rgph", load_anstat)
            safe(c, run, "geoboundaries", load_boundaries)
            safe(c, run, "osm", load_osm)
            safe(c, run, "public_assets", load_public_assets)
            safe(c, run, "field_surveys", load_surveys)
            safe(c, run, "orange_agg", load_mobility, RAW / "orange_aggregated.csv", "ORANGE_AGG", "Orange CI — mobilité agrégée", "OBSERVED_AGGREGATED", True)
            safe(c, run, "syn_mob", load_mobility, ROOT / "data" / "synthetic" / "mobility_synthetic.csv", "SYN_MOB", "Mobilité synthétique (FICTIF)", "SYNTHETIC")
            safe(c, run, "postgis", spatial_checks)
            fails = sum(1 for q in run.checks if q["status"] == "FAIL")
            warns = sum(1 for q in run.checks if q["status"] == "WARNING")
            status = "FAILED" if fails else ("PARTIAL" if (warns or run.rejected) else "SUCCESS")
            c.execute(text("UPDATE etl_runs SET finished_at=:f,status=:s,extracted_count=:x,loaded_count=:l,rejected_count=:b WHERE run_id=:r"),
                      {"f": utcnow(), "s": status, "x": run.loaded + run.rejected, "l": run.loaded, "b": run.rejected, "r": run.id})
            for q in run.checks:
                c.execute(text("INSERT INTO quality_results(run_id,dataset_name,check_name,records_checked,records_failed,status,details,checked_at) "
                               "VALUES(:r,:d,:n,:a,:b,:s,:j,:t)"),
                          {"r": run.id, "d": q["dataset"], "n": q["check"], "a": q["checked"], "b": q["failed"], "s": q["status"],
                           "j": q["details"], "t": utcnow()})
        run_sql_file(e, ROOT / "sql" / "02_views.sql")
        run_sql_file(e, ROOT / "sql" / "03_osm_detail.sql")
        report = {"run_id": run.id, "status": status, "started_at": started.isoformat(), "loaded": run.loaded,
                  "rejected": run.rejected, "checks": run.checks}
        (PROC / "quality_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        write_markdown_report(report)
        log.info("Run %s : %s — chargé=%d rejeté=%d (rapport : data/processed/quality_report.md)", run.id, status, run.loaded, run.rejected)
    except Exception as ex:
        with e.begin() as c:
            c.execute(text("UPDATE etl_runs SET finished_at=:f,status='FAILED',message=:m WHERE run_id=:r"),
                      {"f": utcnow(), "m": str(ex)[:2000], "r": run.id})
        raise


def write_markdown_report(rep: dict):
    icon = {"PASS": "✅", "WARNING": "⚠️", "FAIL": "❌"}
    lines = [f"# Rapport d'exécution ETL — run {rep['run_id']}", "",
             f"Statut : **{rep['status']}** · chargé : {rep['loaded']} · rejeté : {rep['rejected']}", "",
             "| Jeu | Contrôle | Vérifiés | Échecs | Statut | Détails |", "|---|---|---:|---:|---|---|"]
    for q in rep["checks"]:
        lines.append(f"| {q['dataset']} | {q['check']} | {q['checked']} | {q['failed']} | {icon[q['status']]} {q['status']} | {q['details']} |")
    (PROC / "quality_report.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
