"""Domaine 4 : calculs d'économie locale, collectivité et validation (données synthétiques, sans base)."""
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend import economie as e
from backend import main as m


def hexagones(n=60, seed=1):
    r = np.random.default_rng(seed)
    com = np.array(["Abobo", "Cocody", "Plateau", "Marcory"])[np.arange(n) % 4]
    pres = r.integers(30, 5000, n).astype(float)
    d = pd.DataFrame({"h3": [f"h{i}" for i in range(n)], "commune": com, "lat": 5.3 + r.random(n) * 0.1, "lon": -4.05 + r.random(n) * 0.1,
                      "estim_recalibree": pres, "estim_france": pres * 1.4, "presence_reelle": pres * 1.02,
                      "masque_confidentialite": pres < 50, "residents_presents": pres * 0.6, "navetteurs": pres * 0.3, "visiteurs": pres * 0.08,
                      "transfrontaliers": pres * 0.02, "om_retraits_nb": pres * 0.2, "om_paiements_marchands_nb": pres * r.random(n) * 0.3,
                      "om_volume_fcfa": pres * 9000})
    raw = 0.6 * d.om_paiements_marchands_nb.rank(pct=True) + 0.4 * d.om_volume_fcfa.rank(pct=True)
    d["indice_activite"] = 100 * raw.rank(pct=True)
    return d


def points(d, k):
    r = np.random.default_rng(2)
    i = r.integers(0, len(d), k)
    return pd.DataFrame({"lat": d.lat.to_numpy()[i], "lon": d.lon.to_numpy()[i]})


def test_masques_jamais_diffuses():
    d = hexagones()
    h = e.calc_hexagones(d, points(d, 30), None)
    assert not h.h3.isin(d[d.masque_confidentialite].h3).any() and len(h) == (~d.masque_confidentialite).sum()


def test_besoin_monte_quand_l_offre_manque():
    d = hexagones()
    d.loc[d.h3 == "h5", ["om_retraits_nb", "om_paiements_marchands_nb", "estim_recalibree", "masque_confidentialite"]] = [9000, 9000, 4000, False]
    pts = pd.DataFrame({"lat": d.lat.to_numpy()[:40], "lon": d.lon.to_numpy()[:40]})
    pts = pts[d.h3.iloc[:40].ne("h5").to_numpy()]               # aucun point sur h5
    h = e.calc_hexagones(d, pts, None).set_index("h3")
    assert h.loc["h5", "besoin"] >= 50 and h.besoin.between(0, 100).all()


def test_opportunite_baisse_avec_la_concurrence():
    d = hexagones()
    lieux = pd.DataFrame({"lat": [d.lat[1]] * 50, "lon": [d.lon[1]] * 50, "amenity": [None] * 50, "shop": ["supermarket"] * 50})
    h = e.calc_hexagones(d, None, lieux).set_index("h3")
    assert h.score_opportunite.between(0, 100).all() and h.n_commerces.sum() > 0


def test_communes_et_rgph():
    d = hexagones()
    h = e.calc_hexagones(d, points(d, 30), None)
    rg = pd.DataFrame({"sous_prefecture": ["ABOBO", "COCODY", "PLATEAU", "MARCORY"], "population_total": [1_000_000, 500_000, 10_000, 250_000]})
    c = e.calc_communes(d, h, rg)
    assert set(c.commune) == {"Abobo", "Cocody", "Plateau", "Marcory"} and c.population_rgph.notna().all()
    assert (c.besoins.map(len) >= 1).all() and c.score_activite.between(0, 100).all()


def test_rapprochement_noms_avec_accents():
    assert e._norm("Adjamé") == e._norm("ADJAME") == "ADJAME"
    assert e._norm("Port-Bouët") == e._norm("PORT BOUET")


def test_validation_rgph():
    res = pd.DataFrame({"commune": ["Abobo", "Cocody", "Plateau", "Marcory", "Zzz"], "residents_moy": [900, 500, 40, 260, 5]})
    rg = pd.DataFrame({"sous_prefecture": ["ABOBO", "COCODY", "PLATEAU", "MARCORY"], "population_total": [1_000_000, 500_000, 10_000, 250_000]})
    v = e.calc_validation_rgph(res, rg)
    assert v["ok"] and v["spearman"] == pytest.approx(1.0) and v["non_rapprochees"] == ["Zzz"]
    assert not e.calc_validation_rgph(res, None)["ok"]
    assert not e.calc_validation_rgph(res, rg.iloc[:1])["ok"]


def test_validation_prevision_et_redressement():
    dates = pd.date_range("2026-06-01", periods=20).strftime("%Y-%m-%d")
    pc = pd.DataFrame({"date": list(dates) * 2, "commune": ["A"] * 20 + ["B"] * 20, "observe": 100.0, "prevu": 105.0, "naif": 130.0})
    s = pc.groupby("date")[["observe", "prevu", "naif"]].sum().reset_index()
    v = e.calc_validation_prevision(s, pc)
    assert v["mape_modele"] == pytest.approx(0.05) and v["mape_naif"] == pytest.approx(0.30) and v["gain"] > 0.8 and len(v["communes"]) == 2
    p = pd.DataFrame({"date": list(dates) * 2, "commune": ["A"] * 20 + ["B"] * 20, "estim_recalibree": np.linspace(100, 200, 40),
                      "estim_france": np.linspace(140, 280, 40), "presence_reelle": np.linspace(101, 202, 40)})
    pj = p.groupby("date")[["estim_recalibree", "estim_france", "presence_reelle"]].sum().reset_index()
    r = e.calc_validation_redressement(pj, p)
    assert r["mape_redresse"] < 0.02 < r["mape_france"] and r["correlation"] > 0.99


def test_endpoints(monkeypatch):
    d = hexagones()

    def faux_rows(sql, **p):
        if "SUM(population_total)" in sql:
            return [{"n": 29_000_000}]
        if "points_om" in sql:
            return points(d, 20).to_dict("records")
        if "lieux_osm" in sql:
            return [{"lat": 5.31, "lon": -4.0, "category": "banque", "amenity": "bank", "shop": None}, {"lat": 5.32, "lon": -4.01, "category": "commerce_alimentaire", "amenity": None, "shop": None}]
        if "rgph_population_2021" in sql:
            return [{"sous_prefecture": "ABOBO", "population_total": 1_000_000}, {"sous_prefecture": "COCODY", "population_total": 500_000},
                    {"sous_prefecture": "PLATEAU", "population_total": 10_000}, {"sous_prefecture": "MARCORY", "population_total": 250_000}]
        if "flux_previsions" in sql:
            return [{"date": f"2026-06-{i:02d}", "commune": "Abobo", "observe": 100, "prevu": 104, "naif": 120} for i in range(1, 15)]
        if "AVG(v)" in sql:
            return [{"vol": 3_000_000_000}]
        if "DISTINCT commune" in sql:
            return [{"commune": c} for c in ("Abobo", "Cocody", "Plateau", "Marcory")]
        if "AVG(r)" in sql:
            return [{"commune": "Abobo", "residents_moy": 900}, {"commune": "Cocody", "residents_moy": 500}, {"commune": "Plateau", "residents_moy": 40}, {"commune": "Marcory", "residents_moy": 260}]
        if "flux_estimations" in sql and "GROUP BY date, commune" in sql:
            return [{"date": f"2026-06-{i:02d}", "commune": "Abobo", "estim_recalibree": 100, "estim_france": 140, "presence_reelle": 101} for i in range(1, 15)]
        raise m.HTTPException(503, "absent")
    monkeypatch.setattr(m, "rows", faux_rows)
    monkeypatch.setattr(m, "_flux_day", lambda j: d)
    c = TestClient(m.app)
    r = c.get("/api/eco/local", params={"jour": "2026-09-15"}).json()
    assert r["disponibilite"]["points_om"] and r["disponibilite"]["osm"] and r["communes"] and r["sous_equipes"] and r["opportunites"]
    assert not any(h["h3"] in set(d[d.masque_confidentialite].h3) for h in r["hexagones"])
    col = c.get("/api/eco/collectivite", params={"jour": "2026-09-15"}).json()
    assert col["communes"][0]["besoins"] and col["communes"][0]["population_rgph"] > 0
    v = c.get("/api/eco/validation").json()
    og = v["ordre_grandeur"]
    assert og["origine"] == "fichier du dépôt" and len(og["controles"]) == 3 and og["controles"][0]["rapport"] > 0
    assert v["prevision"]["gain"] > 0 and v["redressement"]["mape_redresse"] < v["redressement"]["mape_france"] and v["externe"]["ok"] and len(v["sources"]) >= 8


def test_tables_absentes_ne_cassent_pas(monkeypatch, tmp_path):
    d = hexagones()
    monkeypatch.setattr(e, "CSV_POINTS", tmp_path / "absent.csv")     # sans le fichier de repli d'Abidjan

    def rows(sql, **p):
        raise m.HTTPException(503, "absent")
    monkeypatch.setattr(m, "rows", rows)
    monkeypatch.setattr(m, "_flux_day", lambda j: d)
    c = TestClient(m.app)
    r = c.get("/api/eco/local", params={"jour": "2026-09-15"}).json()
    assert not r["disponibilite"]["points_om"] and not r["disponibilite"]["osm"] and r["communes"] and r["disponibilite"]["detail"]["erreur_neon"]
    v = c.get("/api/eco/validation").json()
    assert "erreur" in v["prevision"] and "erreur" in v["externe"] or v["externe"].get("ok") is False


def test_commerces_comptes_par_categorie_oemi():
    d = hexagones()
    lieux = pd.DataFrame({"lat": [d.lat[1]] * 3, "lon": [d.lon[1]] * 3, "category": ["commerce_alimentaire", "marche", "banque"], "amenity": [None] * 3, "shop": [None] * 3})
    h = e.calc_hexagones(d, None, lieux)
    assert h.n_commerces.sum() == 2 and h.n_services_fin.sum() == 1


def test_points_repli_fichier_abidjan(monkeypatch, tmp_path):
    f = tmp_path / "points_om.csv"
    f.write_text("point_id,commune,lat,lon\nA,Koumassi,5.3,-4.0\nB,Cocody,5.35,-4.01\n")
    monkeypatch.setattr(e, "CSV_POINTS", f)

    def rows(sql, **p):
        raise m.HTTPException(503, "permission denied for table points_om")
    monkeypatch.setattr(m, "rows", rows)
    pts, info = e._points_om()
    assert len(pts) == 2 and info["csv"] == 2 and "permission denied" in info["erreur_neon"]


def test_diagnostic(monkeypatch, tmp_path):
    d = hexagones()
    monkeypatch.setattr(e, "CSV_POINTS", tmp_path / "absent.csv")

    def rows(sql, **p):
        if "GROUP BY category" in sql:
            return [{"category": "banque", "n": 3}]
        raise m.HTTPException(503, "absent")
    monkeypatch.setattr(m, "rows", rows)
    monkeypatch.setattr(m, "_flux_day", lambda j: d)
    r = TestClient(m.app).get("/api/eco/diagnostic").json()
    assert r["lieux_osm_par_categorie"] == [{"category": "banque", "n": 3}] and sorted(r["communes_flux"]) == ["Abobo", "Cocody", "Marcory", "Plateau"]
    assert r["points_om"]["rattaches_aux_hexagones"] == 0 and r["lieux_osm_total"]["erreur"]


def test_ordre_grandeur_national():
    ref = {(r["indicator"], r["year"]): float(r["value"]) for r in e.REFERENCES}
    o = e.calc_ordre_grandeur(ref, vol_jour_om=2_000_000_000, pop_abidjan=5_000_000, pop_nationale=29_000_000)
    c = {x["nom"]: x for x in o["controles"]}
    assert o["part_orange_money"] == pytest.approx(16216656 / 26521575)
    v = c["Valeur Orange Money par habitant et par an"]
    assert v["rapport"] == pytest.approx(v["simule"] / v["reference"]) and isinstance(v["plausible"], bool)
    assert c["Abonnés mobile par habitant (multi-SIM)"]["reference"] == pytest.approx(59942676 / 29_000_000)
    assert e.calc_ordre_grandeur({}, None, None, None)["controles"] == []


def test_references_completes_et_csv_coherent():
    for r in e.REFERENCES:
        assert r["source_url"].startswith("https://") and r["commune"] == "NATIONAL" and r["value"] > 0 and 1990 < r["year"] < 2030
    assert len({(r["source_name"], r["indicator"], r["year"]) for r in e.REFERENCES}) == len(e.REFERENCES)
