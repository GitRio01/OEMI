"""Tests des sources complémentaires. TOUS les jeux ci-dessous sont des FIXTURES FICTIVES générées pour le test,
chargées dans la base jetable `oemi_test` uniquement."""
import json
import os
import sys
import zipfile
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import rasterio
import shapely
from rasterio.transform import from_origin
from shapely.geometry import Point, box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ["DB_NAME"] = "oemi_test"

import collect_extra as ce  # noqa: E402
import load_all as la  # noqa: E402
import load_extra as le  # noqa: E402
from oemi_common import db_engine  # noqa: E402
from sqlalchemy import text  # noqa: E402

COCODY_POLY = json.dumps({"type": "Polygon", "coordinates": [[[-4.0, 5.3], [-3.9, 5.3], [-3.9, 5.4], [-4.0, 5.4], [-4.0, 5.3]]]})


@pytest.fixture(scope="module")
def engine():
    admin = db_engine(database=False)
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text("DROP DATABASE IF EXISTS oemi_test"))
        c.execute(text("CREATE DATABASE oemi_test"))
    e = db_engine()
    la.run_sql_file(e, la.ROOT / "sql" / "01_schema_postgresql.sql")
    la.run_sql_file(e, la.ROOT / "sql" / "04_sources_complementaires.sql")
    with e.begin() as c:
        la.load_anstat(c, la.Run())
        la.set_zone_geometry(c, "CI-ABJ-COCODY", COCODY_POLY, "TEST")
    yield e
    e.dispose()
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text("DROP DATABASE IF EXISTS oemi_test"))


def sub(tmp_path, monkeypatch, name):
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    monkeypatch.setattr(le, "RAW", tmp_path)
    monkeypatch.setattr(la, "REJ", tmp_path)
    return d


# ---------- WorldPop ----------
def test_worldpop_geotiff_loaded_with_utm_and_ratio(engine, tmp_path, monkeypatch):
    d = sub(tmp_path, monkeypatch, "worldpop")
    data = np.full((10, 10), 6900.0, dtype="float32")
    data[0, 0] = 0          # cellule non peuplée : ignorée
    data[1, 1] = -99999     # nodata : ignoré
    with rasterio.open(d / "civ_pop_2021_CON_100m.tif", "w", driver="GTiff", height=10, width=10, count=1, dtype="float32",
                       crs="EPSG:4326", transform=from_origin(-4.0, 5.4, 0.01, 0.01), nodata=-99999) as dst:
        dst.write(data, 1)
    run = la.Run()
    with engine.begin() as c:
        le.load_worldpop(c, run)
        n, sridu, y = c.execute(text("SELECT COUNT(*), MIN(ST_SRID(geom_utm)), MIN(year_ref) FROM population_grille")).one()
    assert n == 98 and sridu == 32630 and y == 2021
    la.run_sql_file(engine, la.ROOT / "sql" / "05_vues_sources_complementaires.sql")
    with engine.begin() as c:
        ratio = c.execute(text("SELECT ratio_worldpop_rgph FROM v_population_grille_zone WHERE zone_code='CI-ABJ-COCODY'")).scalar()
    assert 0.9 < float(ratio) < 1.0          # 98 x 6900 = 676 200 / 692 583


def test_worldpop_rejects_wrong_crs(engine, tmp_path, monkeypatch):
    d = sub(tmp_path, monkeypatch, "worldpop")
    with rasterio.open(d / "civ_pop_2021_CON_100m.tif", "w", driver="GTiff", height=2, width=2, count=1, dtype="float32",
                       crs="EPSG:32630", transform=from_origin(400000, 600000, 100, 100)) as dst:
        dst.write(np.ones((2, 2), dtype="float32"), 1)
    with pytest.raises(ValueError, match="EPSG:4326"):
        with engine.begin() as c:
            le.load_worldpop(c, la.Run())


def test_missing_sources_are_reported_not_invented(engine, tmp_path, monkeypatch):
    monkeypatch.setattr(le, "RAW", tmp_path)
    run = la.Run()
    with engine.begin() as c:
        for fn in (le.load_worldpop, le.load_overture_places, le.load_overture_buildings, le.load_gtfs, le.load_antennes, le.load_indicateurs):
            fn(c, run)
    assert len(run.checks) == 6 and all(q["status"] == "WARNING" and "Non fournie" in q["details"] for q in run.checks)


# ---------- Overture ----------
def places_table():
    n = lambda s: {"primary": s}
    rows = [
        (Point(-3.95, 5.35), "p1", n("Super Test"), {"primary": "supermarket"}, 0.92, ["https://exemple.ci"], [{"freeform": "Rue 1", "locality": "Cocody"}], {"names": n("MarqueX")}),
        (Point(-3.96, 5.36), "p2", n("Pharma Test"), {"primary": "pharmacy"}, 0.8, None, None, None),
        (Point(10.0, 50.0), "p3", n("Hors CI"), {"primary": "supermarket"}, 0.9, None, None, None),       # hors Côte d'Ivoire
        (Point(-3.97, 5.37), "p4", n("Nouvelle taxonomie"), None, 0.7, None, None, None),                   # catégorie absente
    ]
    return pa.table({
        "id": [r[1] for r in rows], "geometry": pa.array([shapely.to_wkb(r[0]) for r in rows], type=pa.binary()),
        "names": pa.array([r[2] for r in rows], type=pa.struct([("primary", pa.string())])),
        "categories": pa.array([r[3] for r in rows], type=pa.struct([("primary", pa.string())])),
        "confidence": [r[4] for r in rows], "websites": pa.array([r[5] for r in rows], type=pa.list_(pa.string())),
        "addresses": pa.array([r[6] for r in rows], type=pa.list_(pa.struct([("freeform", pa.string()), ("locality", pa.string())]))),
        "brand": pa.array([r[7] for r in rows], type=pa.struct([("names", pa.struct([("primary", pa.string())]))])),
    })


def test_overture_category_mapping():
    assert le.overture_category("supermarket") == "commerce_alimentaire"
    assert le.overture_category("grocery_store") == "commerce_alimentaire"
    assert le.overture_category("pharmacy") == "pharmacie"
    assert le.overture_category("elementary_school") == "education"
    assert le.overture_category(None) == "autre"


def test_overture_places_loaded_rejects_foreign_and_assigns_zone(engine, tmp_path, monkeypatch):
    d = sub(tmp_path, monkeypatch, "overture")
    pq.write_table(places_table(), d / "overture_places_pilot.parquet")
    run = la.Run()
    with engine.begin() as c:
        le.load_overture_places(c, run)
        rows = c.execute(text("SELECT overture_id, category, zone_code, brand, website, address_text, ST_SRID(geom_utm) FROM lieux_overture ORDER BY overture_id")).all()
    assert [r[0] for r in rows] == ["p1", "p2", "p4"] and run.rejected == 1
    assert rows[0][1:] == ("commerce_alimentaire", "CI-ABJ-COCODY", "MarqueX", "https://exemple.ci", "Rue 1, Cocody", 32630)
    assert rows[2][1] == "autre"
    # idempotence
    with engine.begin() as c:
        le.load_overture_places(c, la.Run())
        assert c.execute(text("SELECT COUNT(*) FROM lieux_overture")).scalar() == 3


def test_overture_buildings_area_and_source(engine, tmp_path, monkeypatch):
    d = sub(tmp_path, monkeypatch, "overture")
    side = 0.0002
    polys = [box(-3.95, 5.35, -3.95 + side, 5.35 + side), box(-3.94, 5.35, -3.94 + side, 5.35 + side)]
    t = pa.table({"id": ["b1", "b2"], "geometry": pa.array([shapely.to_wkb(p) for p in polys], type=pa.binary()),
                  "class": ["house", None], "subtype": ["residential", None], "height": [None, 6.5],
                  "sources": pa.array([[{"dataset": "Google Open Buildings"}], [{"dataset": "OpenStreetMap"}]],
                                      type=pa.list_(pa.struct([("dataset", pa.string())])))})
    pq.write_table(t, d / "overture_buildings_pilot.parquet")
    with engine.begin() as c:
        le.load_overture_buildings(c, la.Run())
        area, ds, zone = c.execute(text("SELECT area_m2, source_dataset, zone_code FROM batiments_overture WHERE overture_id='b1'")).one()
    expected = side * 111320 * np.cos(np.radians(5.3501)) * side * 110574
    assert abs(float(area) - expected) / expected < 0.02 and ds == "Google Open Buildings" and zone == "CI-ABJ-COCODY"


# ---------- GTFS ----------
def make_gtfs(path, stops_extra=""):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("stops.txt", "stop_id,stop_name,stop_lat,stop_lon\nS1,Arret A,5.350,-3.950\nS2,Arret B,5.351,-3.951\nS3,Hors CI,50.0,10.0\n" + stops_extra)
        z.writestr("routes.txt", "route_id,route_short_name,route_long_name,route_type\nR1,L1,Ligne 1,3\nR2,L2,Ligne 2,3\n")
        z.writestr("trips.txt", "route_id,trip_id\nR1,T1\nR2,T2\n")
        z.writestr("stop_times.txt", "trip_id,stop_id,stop_sequence\nT1,S1,1\nT1,S2,2\nT2,S1,1\n")


def test_gtfs_stops_routes_and_line_counts(engine, tmp_path, monkeypatch):
    d = sub(tmp_path, monkeypatch, "gtfs")
    make_gtfs(d / "gtfs_abidjan.zip")
    run = la.Run()
    with engine.begin() as c:
        le.load_gtfs(c, run)
        rows = c.execute(text("SELECT stop_id, n_lignes, zone_code FROM arrets_transport ORDER BY stop_id")).all()
        assert c.execute(text("SELECT COUNT(*) FROM lignes_transport")).scalar() == 2
    assert rows == [("S1", 2, "CI-ABJ-COCODY"), ("S2", 1, "CI-ABJ-COCODY")] and run.rejected == 1


def test_gtfs_invalid_zip_is_refused(engine, tmp_path, monkeypatch):
    d = sub(tmp_path, monkeypatch, "gtfs")
    for f in d.glob("*.zip"):
        f.unlink()
    with zipfile.ZipFile(d / "faux.zip", "w") as z:
        z.writestr("readme.txt", "pas un GTFS")
    with pytest.raises(ValueError, match="stops.txt"):
        with engine.begin() as c:
            le.load_gtfs(c, la.Run())


# ---------- Antennes ----------
def test_antennes_opencellid_filters_mcc_and_d4d_detects_columns(engine, tmp_path, monkeypatch):
    d = sub(tmp_path, monkeypatch, "opencellid")
    (d / "cell_towers.csv").write_text(
        "radio,mcc,net,area,cell,unit,lon,lat,range,samples,changeable,created,updated,averageSignal\n"
        "LTE,612,3,100,1,0,-3.95,5.35,1500,10,1,0,0,0\nGSM,310,260,1,1,0,-3.95,5.35,500,1,1,0,0,0\nLTE,612,3,100,2,0,-3.96,5.36,900,4,1,0,0,0\n", encoding="utf-8")
    d4 = tmp_path / "d4d"
    d4.mkdir()
    (d4 / "ANT_POS.TSV").write_text("SITE_ID\tLONGITUDE\tLATITUDE\n1\t-3.97\t5.34\n2\t-3.98\t5.33\n", encoding="utf-8")
    with engine.begin() as c:
        le.load_antennes(c, la.Run())
        n_oc = c.execute(text("SELECT COUNT(*) FROM antennes_reseau a JOIN source_catalog s USING(source_id) WHERE s.source_code='OPENCELLID'")).scalar()
        n_d4 = c.execute(text("SELECT COUNT(*) FROM antennes_reseau a JOIN source_catalog s USING(source_id) WHERE s.source_code='D4D_ORANGE_2012'")).scalar()
        status = c.execute(text("SELECT access_status, license_or_terms FROM source_catalog WHERE source_code='D4D_ORANGE_2012'")).one()
    assert n_oc == 2 and n_d4 == 2 and "redistribuer" in status[1]


# ---------- Indicateurs externes ----------
def test_indicateurs_require_provenance(engine, tmp_path, monkeypatch):
    d = sub(tmp_path, monkeypatch, "indicateurs_externes")
    (d / "indicateurs_externes.csv").write_text(
        "source_name,source_url,indicator,commune,zone_code,year,value,unit,notes\n"
        "ARTCI (TEST),https://exemple.ci,penetration_test,Cocody,,2024,\"85,5\",pourcent,fixture\n"
        "ARTCI (TEST),,penetration_test,Marcory,,2024,70,pourcent,sans source -> rejet\n"
        "ARTCI (TEST),https://exemple.ci,penetration_test,Inconnuville,,2024,60,pourcent,commune inconnue\n", encoding="utf-8")
    run = la.Run()
    with engine.begin() as c:
        le.load_indicateurs(c, run)
        rows = c.execute(text("SELECT commune, zone_code, value FROM indicateurs_externes ORDER BY commune")).all()
    assert run.rejected == 1 and len(rows) == 2
    assert rows[0][0] == "Cocody" and rows[0][1] == "CI-ABJ-COCODY" and float(rows[0][2]) == 85.5     # virgule décimale acceptée
    assert rows[1][1] is None and any(q["status"] == "WARNING" for q in run.checks)                   # commune non reconnue conservée


# ---------- Vues d'analyse ----------
def test_context_views_compute_catchment_population_and_competition(engine):
    with engine.begin() as c:
        c.execute(text("DELETE FROM population_grille"))
        c.execute(text("DELETE FROM lieux_osm WHERE osm_id IN (9001, 9002)"))
        sid = c.execute(text("SELECT source_id FROM source_catalog WHERE source_code='ANSTAT_RGPH'")).scalar()
        # 2 cellules à ~500 m du supermarché, 1 cellule à ~3 km
        for lon, lat, pop in [(-3.9500, 5.3545, 100), (-3.9500, 5.3455, 50), (-3.9500, 5.3770, 1000)]:
            c.execute(text("INSERT INTO population_grille(source_id,year_ref,pop,geom) VALUES(:s,2021,:p,ST_SetSRID(ST_MakePoint(:x,:y),4326))"), dict(s=sid, p=pop, x=lon, y=lat))
        c.execute(text("UPDATE population_grille SET geom_utm=ST_Transform(geom,32630)"))
        c.execute(text("DELETE FROM arrets_transport WHERE feed_code='fixture_vue'"))
        c.execute(text("INSERT INTO arrets_transport(feed_code,stop_id,stop_name,geom,geom_utm,source_id) VALUES('fixture_vue','V1','Arret proche',"
                       "ST_SetSRID(ST_MakePoint(-3.9505,5.3505),4326),ST_Transform(ST_SetSRID(ST_MakePoint(-3.9505,5.3505),4326),32630),:s)"), dict(s=sid))
        for oid, lon, lat in [(9001, -3.95, 5.35), (9002, -3.955, 5.352)]:   # 2 supermarchés distants d'~600 m
            c.execute(text("""INSERT INTO lieux_osm(osm_id,osm_type,name,category,shop,latitude,longitude,zone_code,geom,source_id,collected_at)
                              VALUES(:i,'node','SM','commerce_alimentaire','supermarket',:la,:lo,'CI-ABJ-COCODY',ST_SetSRID(ST_MakePoint(:lo,:la),4326),:s,now())"""),
                      dict(i=oid, la=lat, lo=lon, s=sid))
    la.run_sql_file(engine, la.ROOT / "sql" / "05_vues_sources_complementaires.sql")
    with engine.begin() as c:
        row = c.execute(text("SELECT pop_1km, pop_2km, arrets_500m, autres_supermarches_1km FROM v_supermarches_contexte WHERE osm_id=9001")).one()
        assert int(row[0]) == 150 and int(row[1]) == 150 and row[2] >= 1 and row[3] == 1   # 1000 hab. à ~3 km exclus ; 1 concurrent
        zf = c.execute(text("SELECT n_supermarches_osm, pop_worldpop, n_arrets FROM v_zone_features WHERE zone_code='CI-ABJ-COCODY'")).one()
        assert zf[0] >= 2 and zf[1] is not None and zf[2] is not None
        run = la.Run()
        le.post_checks(c, run)
        assert any(q["dataset"] == "osm_vs_overture" for q in run.checks)
        assert c.execute(text("SELECT COUNT(*) FROM v_concordance_osm_overture")).scalar() >= 2


# ---------- collect_extra ----------
def test_collect_validators_and_html_rejection(tmp_path):
    tif = tmp_path / "a.tif"
    tif.write_bytes(b"II*\x00rest")
    z = tmp_path / "a.zip"
    z.write_bytes(b"PK\x03\x04rest")
    assert ce.is_tiff(tif) and not ce.is_tiff(z) and ce.is_zip(z) and not ce.is_zip(tif)
    fake = mock.Mock(status_code=200)
    fake.__enter__ = lambda s: s
    fake.__exit__ = lambda *a: None
    fake.iter_content = lambda n: [b"<html>erreur 200 deguisee</html>"]
    with mock.patch.object(ce.requests, "get", return_value=fake):
        assert ce.fetch("https://exemple.test/x.tif", tmp_path / "x.tif", ce.is_tiff) is False
    assert not (tmp_path / "x.tif").exists()


def test_plain_geometry_converts_extension_column():
    t = pa.table({"geometry": pa.array([shapely.to_wkb(Point(1, 2))], type=pa.binary()), "id": ["a"]})
    out = ce.plain_geometry(t)
    assert out.schema.field("geometry").type == pa.binary()


# ---------- Régressions signalées sur données réelles (v3.3) ----------
def test_long_overture_address_and_duplicate_ids_in_same_file(engine, tmp_path, monkeypatch):
    """Adresse > 500 caractères (échec réel 'valeur trop longue') et même id présent deux fois dans le fichier."""
    d = sub(tmp_path, monkeypatch, "overture")
    t = places_table()
    long_addr = "A" * 900
    t2 = pa.table({
        "id": ["long1", "long1"], "geometry": pa.array([shapely.to_wkb(Point(-3.95, 5.35))] * 2, type=pa.binary()),
        "names": pa.array([{"primary": "X"}, {"primary": "X bis"}], type=pa.struct([("primary", pa.string())])),
        "categories": pa.array([{"primary": "supermarket"}] * 2, type=pa.struct([("primary", pa.string())])),
        "confidence": [0.9, 0.9], "websites": pa.array([None, None], type=pa.list_(pa.string())),
        "addresses": pa.array([[{"freeform": long_addr, "locality": "Cocody"}]] * 2, type=pa.list_(pa.struct([("freeform", pa.string()), ("locality", pa.string())]))),
        "brand": pa.array([None, None], type=pa.struct([("names", pa.struct([("primary", pa.string())]))])),
    })
    pq.write_table(pa.concat_tables([t.select(t2.column_names), t2]), d / "overture_places_pilot.parquet")
    with engine.begin() as c:
        le.load_overture_places(c, la.Run())
        n, mx, name = c.execute(text("SELECT COUNT(*), MAX(LENGTH(address_text)), MAX(name) FILTER (WHERE overture_id='long1') FROM lieux_overture")).one()
    assert mx > 900 and name == "X bis"          # le dernier doublon gagne, aucune erreur


def test_is_wgs84_tolerates_missing_proj_database():
    class FakeCrs:
        def __init__(self, wkt, fail=True):
            self.wkt, self.fail = wkt, fail
        def to_epsg(self):
            if self.fail:
                raise RuntimeError("proj.db contains DATABASE.LAYOUT.VERSION.MINOR = 2")
            return 4326
        def to_wkt(self):
            return self.wkt
    geog = 'GEOGCS["WGS 84",DATUM["World Geodetic System 1984"],UNIT["degree",0.0174532925199433]]'
    assert le.is_wgs84(FakeCrs(geog)) is True                       # to_epsg() en échec -> repli sur le WKT (cas réel de l'utilisateur)
    assert le.is_wgs84(FakeCrs('PROJCS["WGS 84 / UTM zone 30N",UNIT["metre",1]]')) is False
    assert le.is_wgs84(None) is False


def test_proj_variables_removed_for_this_process():
    assert "PROJ_LIB" not in os.environ and "GDAL_DATA" not in os.environ


def test_parse_buildings_is_linear_time():
    import time
    n = 60000
    rng = np.random.default_rng(1)
    lon, lat = rng.uniform(-4.04, -3.90, n), rng.uniform(5.26, 5.45, n)
    t = pa.table({"id": [f"i{i}" for i in range(n)], "geometry": pa.array(shapely.to_wkb(shapely.box(lon, lat, lon + 1e-4, lat + 1e-4)), type=pa.binary()),
                  "class": ["house"] * n})
    t0 = time.time()
    good, bad = le.parse_buildings(t)
    assert len(good) == n and time.time() - t0 < 5          # l'ancienne version mettait des minutes (temps quadratique)
