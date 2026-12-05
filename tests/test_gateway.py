"""La plateforme sert l'accueil et les deux applications sous leurs URL (sans base de données)."""
from fastapi.testclient import TestClient

import gateway

c = TestClient(gateway.app)


def test_accueil_et_liens():
    r = c.get("/")
    assert r.status_code == 200 and 'href="fluxvision/"' in r.text and 'href="liquidity/"' in r.text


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
