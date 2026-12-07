"""Tests des routes IPET et zones sans Neon : SQLite en mémoire, les requêtes PostGIS sont substituées."""
import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from backend import db, main, zones


def _base(monkeypatch):
    moteur = create_engine("sqlite://")
    monkeypatch.setattr(db, "engine", lambda: moteur)
    return moteur


def test_routes_enregistrees():
    chemins = {r.path for r in main.app.routes}
    assert {"/api/ipet", "/api/metiers", "/api/metiers/zones", "/api/implantation", "/api/implantation/familles"} <= chemins
    assert not any(p.startswith("/api/zones") for p in chemins)


def test_ipet_vide_renvoie_mesures_brutes(monkeypatch):
    def faux_rows(sql, **p):
        if "max(periode)" in sql:
            return [{"periode": None}]
        return [{"departement": "ABIDJAN", "sous_prefecture": "COCODY", "population_total": 100}]
    monkeypatch.setattr(main, "rows", faux_rows)
    r = TestClient(main.app).get("/api/ipet")
    assert r.status_code == 200
    j = r.json()
    assert j["calcule"] is False and j["unites"][0]["sous_prefecture"] == "COCODY" and j["synthetique"] is True


def test_ipet_calcule(monkeypatch):
    def faux_rows(sql, **p):
        if "max(periode)" in sql:
            return [{"periode": "2026-01-01"}]
        if "flux_ipet_parametres" in sql:
            return [{"dimension": "demographie", "poids": 0.2, "commentaire": None}]
        return [{"sous_prefecture": "COCODY", "ipet": 80.0, "rang": 1, "version_modele": "v1"}]
    monkeypatch.setattr(main, "rows", faux_rows)
    j = TestClient(main.app).get("/api/ipet").json()
    assert j["calcule"] is True and j["unites"][0]["rang"] == 1 and j["poids"][0]["dimension"] == "demographie"


def test_base_absente_503(monkeypatch):
    _base(monkeypatch)
    assert TestClient(main.app).get("/api/metiers").status_code == 503
    assert TestClient(main.app).get("/api/ipet").status_code == 503


def test_borne():
    assert zones._borne(5000, 1, 600) == 600 and zones._borne(-3, 1, 600) == 1


def test_metiers_route(monkeypatch):
    monkeypatch.setattr(main, "rows", lambda sql, **p: [{"famille": "alimentation", "metier": "convenience", "n": 3}])
    j = TestClient(main.app).get("/api/metiers", params={"zone_code": "CI-ABJ-ABOBO"}).json()
    assert j["zone_code"] == "CI-ABJ-ABOBO" and j["metiers"][0]["n"] == 3


def test_implantation_par_zone_et_par_famille(monkeypatch):
    vus = []
    def faux_rows(sql, **p):
        vus.append(p)
        return [{"famille": "sante", "potentiel": 80.0, "niveau": "fort"}]
    monkeypatch.setattr(main, "rows", faux_rows)
    c = TestClient(main.app)
    j = c.get("/api/implantation", params={"zone_code": "CI-ABJ-ABOBO"}).json()
    assert j["resultats"][0]["niveau"] == "fort" and vus[-1] == {"z": "CI-ABJ-ABOBO"} and "rentabilité" in j["note"]
    c.get("/api/implantation", params={"famille": "sante"})
    assert vus[-1] == {"f": "sante"}


def test_implantation_sans_parametre_422(monkeypatch):
    monkeypatch.setattr(main, "rows", lambda sql, **p: [])
    assert TestClient(main.app).get("/api/implantation").status_code == 422
