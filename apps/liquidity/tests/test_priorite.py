"""Tests sans base de données des écrans « priorité » (modèle de Yeo) : routes, paramètres transmis, 404 si aucune ligne."""
from datetime import date

from fastapi.testclient import TestClient

from backend import main


def faux_rows(reponses):
    """Remplace main.rows : renvoie la réponse dont la clé figure dans la requête SQL et garde les paramètres reçus."""
    appels = []

    def f(sql, **params):
        appels.append((sql, params))
        for cle, rep in reponses.items():
            if cle in sql:
                return rep
        return []
    f.appels = appels
    return f


def test_routes_exposees():
    chemins = {r.path for r in main.app.routes}
    for p in ("/api/liquidity/priorite/dates", "/api/liquidity/priorite/classement", "/api/liquidity/priorite/point/{point_id}",
              "/api/liquidity/priorite/facteurs", "/api/liquidity/priorite/recommandations", "/api/liquidity/ips-zones", "/api/liquidity/modele"):
        assert p in chemins


def test_classement_transmet_les_filtres(monkeypatch):
    f = faux_rows({"FROM resultats.liquidity_priorite": [{"point_id": "ABJ-0027", "priority_rank": 1, "p_rupture": 0.48}]})
    monkeypatch.setattr(main, "rows", f)
    r = TestClient(main.app).get("/api/liquidity/priorite/classement", params={"jour": "2026-11-30", "horizon": 3, "zone": "soubre"})
    assert r.status_code == 200 and r.json()[0]["point_id"] == "ABJ-0027"
    sql, p = f.appels[0]
    assert "ORDER BY priority_rank" in sql
    assert p["j"] == date(2026, 11, 30) and p["h"] == 3 and p["z"] == "soubre"


def test_classement_vide_donne_404(monkeypatch):
    monkeypatch.setattr(main, "rows", faux_rows({}))
    assert TestClient(main.app).get("/api/liquidity/priorite/classement", params={"jour": "2026-01-01"}).status_code == 404


def test_point_inconnu_donne_404_et_connu_renvoie_la_serie(monkeypatch):
    monkeypatch.setattr(main, "rows", faux_rows({}))
    assert TestClient(main.app).get("/api/liquidity/priorite/point/XXX").status_code == 404
    monkeypatch.setattr(main, "rows", faux_rows({"priority_score": [{"date": "2026-10-06", "p_rupture": 0.1}]}))
    r = TestClient(main.app).get("/api/liquidity/priorite/point/ABJ-0001", params={"horizon": 7})
    assert r.json()["point_id"] == "ABJ-0001" and len(r.json()["serie"]) == 1


def test_dates_assemble_horizons_et_zones(monkeypatch):
    def f(sql, **p):
        if "MIN(date)" in sql:
            return [{"min": "2026-10-06", "max": "2026-11-30", "points": 135, "statut": "SYNTHETIC", "version": "x"}]
        if "horizon_days AS h" in sql:
            return [{"h": 1}, {"h": 3}, {"h": 7}]
        return [{"z": "abidjan"}, {"z": "korhogo"}]
    monkeypatch.setattr(main, "rows", f)
    r = TestClient(main.app).get("/api/liquidity/priorite/dates").json()
    assert r["horizons"] == [1, 3, 7] and r["zones"] == ["abidjan", "korhogo"] and r["points"] == 135


def test_modele_est_un_dictionnaire_nom_contenu(monkeypatch):
    monkeypatch.setattr(main, "rows", faux_rows({"liquidity_modele_meta": [{"nom": "ips_meta", "contenu": "{}"}, {"nom": "fiche_reco_y6", "contenu": "# x"}]}))
    assert TestClient(main.app).get("/api/liquidity/modele").json() == {"ips_meta": "{}", "fiche_reco_y6": "# x"}
