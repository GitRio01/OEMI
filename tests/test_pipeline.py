"""Tests du pipeline Membre 1. Les jeux OSM/enquêtes ci-dessous sont des FIXTURES DE TEST (fictives),
chargées uniquement dans une base jetable `oemi_test` — jamais dans la base `oemi`."""
import json
import os
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ["DB_NAME"] = "oemi_test"

import extract_anstat as ea  # noqa: E402
import load_all as la  # noqa: E402
from oemi_common import db_engine, osm_category  # noqa: E402
from sqlalchemy import text  # noqa: E402

SNAP = ea.SNAPSHOT.read_text(encoding="utf-8")


# ---------- analyseur ANStat (données officielles) ----------
def test_parser_extracts_14_units_and_3_totals():
    rows, rejected = ea.parse_text(SNAP)
    assert not rejected
    assert len([k for k in rows if not k.startswith("TOTAL")]) == 14
    assert {"TOTAL_VILLE", "TOTAL_SP", "TOTAL_DISTRICT"} <= set(rows)


@pytest.mark.parametrize("unit,total,male,female,hh", [
    ("COCODY", 692583, 330016, 362566, 169438),
    ("PLATEAU", 7186, 3635, 3551, 1584),          # cas ambigu : 3 551 3 635 7 186 ...
    ("ABOBO", 1340083, 680422, 659661, 280206),
    ("BINGERVILLE", 204656, 101397, 103259, 46607),  # seul cas avec plus de femmes que d'hommes (ratio 98)
])
def test_parser_values_match_official_table(unit, total, male, female, hh):
    r = ea.parse_text(SNAP)[0][unit]
    assert (r["total"], r["male"], r["female"], r["households"]) == (total, male, female, hh)


def test_parser_rejects_inconsistent_row_instead_of_guessing():
    bad = "COCODY 362 566 330 016 692 999 91 169 438 4.1"   # total falsifié
    _, rejected = ea.parse_text(bad)
    assert rejected and "ambigu ou incohérent" in rejected[0]["reason"]


# ---------- catégories OSM ----------
def test_osm_categories():
    assert osm_category({"shop": "supermarket"}) == "commerce_alimentaire"
    assert osm_category({"amenity": "marketplace"}) == "marche"
    assert osm_category({"amenity": "pharmacy"}) == "pharmacie"
    assert osm_category({"highway": "primary"}) == "voirie_principale"
    assert osm_category({"highway": "bus_stop"}) == "transport"


# ---------- chargeurs (base jetable) ----------
@pytest.fixture(scope="module")
def engine():
    admin = db_engine(database=False)
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='oemi_test' AND pid <> pg_backend_pid()"))
        c.execute(text("DROP DATABASE IF EXISTS oemi_test"))
        c.execute(text("CREATE DATABASE oemi_test"))
    e = db_engine()
    la.run_sql_file(e, la.ROOT / "sql" / "01_schema_postgresql.sql")
    yield e
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='oemi_test' AND pid <> pg_backend_pid()"))
        c.execute(text("DROP DATABASE IF EXISTS oemi_test"))


def test_load_anstat_then_osm_dedup_and_invalid_coords(engine, tmp_path, monkeypatch):
    run = la.Run()
    with engine.begin() as c:
        la.load_anstat(c, run)
        n = c.execute(text("SELECT COUNT(*) FROM population_territoriale")).scalar()
        assert n == 14
    osm = tmp_path / "osm"
    osm.mkdir()
    els = [  # FIXTURE FICTIVE
        {"type": "node", "id": 1, "lat": 5.35, "lon": -3.99, "tags": {"shop": "supermarket", "name": "Test"}},
        {"type": "node", "id": 1, "lat": 5.35, "lon": -3.99, "tags": {"shop": "supermarket", "name": "Test"}},  # doublon
        {"type": "node", "id": 2, "lat": 95.0, "lon": -3.99, "tags": {"amenity": "bank"}},                       # latitude invalide
        {"type": "way", "id": 3, "center": {"lat": 5.30, "lon": -3.98}, "tags": {"highway": "primary"}},
    ]
    (osm / "osm_CI-ABJ-COCODY_20261105T000000Z.json").write_text(
        json.dumps({"query_place": "Cocody, Abidjan", "retrieved_at": "20261105T000000Z", "elements": els}), encoding="utf-8")
    monkeypatch.setattr(la, "RAW", tmp_path)
    monkeypatch.setattr(la, "REJ", tmp_path)
    run = la.Run()
    with engine.begin() as c:
        la.load_osm(c, run)
        assert c.execute(text("SELECT COUNT(*) FROM lieux_osm")).scalar() == 2   # 1 doublon + 1 invalide écartés
    assert run.rejected == 1
    assert any(q["check"] == "doublons_osm_id" and q["failed"] == 1 for q in run.checks)


def test_orange_file_blocked_without_authorization(engine, tmp_path, monkeypatch):
    monkeypatch.setattr(la, "REJ", tmp_path)
    f = tmp_path / "orange_aggregated.csv"
    pd.DataFrame({"zone_code": ["CI-ABJ-COCODY"], "period_start": ["2026-01-01 00:00"],
                  "period_end": ["2026-01-01 01:00"], "visitors_estimate": [10]}).to_csv(f, index=False)
    monkeypatch.setenv("ORANGE_DATA_AUTHORIZED", "false")
    run = la.Run()
    with engine.begin() as c:
        la.load_mobility(c, run, f, "ORANGE_AGG", "Orange", "OBSERVED_AGGREGATED", orange=True)
        assert c.execute(text("SELECT COUNT(*) FROM mobilite_agregee WHERE data_status='OBSERVED_AGGREGATED'")).scalar() == 0
    assert run.checks[-1]["status"] == "FAIL"


def test_mobility_rejects_unknown_zone_and_bad_period(engine, tmp_path, monkeypatch):
    monkeypatch.setattr(la, "REJ", tmp_path)
    f = tmp_path / "m.csv"
    pd.DataFrame({"zone_code": ["CI-ABJ-COCODY", "ZONE-INCONNUE", "CI-ABJ-COCODY"],
                  "period_start": ["2026-01-01 00:00"] * 3,
                  "period_end": ["2026-01-01 01:00", "2026-01-01 01:00", "2025-12-31 23:00"],
                  "visitors_estimate": [10, 10, 10]}).to_csv(f, index=False)
    run = la.Run()
    with engine.begin() as c:
        la.load_mobility(c, run, f, "SYN_MOB", "Synth", "SYNTHETIC")
        assert c.execute(text("SELECT COUNT(*) FROM mobilite_agregee")).scalar() == 1
    assert run.rejected == 2


def test_survey_with_personal_column_is_refused(engine, tmp_path, monkeypatch):
    d = tmp_path / "field_surveys"
    d.mkdir()
    pd.DataFrame({"observation_code": ["a"], "observed_at": ["2026-01-01"], "commune": ["Cocody"],
                  "observation_type": ["comptage"], "telephone": ["0102030405"]}).to_csv(d / "field_surveys.csv", index=False)
    monkeypatch.setattr(la, "RAW", tmp_path)
    with pytest.raises(ValueError, match="personnelles"):
        with engine.begin() as c:
            la.load_surveys(c, la.Run())


# ---------- PostGIS / types PostgreSQL ----------
def test_postgis_enabled_and_zone_flags_are_boolean(engine):
    with engine.begin() as c:
        assert c.execute(text("SELECT PostGIS_Version()")).scalar()
        run = la.Run()
        la.load_anstat(c, run)  # échouait avant correction : is_pilot booléen reçu comme entier
        pil = c.execute(text("SELECT COUNT(*) FROM zones_geographiques WHERE is_pilot")).scalar()
        assert pil == 3


def test_osm_points_get_postgis_geometry_srid_4326(engine):
    with engine.begin() as c:
        row = c.execute(text("SELECT ST_SRID(geom), ST_X(geom), ST_Y(geom) FROM lieux_osm WHERE osm_id=1")).one()
    assert row[0] == 4326 and abs(row[1] + 3.99) < 1e-6 and abs(row[2] - 5.35) < 1e-6


def test_zone_geometry_from_geojson_is_valid_and_has_area(engine):
    gj = json.dumps({"type": "Polygon", "coordinates": [[[-4.0, 5.3], [-3.9, 5.3], [-3.9, 5.4], [-4.0, 5.4], [-4.0, 5.3]]]})
    with engine.begin() as c:
        assert la.set_zone_geometry(c, "CI-ABJ-COCODY", gj, "TEST") == 1
        ok, srid, area = c.execute(text("SELECT ST_IsValid(geom), ST_SRID(geom), ST_Area(geom::geography)/1e6 "
                                        "FROM zones_geographiques WHERE zone_code='CI-ABJ-COCODY'")).one()
        assert ok and srid == 4326 and 100 < area < 130          # ~0,1° x 0,1° ≈ 122 km2
        # un 2e appel « seulement si vide » ne doit rien écraser
        assert la.set_zone_geometry(c, "CI-ABJ-COCODY", gj, "AUTRE", only_if_null=True) == 0
        run = la.Run()
        la.spatial_checks(c, run)
        assert any(q["check"] == "géométries_valides_ST_IsValid" and q["status"] == "PASS" for q in run.checks)
        # le point OSM n°1 (5,35 ; -3,99) est dans ce carré
        assert any(q["check"] == "objets_OSM_dans_leur_zone" for q in run.checks)


def test_public_assets_nan_become_null_and_bad_wkt_rejected(engine, tmp_path, monkeypatch):
    d = tmp_path / "open_portals"
    d.mkdir()
    pd.DataFrame({"external_id": ["m1", "m2", "m3"], "asset_type": ["marche"] * 3, "commune": ["Cocody"] * 3,
                  "latitude": [5.36, None, 5.40], "longitude": [-3.98, None, -3.97],
                  "geom_wkt": [None, None, "POLYGON((oups"]}).to_csv(d / "public_assets.csv", index=False)
    monkeypatch.setattr(la, "RAW", tmp_path)
    monkeypatch.setattr(la, "REJ", tmp_path)
    run = la.Run()
    with engine.begin() as c:
        la.load_public_assets(c, run)
        rows = c.execute(text("SELECT external_id, latitude, geom IS NULL FROM equipements_publics ORDER BY external_id")).all()
    assert run.rejected == 1                                  # WKT invalide
    assert [r[0] for r in rows] == ["m1", "m2"]
    assert rows[1][1] is None and rows[1][2] is True           # NaN -> NULL (et non 'NaN'), pas de géométrie
    assert rows[0][2] is False                                 # point construit depuis lat/lon


def test_one_failing_family_does_not_abort_the_others(engine):
    def boom(conn, run):
        conn.execute(text("SELECT 1/0"))
    run = la.Run()
    with engine.begin() as c:
        la.safe(c, run, "famille_cassee", boom)
        assert c.execute(text("SELECT COUNT(*) FROM population_territoriale")).scalar() == 14  # la transaction reste utilisable
    assert run.checks[-1]["status"] == "FAIL"


def test_explain_db_error_gives_actionable_messages():
    assert "DB_PASSWORD" in la.explain_db_error(Exception("password authentication failed for user"))
    assert "service" in la.explain_db_error(Exception("connection refused"))
    assert "Stack Builder" in la.explain_db_error(Exception('could not open extension control file postgis.control'))


def test_osm_boundary_from_nominatim_fills_missing_zone_geometry(engine, tmp_path, monkeypatch):
    osm = tmp_path / "osm"
    osm.mkdir()
    poly = {"type": "Polygon", "coordinates": [[[-4.01, 5.28], [-3.96, 5.28], [-3.96, 5.33], [-4.01, 5.33], [-4.01, 5.28]]]}
    (osm / "osm_CI-ABJ-MARCORY_20261105T000000Z.json").write_text(json.dumps(  # FIXTURE FICTIVE
        {"query_place": "Marcory, Abidjan", "retrieved_at": "20261105T000000Z", "boundary_geojson": poly,
         "elements": [{"type": "node", "id": 10, "lat": 5.30, "lon": -3.98, "tags": {"amenity": "pharmacy"}}]}), encoding="utf-8")
    monkeypatch.setattr(la, "RAW", tmp_path)
    monkeypatch.setattr(la, "REJ", tmp_path)
    with engine.begin() as c:
        la.load_osm(c, la.Run())
        src, ok = c.execute(text("SELECT geom_source, ST_IsValid(geom) FROM zones_geographiques WHERE zone_code='CI-ABJ-MARCORY'")).one()
    assert src == "OSM_NOMINATIM" and ok


def test_osm_tag_views_extract_text_and_links(engine, tmp_path, monkeypatch):
    osm = tmp_path / "osm"
    osm.mkdir()
    els = [  # FIXTURE FICTIVE
        {"type": "node", "id": 100, "lat": 5.36, "lon": -3.98, "tags": {
            "shop": "supermarket", "name": "Super Test", "brand": "MarqueX", "opening_hours": "Mo-Su 08:00-21:00",
            "website": "https://exemple.ci", "wikipedia": "fr:Super Test", "source": "survey", "addr:street": "Rue 1"}},
        {"type": "node", "id": 101, "lat": 5.37, "lon": -3.97, "tags": {"shop": "supermarket"}},
    ]
    (osm / "osm_CI-ABJ-ABOBO_20261105T000000Z.json").write_text(
        json.dumps({"query_place": "Abobo", "retrieved_at": "20261105T000000Z", "elements": els}), encoding="utf-8")
    monkeypatch.setattr(la, "RAW", tmp_path)
    monkeypatch.setattr(la, "REJ", tmp_path)
    with engine.begin() as c:
        la.load_osm(c, la.Run())
    la.run_sql_file(engine, la.ROOT / "sql" / "02_views.sql")
    la.run_sql_file(engine, la.ROOT / "sql" / "03_osm_detail.sql")
    with engine.begin() as c:
        brand, hours, site, has_site = c.execute(text(
            "SELECT brand, opening_hours, website, has_website FROM v_osm_detail WHERE osm_id=100")).one()
        assert (brand, hours, site, has_site) == ("MarqueX", "Mo-Su 08:00-21:00", "https://exemple.ci", True)
        assert c.execute(text("SELECT has_website FROM v_osm_detail WHERE osm_id=101")).scalar() is False
        pct = c.execute(text("SELECT pct_nom FROM v_osm_qualite_tags WHERE zone_code='CI-ABJ-ABOBO' AND category='commerce_alimentaire'")).scalar()
        assert float(pct) == 50.0
        n, hab = c.execute(text("SELECT n_supermarches, hab_par_supermarche FROM v_concurrence_supermarche WHERE zone_code='CI-ABJ-ABOBO'")).one()
        assert n == 2 and int(hab) == 670042  # 1 340 083 / 2 = 670 041,5 arrondi


def test_filter_inventory_keeps_only_relevant_ci_resources(tmp_path, monkeypatch):
    import filter_inventory as fi
    d = tmp_path / "open_portals"
    d.mkdir()
    pd.DataFrame([  # FIXTURE FICTIVE
        {"portal": "HDX", "title": "Côte d'Ivoire - Subnational Administrative Boundaries", "org": "OCHA", "license": "CC-BY", "format": "geojson", "url": "u1", "dataset_page": "p1", "modified": ""},
        {"portal": "HDX", "title": "Kenya - Population statistics", "org": "X", "license": "", "format": "csv", "url": "u2", "dataset_page": "p2", "modified": ""},
        {"portal": "HDX", "title": "Côte d'Ivoire population by commune", "org": "X", "license": "", "format": "pdf", "url": "u3", "dataset_page": "p3", "modified": ""},
    ]).to_csv(d / "inventaire_open_data_20261106T000000Z.csv", index=False)
    monkeypatch.setattr(fi, "RAW", tmp_path)
    fi.main.__globals__["RAW"] = tmp_path
    monkeypatch.setattr(sys, "argv", ["filter_inventory"])
    fi.main()
    out = pd.read_csv(d / "inventaire_filtre.csv")
    assert list(out.url) == ["u1"]            # u2 : autre pays ; u3 : PDF non exploitable automatiquement
