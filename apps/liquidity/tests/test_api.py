"""Tests sans base de données : routes exposées, conversion des NaN, erreur 503 si une table manque."""
import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from backend import db, main


def test_routes_de_ce_projet_seulement():
    chemins = {r.path for r in main.app.routes}
    assert "/api/liquidity/metrics" in chemins
    assert "/api/health" in chemins
    assert not any(p.startswith("/api/flux") for p in chemins)


def test_rows_convertit_nan_en_null(monkeypatch):
    moteur = create_engine("sqlite://")
    pd.DataFrame({"a": [1.0, None]}).to_sql("t", moteur, index=False)
    monkeypatch.setattr(db, "engine", lambda: moteur)
    assert main.rows("SELECT a FROM t ORDER BY rowid") == [{"a": 1.0}, {"a": None}]


def test_table_absente_donne_503(monkeypatch):
    monkeypatch.setattr(db, "engine", lambda: create_engine("sqlite://"))
    r = TestClient(main.app).get("/api/liquidity/urban/dates")
    assert r.status_code == 503
    assert "indisponibles" in r.json()["detail"]
