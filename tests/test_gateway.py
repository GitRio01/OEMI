"""La plateforme sert l'accueil et les deux applications sous leurs URL (sans base de données)."""
import os
import tempfile
from pathlib import Path

os.environ["OEMI_DB"] = str(Path(tempfile.mkdtemp()) / "test.sqlite3")   # base SQLite jetable pour Liquidity OM
os.environ["OEMI_DEMO"] = "1"

from fastapi.testclient import TestClient  # noqa: E402

import gateway  # noqa: E402

c = TestClient(gateway.app)


def test_accueil_et_liens():
    r = c.get("/")
    assert r.status_code == 200 and 'href="fluxvision/"' in r.text and 'href="liquidity/"' in r.text
    assert "accueil-assets/three.min.js" in r.text
    assert c.get("/accueil-assets/three.min.js").status_code == 200      # scène 3D servie en local


def test_les_deux_apps_ont_leur_url():
    assert c.get("/fluxvision/api/health").status_code in (200, 503)   # 503 = base injoignable, la route existe
    assert c.get("/liquidity/api/health").status_code in (200, 503)
    assert c.get("/fluxvision/").status_code == 200 and "root" in c.get("/fluxvision/").text
    assert c.get("/liquidity/").status_code == 200 and "root" in c.get("/liquidity/").text


def test_assets_relatifs_sous_le_bon_prefixe():
    h = c.get("/liquidity/").text
    assert 'src="./assets/' in h
    assert c.get("/liquidity/" + h.split('src="./')[1].split('"')[0]).status_code == 200


def test_routes_separees():
    def chemins(app):
        return {r.path for r in app.routes}
    assert "/api/flux/jour" in chemins(gateway.fluxvision) and "/api/flux/jour" not in chemins(gateway.liquidity)
    assert "/api/liquidity/metrics" in chemins(gateway.liquidity) and "/api/liquidity/metrics" not in chemins(gateway.fluxvision)


def test_liquidityom_sous_son_prefixe():
    with TestClient(gateway.app) as cl:          # le démarrage de l'application montée (comptes, modèle) est déclenché ici
        h = cl.get("/liquidityom/").text
        assert "./static/js/app.js" in h
        assert cl.get("/liquidityom/static/js/app.js").status_code == 200
        r = cl.post("/liquidityom/api/connexion", json={"identifiant": "admin.orange", "mot_de_passe": "Orange2026!"})
        assert r.status_code == 200 and r.json()["role"] == "admin"


def test_territoires_dans_liquidityom_reserve_aux_comptes_orange():
    with TestClient(gateway.app) as cl:
        assert cl.get("/liquidityom/api/admin/territoires").status_code == 401           # pas connecté
        cl.post("/liquidityom/api/connexion", json={"identifiant": "OM-ABJ-003", "mot_de_passe": "1234"})
        assert cl.get("/liquidityom/api/admin/territoires").status_code == 403           # un prestataire n'y a pas accès
