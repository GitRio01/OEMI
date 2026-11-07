"""Chargement des sources COMPLÉMENTAIRES dans PostgreSQL/PostGIS + contrôles qualité.

Autonome : ne modifie pas load_all.py. À lancer APRÈS `run_pipeline.py` (les zones et la population RGPH doivent exister).

    python src/load_extra.py

Entrées (toutes optionnelles ; une entrée absente est signalée « Non fournie », jamais inventée) :
    data/raw/worldpop/*.tif                  grille de population 100 m (WorldPop)
    data/raw/overture/overture_places_*.parquet, overture_buildings_*.parquet   (collect_extra.py overture)
    data/raw/gtfs/*.zip                      transport collectif (GTFS)
    data/raw/d4d/*.tsv|csv                   positions d'antennes D4D Orange 2011-2012 (si vous y avez accès)
    data/raw/opencellid/*.csv[.gz]           antennes OpenCelliD (MCC 612 = Côte d'Ivoire)
    data/raw/indicateurs_externes/indicateurs_externes.csv   statistiques saisies à la main AVEC source

Chaque exécution crée un « run » préfixé x_ (traçable séparément du run principal) ; rapport :
data/processed/quality_report_extra.md.
"""
from __future__ import annotations

import json
import os
import re
import uuid
import zipfile

# L'installateur PostGIS définit PROJ_LIB / GDAL_DATA vers sa propre (ancienne) base PROJ : rasterio en est perturbé
# (« proj.db contains DATABASE.LAYOUT.VERSION.MINOR = 2 »). On les retire POUR CE PROCESSUS uniquement (rasterio embarque les siennes).
for _v in ("PROJ_LIB", "PROJ_DATA", "GDAL_DATA"):
    os.environ.pop(_v, None)

import pandas as pd
from sqlalchemy import text

from load_all import Run, clean, clean_row, explain_db_error, run_sql_file, safe, save_reject
from oemi_common import PROC, RAW, REJ, ROOT, db_engine, log, norm_name, sha256_file, slug, upsert_source, utcnow

CI_BBOX = (-8.7, 4.3, -2.4, 10.8)  # lon_min, lat_min, lon_max, lat_max : Côte d'Ivoire (contrôle de plausibilité)
DISTRICT_BBOX = (-4.50, 5.15, -3.70, 5.60)
CHUNK = 20000


def in_ci(lon, lat) -> bool:
    return lon is not None and lat is not None and CI_BBOX[0] <= lon <= CI_BBOX[2] and CI_BBOX[1] <= lat <= CI_BBOX[3]


def get_path(d, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def zones_extent(conn, margin: float = 0.02):
    row = conn.execute(text(
        "SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) FROM (SELECT ST_Extent(geom) AS e FROM zones_geographiques WHERE geom IS NOT NULL) x")).one()
    if row[0] is None:
        return DISTRICT_BBOX
    return (float(row[0]) - margin, float(row[1]) - margin, float(row[2]) + margin, float(row[3]) + margin)


def insert_chunks(conn, sql: str, rows: list[dict]):
    for i in range(0, len(rows), CHUNK):
        conn.execute(text(sql), rows[i:i + CHUNK])


def bulk_load(conn, ddl_cols: str, cols: list[str], rows: list[tuple], insert_sql: str, params: dict | None = None):
    """Chargement en bloc : COPY vers une table temporaire puis INSERT…SELECT (100 à 1000 fois plus rapide que ligne par ligne)."""
    if not rows:
        return
    tmp = "tmp_" + uuid.uuid4().hex[:8]
    conn.execute(text(f"CREATE TEMP TABLE {tmp} ({ddl_cols})"))
    cur = conn.connection.driver_connection.cursor()
    with cur.copy(f"COPY {tmp} ({', '.join(cols)}) FROM STDIN") as cp:
        for r in rows:
            cp.write_row(r)
    conn.execute(text(insert_sql.replace("{tmp}", tmp)), params or {})
    conn.execute(text(f"DROP TABLE {tmp}"))


def is_wgs84(crs) -> bool:
    """Vrai si le CRS est WGS84 géographique ; tolère l'échec de to_epsg() (base PROJ absente ou en conflit)."""
    if crs is None:
        return False
    try:
        if crs.to_epsg() == 4326:
            return True
    except Exception:  # noqa: BLE001
        pass
    wkt = crs.to_wkt()
    return "PROJCS" not in wkt and "WGS 84" in wkt and "degree" in wkt.lower()


def finalize_geoms(conn, table: str, with_zone: bool = True):
    conn.execute(text(f"UPDATE {table} SET geom_utm = ST_Transform(geom, 32630) WHERE geom_utm IS NULL"))
    if with_zone:
        conn.execute(text(
            f"""UPDATE {table} t SET zone_code = z.zone_code FROM zones_geographiques z
                WHERE t.zone_code IS NULL AND z.geom IS NOT NULL AND ST_Within(t.geom, z.geom)"""))


# ---------------------------------------------------------------- WorldPop
def load_worldpop(conn, run: Run):
    files = sorted((RAW / "worldpop").glob("*.tif"))
    if not files:
        run.check("worldpop", "fichier_fourni", 0, 0, "WARNING", "Non fournie : python src/collect_extra.py worldpop (ou dépôt manuel d'un .tif dans data/raw/worldpop/)")
        return
    try:
        import numpy as np
        import rasterio
        from rasterio.windows import Window, from_bounds
    except ImportError as e:
        raise RuntimeError("Paquet manquant : pip install rasterio numpy") from e
    xmin, ymin, xmax, ymax = zones_extent(conn)
    for f in files:
        m = re.search(r"(20\d\d)", f.stem)
        year = int(m.group(1)) if m else 2021
        sid = upsert_source(conn, "WORLDPOP", "WorldPop — population par carré de 100 m (contrainte)", "WorldPop, Université de Southampton",
                            "OPEN_DATA", "Licence ouverte (CC BY 4.0 d'après la fiche WorldPop — À CONFIRMER) ; citer WorldPop",
                            "https://hub.worldpop.org/geodata/listing?id=100", f.name, "cellule ~100 m", str(year), sha256_file(f),
                            notes="Estimation modélisée (pas un recensement). Année lue dans le nom du fichier." + ("" if m else " Année absente du nom : 2021 supposée."))
        with rasterio.open(f) as src:
            if not is_wgs84(src.crs):
                raise ValueError(f"{f.name} : CRS {src.crs} — WGS84 (EPSG:4326) attendu")
            win = from_bounds(xmin, ymin, xmax, ymax, transform=src.transform).round_offsets().round_lengths()
            try:
                win = win.intersection(Window(0, 0, src.width, src.height))
            except Exception as e:  # noqa: BLE001
                raise ValueError(f"{f.name} ne couvre pas la zone d'étude {xmin, ymin, xmax, ymax}") from e
            arr = src.read(1, window=win).astype("float64")
            transform, nodata = src.window_transform(win), src.nodata
        mask = np.isfinite(arr) & (arr > 0)
        if nodata is not None:
            mask &= arr != nodata
        rows, cols = np.nonzero(mask)
        if len(rows) == 0:
            run.check("worldpop", f"cellules_non_nulles_{year}", 0, 0, "WARNING", f"{f.name} : aucune cellule peuplée dans la fenêtre")
            continue
        xs, ys = rasterio.transform.xy(transform, rows, cols, offset="center")
        pops = arr[rows, cols]
        conn.execute(text("DELETE FROM population_grille WHERE source_id=:s AND year_ref=:y"), {"s": sid, "y": year})
        data = [(float(p), float(x), float(y)) for p, x, y in zip(pops, xs, ys)]
        bulk_load(conn, "pop float8, lon float8, lat float8", ["pop", "lon", "lat"], data,
                  "INSERT INTO population_grille(source_id,year_ref,pop,geom) SELECT :sid,:y,pop,ST_SetSRID(ST_MakePoint(lon,lat),4326) FROM {tmp}",
                  {"sid": sid, "y": year})
        finalize_geoms(conn, "population_grille", with_zone=False)
        run.loaded += len(data)
        run.check("worldpop", f"cellules_chargées_{year}", len(data), 0, "PASS",
                  f"fenêtre {xmin:.3f},{ymin:.3f},{xmax:.3f},{ymax:.3f} ; population totale de la fenêtre = {pops.sum():,.0f}")


# ---------------------------------------------------------------- Overture
CATEGORY_RULES = [  # heuristique sur la catégorie Overture (à valider sur vos données réelles)
    (r"supermarket|grocery|hypermarket|convenience|general_store|department_store", "commerce_alimentaire"),
    (r"market|bazaar|marketplace", "marche"),
    (r"pharmac|drugstore", "pharmacie"),
    (r"bank|atm|credit_union|financial_service", "banque"),
    (r"hospital|clinic|medical|doctor|health", "sante"),
    (r"school|university|college|education|kindergarten", "education"),
    (r"bus_|taxi|transport|station|ferry", "transport"),
]


def overture_category(raw) -> str:
    s = (raw or "").lower()
    for rx, cat in CATEGORY_RULES:
        if re.search(rx, s):
            return cat
    return "autre"


def parse_places(table) -> tuple[list[dict], list[dict]]:
    import shapely
    good, bad = [], []
    for rec in table.to_pylist():
        try:
            g = shapely.from_wkb(rec["geometry"])
            pt = g if g.geom_type == "Point" else g.centroid
            lon, lat = float(pt.x), float(pt.y)
        except Exception:  # noqa: BLE001
            bad.append({"overture_id": rec.get("id"), "reason": "géométrie illisible"})
            continue
        if not in_ci(lon, lat):
            bad.append({"overture_id": rec.get("id"), "reason": "hors Côte d'Ivoire"})
            continue
        raw_cat = get_path(rec, "categories", "primary") or get_path(rec, "categories", "main") \
            or get_path(rec, "taxonomy", "primary") or rec.get("basic_category")
        addr = (rec.get("addresses") or [None])[0] or {}
        webs = rec.get("websites") or []
        good.append(dict(oid=rec["id"], name=get_path(rec, "names", "primary"), cat_raw=raw_cat, cat=overture_category(raw_cat),
                         conf=rec.get("confidence"), brand=get_path(rec, "brand", "names", "primary"),
                         web=webs[0] if webs else None,
                         addr=", ".join(x for x in (addr.get("freeform"), addr.get("locality")) if x) or None,
                         lon=lon, lat=lat))
    return good, bad


def load_overture_places(conn, run: Run):
    files = sorted((RAW / "overture").glob("overture_places_*.parquet"))
    if not files:
        run.check("overture_places", "fichier_fourni", 0, 0, "WARNING", "Non fournie : python src/collect_extra.py overture")
        return
    import pyarrow.parquet as pq
    sid = upsert_source(conn, "OVERTURE_PLACES", "Overture Maps — Places (POI)", "Overture Maps Foundation", "OPEN_DATA",
                        "Licence propre au thème Places (permissive d'après l'annonce initiale) — À VÉRIFIER sur docs.overturemaps.org pour la release utilisée",
                        "https://docs.overturemaps.org/", files[-1].name, "point", None, sha256_file(files[-1]))
    for f in files:
        good, bad = parse_places(pq.read_table(f))
        save_reject(pd.DataFrame(bad), "overture_places", run.id)
        uniq = {r["oid"]: r for r in good}  # doublons dans le fichier : le dernier gagne (ON CONFLICT n'accepte pas 2 fois la même clé)
        rows = [(r["oid"], r["name"], r["cat_raw"], r["cat"], r["conf"], r["brand"], r["web"], r["addr"], r["lon"], r["lat"]) for r in uniq.values()]
        bulk_load(conn, "oid text, name text, cat_raw text, cat text, conf float8, brand text, web text, addr text, lon float8, lat float8",
                  ["oid", "name", "cat_raw", "cat", "conf", "brand", "web", "addr", "lon", "lat"], rows,
                  """INSERT INTO lieux_overture(overture_id,name,category_raw,category,confidence,brand,website,address_text,geom,source_id,collected_at)
                     SELECT oid,name,cat_raw,cat,conf,brand,web,addr,ST_SetSRID(ST_MakePoint(lon,lat),4326),:sid,:ts FROM {tmp}
                     ON CONFLICT (overture_id) DO UPDATE SET name=EXCLUDED.name, category_raw=EXCLUDED.category_raw,
                       category=EXCLUDED.category, confidence=EXCLUDED.confidence, brand=EXCLUDED.brand,
                       website=EXCLUDED.website, address_text=EXCLUDED.address_text, geom=EXCLUDED.geom, collected_at=EXCLUDED.collected_at""",
                  {"sid": sid, "ts": utcnow()})
        run.loaded += len(good)
        run.rejected += len(bad)
        run.check("overture_places", f"lieux_valides:{f.name}", len(good) + len(bad), len(bad))
    finalize_geoms(conn, "lieux_overture")
    n_autre, n = conn.execute(text("SELECT COUNT(*) FILTER (WHERE category='autre'), COUNT(*) FROM lieux_overture")).one()
    run.check("overture_places", "part_catégorie_non_reconnue", n, n_autre, "PASS", f"{n_autre}/{n} lieux en « autre » : ajuster CATEGORY_RULES si besoin (information)")


def parse_buildings(table):
    import numpy as np
    import shapely
    cols = set(table.column_names)
    d = table.select([c for c in ("id", "geometry", "class", "subtype", "height", "sources") if c in cols]).to_pydict()
    geoms = shapely.from_wkb(np.array(d["geometry"], dtype=object))
    ok = ~shapely.is_empty(geoms) & ~shapely.is_missing(geoms)
    cent = shapely.centroid(geoms)
    lon, lat = shapely.get_x(cent), shapely.get_y(cent)
    # surface approchée : degrés² -> m² par projection équirectangulaire locale (erreur < 1 % à cette latitude)
    area = shapely.area(geoms) * (111320.0 * np.cos(np.radians(lat))) * 110574.0
    n = len(d["id"])
    empty = [None] * n                      # calculé UNE fois (l'ancienne version le recréait à chaque ligne : temps quadratique)
    cls, sub, hgt, srcs = d.get("class", empty), d.get("subtype", empty), d.get("height", empty), d.get("sources", empty)
    lon_l, lat_l, area_l, ok_l = lon.tolist(), lat.tolist(), area.tolist(), ok.tolist()
    good, bad = [], []
    for i in range(n):
        if not ok_l[i] or not in_ci(lon_l[i], lat_l[i]):
            bad.append({"overture_id": d["id"][i], "reason": "géométrie vide ou hors Côte d'Ivoire"})
            continue
        src = srcs[i]
        good.append(dict(oid=d["id"][i], cls=cls[i], sub=sub[i], h=hgt[i], area=round(area_l[i], 1),
                         ds=(src[0].get("dataset") if src else None), lon=lon_l[i], lat=lat_l[i]))
    return good, bad


def load_overture_buildings(conn, run: Run):
    files = sorted((RAW / "overture").glob("overture_buildings_*.parquet"))
    if not files:
        run.check("overture_buildings", "fichier_fourni", 0, 0, "WARNING", "Non fournie : python src/collect_extra.py overture")
        return
    import pyarrow.parquet as pq
    sid = upsert_source(conn, "OVERTURE_BUILDINGS", "Overture Maps — Bâtiments (dont Google Open Buildings)", "Overture Maps Foundation",
                        "OPEN_DATA", "Licence propre au thème Buildings (ODbL d'après l'annonce initiale) — À VÉRIFIER pour la release utilisée ; attribuer les sources d'origine",
                        "https://docs.overturemaps.org/", files[-1].name, "bâtiment (centroïde)", None, sha256_file(files[-1]))
    for f in files:
        good, bad = parse_buildings(pq.read_table(f))
        save_reject(pd.DataFrame(bad), "overture_buildings", run.id)
        uniq = {r["oid"]: r for r in good}
        rows = [(r["oid"], r["cls"], r["sub"], r["h"], r["area"], r["ds"], r["lon"], r["lat"]) for r in uniq.values()]
        bulk_load(conn, "oid text, cls text, sub text, h float8, area float8, ds text, lon float8, lat float8",
                  ["oid", "cls", "sub", "h", "area", "ds", "lon", "lat"], rows,
                  """INSERT INTO batiments_overture(overture_id,class,subtype,height,area_m2,source_dataset,geom,source_id,collected_at)
                     SELECT oid,cls,sub,h,area,ds,ST_SetSRID(ST_MakePoint(lon,lat),4326),:sid,:ts FROM {tmp}
                     ON CONFLICT (overture_id) DO UPDATE SET class=EXCLUDED.class, subtype=EXCLUDED.subtype, height=EXCLUDED.height,
                       area_m2=EXCLUDED.area_m2, source_dataset=EXCLUDED.source_dataset, geom=EXCLUDED.geom, collected_at=EXCLUDED.collected_at""",
                  {"sid": sid, "ts": utcnow()})
        run.loaded += len(good)
        run.rejected += len(bad)
        run.check("overture_buildings", f"bâtiments_valides:{f.name}", len(good) + len(bad), len(bad))
    finalize_geoms(conn, "batiments_overture")


# ---------------------------------------------------------------- GTFS
def load_gtfs(conn, run: Run):
    files = sorted((RAW / "gtfs").glob("*.zip"))
    if not files:
        run.check("gtfs", "fichier_fourni", 0, 0, "WARNING", "Non fournie : python src/collect_extra.py gtfs (ou dépôt manuel d'un .zip GTFS dans data/raw/gtfs/)")
        return
    for f in files:
        feed = slug(f.stem).lower()
        sid = upsert_source(conn, f"GTFS_{feed}"[:40].upper(), f"GTFS transport collectif — {f.stem}", "Digital Transport for Africa (volontaires) / opérateurs",
                            "OPEN_DATA", "⚠ Licence indiquée : Creative Commons NON COMMERCIALE (fiche TUMI) — vérifier avant tout usage B2B ; données possiblement obsolètes",
                            "https://hub.tumidata.org/dataset/gtfs", f.name, "arrêts / lignes", None, sha256_file(f))
        with zipfile.ZipFile(f) as zf:
            names = set(zf.namelist())
            if "stops.txt" not in names:
                raise ValueError(f"{f.name} : stops.txt absent — ce n'est pas un flux GTFS valide")
            stops = pd.read_csv(zf.open("stops.txt"), dtype=str, encoding="utf-8-sig")
            routes = pd.read_csv(zf.open("routes.txt"), dtype=str, encoding="utf-8-sig") if "routes.txt" in names else pd.DataFrame()
            n_lignes = None
            if {"trips.txt", "stop_times.txt"} <= names:
                trips = pd.read_csv(zf.open("trips.txt"), dtype=str, usecols=["trip_id", "route_id"], encoding="utf-8-sig")
                st = pd.read_csv(zf.open("stop_times.txt"), dtype=str, usecols=["trip_id", "stop_id"], encoding="utf-8-sig")
                n_lignes = (st.merge(trips, on="trip_id").drop_duplicates(["stop_id", "route_id"]).groupby("stop_id").size())
        stops["lat"] = pd.to_numeric(stops.get("stop_lat"), errors="coerce")
        stops["lon"] = pd.to_numeric(stops.get("stop_lon"), errors="coerce")
        if "location_type" in stops.columns:
            stops = stops[stops.location_type.isna() | (stops.location_type.isin(["0", ""]))]
        bad = stops[stops.lat.isna() | stops.lon.isna() | ~stops.apply(lambda r: in_ci(r.lon, r.lat), axis=1)]
        good = stops.drop(index=bad.index).drop_duplicates("stop_id")
        save_reject(bad, f"gtfs_{feed}", run.id)
        rows = [dict(feed=feed, sid_=r["stop_id"], name=clean(r.get("stop_name")), n=(int(n_lignes.get(r["stop_id"], 0)) if n_lignes is not None else None),
                     lon=float(r["lon"]), lat=float(r["lat"]), s=sid) for r in good.to_dict("records")]
        insert_chunks(conn, """INSERT INTO arrets_transport(feed_code,stop_id,stop_name,n_lignes,geom,source_id)
                               VALUES(:feed,:sid_,:name,:n,ST_SetSRID(ST_MakePoint(:lon,:lat),4326),:s)
                               ON CONFLICT (feed_code, stop_id) DO UPDATE SET stop_name=EXCLUDED.stop_name, n_lignes=EXCLUDED.n_lignes, geom=EXCLUDED.geom""", rows)
        if len(routes):
            for r in routes.to_dict("records"):
                r = clean_row(r)
                conn.execute(text("""INSERT INTO lignes_transport(feed_code,route_id,route_short_name,route_long_name,route_type,source_id)
                                     VALUES(:f,:id,:sn,:ln,:rt,:s)
                                     ON CONFLICT (feed_code, route_id) DO UPDATE SET route_short_name=EXCLUDED.route_short_name,
                                       route_long_name=EXCLUDED.route_long_name, route_type=EXCLUDED.route_type"""),
                             dict(f=feed, id=r.get("route_id"), sn=r.get("route_short_name"), ln=r.get("route_long_name"),
                                  rt=int(r["route_type"]) if r.get("route_type") not in (None, "") else None, s=sid))
        finalize_geoms(conn, "arrets_transport")
        run.loaded += len(rows)
        run.rejected += len(bad)
        run.check("gtfs", f"arrêts_valides:{f.name}", len(good) + len(bad), len(bad), details=f"{len(routes)} lignes ; n_lignes par arrêt " + ("calculé" if n_lignes is not None else "indisponible (trips/stop_times absents)"))


# ---------------------------------------------------------------- Antennes (D4D, OpenCelliD)
def detect_columns(df: pd.DataFrame) -> tuple[str | None, str | None, str | None]:
    low = {c: str(c).lower() for c in df.columns}
    lon = next((c for c, l in low.items() if "lon" in l), None)
    lat = next((c for c, l in low.items() if "lat" in l), None)
    ident = next((c for c, l in low.items() if any(k in l for k in ("site", "ant", "id")) and c not in (lon, lat)), None)
    return ident, lon, lat


def load_antennes(conn, run: Run):
    d4d = [p for p in (RAW / "d4d").glob("*") if p.suffix.lower() in (".tsv", ".csv", ".txt")]
    ocid = [p for p in (RAW / "opencellid").glob("*") if p.suffix.lower() in (".csv", ".gz")]
    if not d4d and not ocid:
        run.check("antennes", "fichier_fourni", 0, 0, "WARNING",
                  "Non fournie : D4D (accès sur demande, voir docs) et/ou OpenCelliD (data/raw/opencellid/, MCC 612) — facultatif")
        return
    for f in d4d:
        df = pd.read_csv(f, sep=None, engine="python", dtype=str)
        ident, lon, lat = detect_columns(df)
        if not (lon and lat):
            raise ValueError(f"{f.name} : colonnes longitude/latitude introuvables ({list(df.columns)})")
        sid = upsert_source(conn, "D4D_ORANGE_2012", "Orange D4D — positions des antennes (déc. 2011 – avr. 2012)", "Orange (challenge Data for Development)", "RESTRICTED",
                            "Conditions du challenge D4D : ne pas redistribuer ; données anciennes (>14 ans), référence historique uniquement",
                            "https://arxiv.org/abs/1210.0137", f.name, "antenne", "2011-12/2012-04", sha256_file(f))
        _insert_antennes(conn, run, df, ident, lon, lat, sid, "2011-12/2012-04", None, f.name)
    for f in ocid:
        df = pd.read_csv(f, dtype=str, compression="infer")
        if "mcc" not in df.columns:
            raise ValueError(f"{f.name} : colonne mcc absente (format OpenCelliD attendu)")
        df = df[df.mcc == "612"].copy()
        df["ant_id"] = df[["radio", "mcc", "net", "area", "cell"]].agg("-".join, axis=1)
        sid = upsert_source(conn, "OPENCELLID", "OpenCelliD — antennes (MCC 612)", "OpenCelliD (communauté)", "OPEN_DATA",
                            "CC BY-SA 4.0 d'après le site OpenCelliD — À CONFIRMER ; positions estimées par contribution, précision variable",
                            "https://opencellid.org/", f.name, "antenne", None, sha256_file(f))
        _insert_antennes(conn, run, df, "ant_id", "lon", "lat", sid, None, True, f.name)
    finalize_geoms(conn, "antennes_reseau")


def _insert_antennes(conn, run, df, ident, lon, lat, sid, period, ocid, fname):
    df = df.copy()
    df["_lon"], df["_lat"] = pd.to_numeric(df[lon], errors="coerce"), pd.to_numeric(df[lat], errors="coerce")
    df["_id"] = df[ident] if ident else df.index.astype(str)
    bad = df[df._lon.isna() | df._lat.isna() | ~df.apply(lambda r: in_ci(r._lon, r._lat), axis=1)]
    good = df.drop(index=bad.index).drop_duplicates("_id")
    save_reject(bad.drop(columns=["_lon", "_lat", "_id"], errors="ignore"), "antennes", run.id)
    rows = [dict(s=sid, id=str(r["_id"]), radio=r.get("radio") if ocid else None, mcc=int(r["mcc"]) if ocid else None,
                 net=int(r["net"]) if ocid and r.get("net") else None, rg=int(float(r["range"])) if ocid and r.get("range") else None,
                 per=period, lon=float(r["_lon"]), lat=float(r["_lat"])) for r in good.to_dict("records")]
    insert_chunks(conn, """INSERT INTO antennes_reseau(source_id,external_id,radio,mcc,net,range_m,reference_period,geom)
                           VALUES(:s,:id,:radio,:mcc,:net,:rg,:per,ST_SetSRID(ST_MakePoint(:lon,:lat),4326))
                           ON CONFLICT (source_id, external_id) DO UPDATE SET geom=EXCLUDED.geom, range_m=EXCLUDED.range_m""", rows)
    run.loaded += len(rows)
    run.rejected += len(bad)
    run.check("antennes", f"antennes_valides:{fname}", len(df), len(bad))


# ---------------------------------------------------------------- Indicateurs externes saisis à la main
def load_indicateurs(conn, run: Run):
    path = RAW / "indicateurs_externes" / "indicateurs_externes.csv"
    if not path.exists():
        run.check("indicateurs_externes", "fichier_fourni", 0, 0, "WARNING", "Non fournie (facultatif) : modèle dans data/templates/indicateurs_externes.csv")
        return
    df = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    need = ["source_name", "source_url", "indicator", "year", "value"]
    miss = [c for c in need if c not in df.columns]
    if miss:
        raise ValueError(f"indicateurs_externes.csv : colonnes obligatoires absentes {miss}")
    for c in ("commune", "zone_code", "unit", "notes"):
        if c not in df.columns:
            df[c] = None
    df["_year"] = pd.to_numeric(df.year, errors="coerce")
    df["_value"] = pd.to_numeric(df.value.str.replace(",", ".", regex=False).str.replace(" ", "", regex=False), errors="coerce")
    now_year = utcnow().year
    bad = df[df.source_name.isna() | df.source_url.isna() | df.indicator.isna() | df._year.isna() | df._value.isna() |
             (df._year < 1990) | (df._year > now_year + 1)]
    good = df.drop(index=bad.index)
    save_reject(bad, "indicateurs_externes", run.id)
    zmap = {norm_name(r[0]): r[1] for r in conn.execute(text("SELECT commune, zone_code FROM zones_geographiques"))}
    n_unmatched = 0
    for r in good.to_dict("records"):
        r = clean_row(r)
        zone = r.get("zone_code") or zmap.get(norm_name(r.get("commune") or ""))
        if (r.get("commune") or r.get("zone_code")) and not zone:
            n_unmatched += 1
        conn.execute(text("""INSERT INTO indicateurs_externes(source_name,source_url,indicator,zone_code,commune,year_ref,value,unit,notes,loaded_at)
                             VALUES(:sn,:su,:ind,:z,:c,:y,:v,:u,:n,:ts)
                             ON CONFLICT (source_name, indicator, commune, year_ref) DO UPDATE SET value=EXCLUDED.value, unit=EXCLUDED.unit,
                               notes=EXCLUDED.notes, source_url=EXCLUDED.source_url, zone_code=EXCLUDED.zone_code, loaded_at=EXCLUDED.loaded_at"""),
                     dict(sn=r["source_name"], su=r["source_url"], ind=r["indicator"], z=zone, c=r.get("commune"), y=int(r["_year"]),
                          v=float(r["_value"]), u=r.get("unit"), n=r.get("notes"), ts=utcnow()))
    run.loaded += len(good)
    run.rejected += len(bad)
    run.check("indicateurs_externes", "source_url_valeur_année_obligatoires", len(df), len(bad))
    if n_unmatched:
        run.check("indicateurs_externes", "commune_rapprochée_aux_zones", len(good), n_unmatched, "WARNING", "Communes non reconnues : conservées sans zone_code")


# ---------------------------------------------------------------- contrôles transverses
def post_checks(conn, run: Run):
    for table, geomcol in [("population_grille", "geom"), ("batiments_overture", "geom"), ("lieux_overture", "geom"),
                           ("arrets_transport", "geom"), ("antennes_reseau", "geom")]:
        n, out = conn.execute(text(
            f"SELECT COUNT(*), COUNT(*) FILTER (WHERE ST_X({geomcol}) NOT BETWEEN :x0 AND :x1 OR ST_Y({geomcol}) NOT BETWEEN :y0 AND :y1) FROM {table}"),
            dict(x0=CI_BBOX[0], x1=CI_BBOX[2], y0=CI_BBOX[1], y1=CI_BBOX[3])).one()
        if n:
            run.check(table, "coordonnées_dans_Côte_d'Ivoire", n, out)
    for table in ("batiments_overture", "lieux_overture", "arrets_transport", "antennes_reseau"):
        n, nz = conn.execute(text(f"SELECT COUNT(*), COUNT(zone_code) FROM {table}")).one()
        if n:
            run.check(table, "part_rattachée_à_une_zone", n, n - nz, "PASS", f"{nz}/{n} rattachés (les autres sont hors des polygones de zones chargés — information)")
    for z, y, rgph, wp, ratio in conn.execute(text("SELECT zone_code, year_ref, pop_rgph_2021, pop_worldpop, ratio_worldpop_rgph FROM v_population_grille_zone ORDER BY zone_code")):
        bad = ratio is not None and not (0.7 <= float(ratio) <= 1.3)
        run.check("worldpop", f"ratio_vs_RGPH:{z}:{y}", 1, int(bad), "WARNING" if bad else "PASS",
                  f"WorldPop {wp} vs RGPH 2021 {rgph} (ratio {ratio}) ; seuil indicatif 0,7–1,3 ; écart normal : méthodes et dates différentes")
    tot, hit = conn.execute(text("SELECT COUNT(*), COUNT(*) FILTER (WHERE retrouve_dans_overture) FROM v_concordance_osm_overture")).one()
    if tot:
        run.check("osm_vs_overture", "supermarchés_OSM_retrouvés_dans_Overture_150m", tot, 0, "PASS",
                  f"{hit}/{tot} ({100 * hit / tot:.0f} %) — mesure de fiabilité/complétude d'OSM (information, à commenter dans le rapport)")


def write_report(rep: dict):
    icon = {"PASS": "✅", "WARNING": "⚠️", "FAIL": "❌"}
    lines = [f"# Rapport — sources complémentaires — run {rep['run_id']}", "",
             f"Statut : **{rep['status']}** · chargé : {rep['loaded']} · rejeté : {rep['rejected']}", "",
             "| Jeu | Contrôle | Vérifiés | Échecs | Statut | Détails |", "|---|---|---:|---:|---|---|"]
    for q in rep["checks"]:
        lines.append(f"| {q['dataset']} | {q['check']} | {q['checked']} | {q['failed']} | {icon[q['status']]} {q['status']} | {q['details']} |")
    (PROC / "quality_report_extra.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    from sqlalchemy.exc import OperationalError, ProgrammingError
    try:
        e = db_engine()
        with e.connect() as c:
            if not c.execute(text("SELECT to_regclass('public.population_territoriale') IS NOT NULL")).scalar():
                raise SystemExit("Tables principales absentes : lancer d'abord  python src/run_pipeline.py --offline")
        run_sql_file(e, ROOT / "sql" / "04_sources_complementaires.sql")
    except (OperationalError, ProgrammingError) as ex:
        hint = explain_db_error(ex)
        raise SystemExit((hint + "\n\n" if hint else "") + f"Détail technique : {str(ex).splitlines()[0][:300]}")
    run = Run()
    run.id = "x_" + uuid.uuid4().hex[:10]
    started = utcnow()
    with e.begin() as c:
        c.execute(text("INSERT INTO etl_runs(run_id,started_at,status,message) VALUES(:r,:s,'RUNNING','sources_complementaires')"), {"r": run.id, "s": started})
    with e.begin() as c:
        for name, fn in [("worldpop", load_worldpop), ("overture_places", load_overture_places), ("overture_buildings", load_overture_buildings),
                         ("gtfs", load_gtfs), ("antennes", load_antennes), ("indicateurs_externes", load_indicateurs)]:
            safe(c, run, name, fn)
    run_sql_file(e, ROOT / "sql" / "05_vues_sources_complementaires.sql")
    with e.begin() as c:
        safe(c, run, "controles_transverses", post_checks)
        fails = sum(1 for q in run.checks if q["status"] == "FAIL")
        warns = sum(1 for q in run.checks if q["status"] == "WARNING")
        status = "FAILED" if fails else ("PARTIAL" if (warns or run.rejected) else "SUCCESS")
        c.execute(text("UPDATE etl_runs SET finished_at=:f,status=:s,extracted_count=:x,loaded_count=:l,rejected_count=:b WHERE run_id=:r"),
                  {"f": utcnow(), "s": status, "x": run.loaded + run.rejected, "l": run.loaded, "b": run.rejected, "r": run.id})
        for q in run.checks:
            c.execute(text("INSERT INTO quality_results(run_id,dataset_name,check_name,records_checked,records_failed,status,details,checked_at) "
                           "VALUES(:r,:d,:n,:a,:b,:s,:j,:t)"),
                      {"r": run.id, "d": q["dataset"], "n": q["check"], "a": q["checked"], "b": q["failed"], "s": q["status"], "j": q["details"], "t": utcnow()})
    rep = {"run_id": run.id, "status": status, "loaded": run.loaded, "rejected": run.rejected, "checks": run.checks}
    (PROC / "quality_report_extra.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report(rep)
    log.info("Run %s : %s — chargé=%d rejeté=%d (rapport : data/processed/quality_report_extra.md)", run.id, status, run.loaded, run.rejected)


if __name__ == "__main__":
    main()
