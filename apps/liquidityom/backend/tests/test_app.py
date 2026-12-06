"""Tests de bout en bout de l'application web (modèle réel, base SQLite temporaire).

Lancer depuis app_web/backend :  python -m pytest -q
"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["OEMI_DB"] = str(Path(tempfile.mkdtemp()) / "test.sqlite3")
os.environ["OEMI_DEMO"] = "1"
os.environ.pop("OEMI_ADMIN_MDP", None)

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def connecter(c, ident, mdp):
    c.post("/api/deconnexion")
    r = c.post("/api/connexion", json={"identifiant": ident, "mot_de_passe": mdp})
    assert r.status_code == 200, r.text
    return r.json()


def test_acces_protege(client):
    client.post("/api/deconnexion")
    assert client.get("/api/admin/reseau").status_code == 401
    assert client.get("/api/agent/tableau").status_code == 401
    assert client.post("/api/connexion", json={"identifiant": "admin.orange", "mot_de_passe": "faux"}).status_code == 401


def test_vue_reseau_orange(client):
    u = connecter(client, "admin.orange", "Orange2026!")
    assert u["role"] == "admin"
    j = client.get("/api/admin/reseau").json()
    assert j["kpi"]["points"] == 240 and len(j["par_jour"]) == 7
    p = j["points"][0]
    assert len(p["risques"]) == 7 and all(0 <= x <= 1 for x in p["risques"])
    assert p["niveau"] in ("eleve", "modere", "faible")
    assert {loc["commune"] for loc in j["localites"]} == set(main.moteur().points.commune)
    # la fin de mois est plus risquée que le milieu de mois (le modèle capte le calendrier)
    assert sum(d["points_a_risque"] for d in j["par_jour"][5:]) > sum(d["points_a_risque"] for d in j["par_jour"][1:3])


def test_fiche_et_export(client):
    connecter(client, "admin.orange", "Orange2026!")
    f = client.get("/api/admin/points/OM-ABJ-003").json()
    assert len(f["projection"]["jours"]) == 7 and len(f["calendrier"]) == 30
    assert f["calendrier"][0]["source"] == "modele" and f["calendrier"][10]["source"] == "calendrier"
    assert client.get("/api/admin/points/INCONNU").status_code == 404
    csv = client.get("/api/admin/export.csv")
    assert csv.status_code == 200 and "point_id;commune" in csv.text and csv.text.count("\n") == 241


def test_alertes_auto_et_lecture_par_le_prestataire(client):
    connecter(client, "admin.orange", "Orange2026!")
    apercu = client.post("/api/admin/alertes/apercu", json={"horizon_max": 2}).json()
    assert apercu and all(a["titre"] for a in apercu)
    r = client.post("/api/admin/alertes/auto", json={"horizon_max": 2, "sms": True}).json()
    assert r["envoyees"] == len(apercu) and r["sms"] == {"simule": len(apercu)}
    # pas de doublon si on relance la même règle
    assert client.post("/api/admin/alertes/apercu", json={"horizon_max": 2}).json() == []
    pid = apercu[0]["point_id"]
    connecter(client, pid, "1234")
    t = client.get("/api/agent/tableau").json()
    assert t["alertes_non_lues"] >= 1
    a = client.get("/api/agent/alertes").json()[0]
    assert client.post(f"/api/agent/alertes/{a['id']}/lue").status_code == 200


def test_prestataire_solde_et_demande(client):
    connecter(client, "OM-ABJ-003", "1234")
    avant = client.get("/api/agent/tableau").json()
    assert avant["solde"]["source"] == "simulation"
    # un solde très élevé réduit le risque de demain et allonge l'autonomie
    apres = client.post("/api/agent/solde", json={"especes": 20_000_000, "uv": 5_000_000}).json()
    assert apres["solde"]["source"] == "declaration"
    assert apres["projection"]["jours"][0]["risque"] <= avant["projection"]["jours"][0]["risque"]
    assert apres["projection"]["autonomie_jours"] >= avant["projection"]["autonomie_jours"]
    assert client.post("/api/agent/solde", json={"especes": -5, "uv": 0}).status_code == 422
    d = client.post("/api/agent/demandes", json={"type": "especes", "montant": 900000, "date_souhaitee": "2026-10-25"}).json()
    assert d[0]["statut"] == "nouvelle"
    # le prestataire n'a accès qu'à son propre point
    assert client.get("/api/admin/reseau").status_code == 403
    assert client.post("/api/agent/alertes/999999/lue").status_code == 404
    # Orange traite la demande ; le prestataire est notifié
    connecter(client, "admin.orange", "Orange2026!")
    dem = client.get("/api/admin/demandes").json()[0]
    assert client.post(f"/api/admin/demandes/{dem['id']}", json={"statut": "planifiee", "reponse": "Passage à 8 h"}).json()["statut"] == "planifiee"
    connecter(client, "OM-ABJ-003", "1234")
    assert client.get("/api/agent/demandes").json()[0]["reponse"] == "Passage à 8 h"
    assert "planifiée" in client.get("/api/agent/alertes").json()[0]["titre"]


def test_perimetre_superviseur(client):
    u = connecter(client, "superviseur.sud", "Zone2026!")
    j = client.get("/api/admin/reseau").json()
    assert {p["commune"] for p in j["points"]} <= set(u["communes"])
    hors = next(p for p in main.moteur().points.itertuples() if p.commune not in u["communes"])
    assert client.get(f"/api/admin/points/{hors.point_id}").status_code == 403
    assert client.post("/api/admin/alertes", json={"point_ids": [hors.point_id], "titre": "Test", "message": "Test"}).status_code == 403
    assert client.post("/api/admin/parametres", json={"seuil_alerte": 0.6}).status_code == 403


def test_parametres_date_de_reference(client):
    connecter(client, "admin.orange", "Orange2026!")
    p = client.post("/api/admin/parametres", json={"date_reference": "2026-09-10"}).json()
    assert p["date_reference"] == "2026-09-10"
    calme = client.get("/api/admin/reseau").json()["kpi"]["eleve"]
    client.post("/api/admin/parametres", json={"date_reference": "2030-01-01"})          # bornée à la période de test
    assert client.get("/api/parametres").json()["date_reference"] == main.moteur().date_max.isoformat()
    client.post("/api/admin/parametres", json={"date_reference": "2026-10-23"})
    fin_de_mois = client.get("/api/admin/reseau").json()["kpi"]["eleve"]
    assert fin_de_mois > calme


def test_blocage_apres_echecs(client):
    for _ in range(5):
        client.post("/api/connexion", json={"identifiant": "OM-ABJ-200", "mot_de_passe": "0000"})
    assert client.post("/api/connexion", json={"identifiant": "OM-ABJ-200", "mot_de_passe": "1234"}).status_code == 429


def test_interface_servie(client):
    r = client.get("/")
    assert r.status_code == 200 and "Liquidity OM" in r.text
    assert client.get("/static/js/app.js").status_code == 200
