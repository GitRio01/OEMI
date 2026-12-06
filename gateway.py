"""Point d'entrée unique de la plateforme OEMI : une page d'accueil et deux applications, chacune sous sa propre URL.

    http://localhost:8030/              accueil (choix de l'application)
    http://localhost:8030/fluxvision/   Flux Vision adapté (flux de population, Max it, territoires)
    http://localhost:8030/liquidity/    Liquidité Orange Money (ITL, IPS, rééquilibrage)
    http://localhost:8030/liquidityom/  Liquidity OM : espace prestataires Orange Money + console Orange (modèle XGBoost embarqué)
    http://localhost:8030/fluxvision/docs  et  /liquidity/docs   documentation de chaque API

Lancement (depuis ce dossier, environnement virtuel actif) :
    uvicorn gateway:app --port 8030

Chaque application reste autonome (voir apps/<nom>/README.md) : on peut aussi la lancer seule, avec son propre `uvicorn backend.main:app`.
Les deux lisent la même base Neon, en lecture seule, avec le même fichier .env (à la racine de ce dossier).
"""
import importlib.util
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from datetime import date

from fastapi import Depends, FastAPI, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from apps.fluxvision.backend.main import app as fluxvision, flux_localites
import apps.liquidity.backend.main as liq
from apps.liquidity.backend.main import app as liquidity

RACINE = Path(__file__).resolve().parent
ACCUEIL = RACINE / "accueil.html"

# Liquidity OM est une application autonome dont les modules (base, moteur, reglages…) s'importent à plat :
# son dossier backend est ajouté au chemin de recherche et son main.py est chargé sous un nom propre.
_LIQOM = RACINE / "apps" / "liquidityom" / "backend"
sys.path.insert(0, str(_LIQOM))
_spec = importlib.util.spec_from_file_location("liquidityom_main", _LIQOM / "main.py")
_mod = importlib.util.module_from_spec(_spec)
sys.modules["liquidityom_main"] = _mod
_spec.loader.exec_module(_mod)
liquidityom = _mod.app
_mod_securite = sys.modules["securite"]      # module de comptes et rôles de Liquidity OM (déjà importé par son main.py)


def territoires(jour: str = "2026-09-15", zone: str = "pays", type_lieu: str | None = None, sous_prefecture: str | None = None,
                q: str | None = None, rayon: float = 1.5, _u: dict = Depends(_mod_securite.orange)):
    """Écran « Territoires & villages » de la console Orange : mêmes données que Flux Vision (communes d'Abidjan, villes et villages OSM,
    fréquentation des hexagones, lues dans Neon). Réservé aux comptes Orange (administrateur, superviseurs)."""
    return flux_localites(date.fromisoformat(jour), sous_prefecture or None, type_lieu or None, q or None, min(max(rayon, 0.3), 5.0), zone)


liquidityom.add_api_route("/api/admin/territoires", territoires, methods=["GET"])


# ---- Écrans de la console Orange alimentés par la base Neon : mêmes fonctions que l'application Liquidity (une seule source, pas de copie).
# Réservés aux comptes Orange ; une table absente renvoie une erreur 503 pour cet écran seulement.
_orange = _mod_securite.orange


def _ref() -> date:
    """« Aujourd'hui » de la démonstration de Liquidity OM (date de référence choisie dans les paramètres)."""
    return date.fromisoformat(_mod.date_reference())


def _yeo_dates(_u: dict = Depends(_orange)):
    return liq.prio_dates()


def _yeo_classement(jour: date, horizon: int = Query(1, ge=1, le=7), zone: str | None = None, limit: int = Query(200, le=500), _u: dict = Depends(_orange)):
    return liq.prio_classement(jour, horizon, zone, limit)


def _yeo_point(point_id: str, horizon: int = Query(1, ge=1, le=7), _u: dict = Depends(_orange)):
    return liq.prio_point(point_id, horizon)


def _yeo_facteurs(point_id: str, jour: date, horizon: int = Query(1, ge=1, le=7), _u: dict = Depends(_orange)):
    return liq.prio_facteurs(point_id, jour, horizon)


def _yeo_reco(jour: date, horizon: int = Query(1, ge=1, le=7), _u: dict = Depends(_orange)):
    return liq.prio_recommandations(jour, horizon)


def _yeo_reco_dates(_u: dict = Depends(_orange)):
    return liq.prio_reco_dates()


def _yeo_ips(_u: dict = Depends(_orange)):
    return liq.ips_zones()


def _yeo_modele(_u: dict = Depends(_orange)):
    return liq.modele()


def _zones_sous_desservies(horizon: int = Query(1, ge=1, le=7), _u: dict = Depends(_orange)):
    return {"date_reference": _ref().isoformat(), "zones": liq.urban_zones(_ref(), horizon)}


def _metrics(_u: dict = Depends(_orange)):
    return liq.liquidity_metrics()


def _rural_tout(_u: dict = Depends(_orange)):
    return liq.rural_tout()


def _rural_rattachement(_u: dict = Depends(_orange)):
    return liq.rural_rattachement()


for _chemin, _f in (("/api/admin/yeo/dates", _yeo_dates), ("/api/admin/yeo/classement", _yeo_classement), ("/api/admin/yeo/point/{point_id}", _yeo_point),
                    ("/api/admin/yeo/facteurs", _yeo_facteurs), ("/api/admin/yeo/recommandations", _yeo_reco), ("/api/admin/yeo/recommandations/dates", _yeo_reco_dates),
                    ("/api/admin/yeo/ips-zones", _yeo_ips), ("/api/admin/yeo/modele", _yeo_modele),
                    ("/api/admin/zones-sous-desservies", _zones_sous_desservies), ("/api/admin/metrics", _metrics),
                    ("/api/admin/rural-detail/tout", _rural_tout), ("/api/admin/rural-detail/rattachement", _rural_rattachement)):
    liquidityom.add_api_route(_chemin, _f, methods=["GET"])


@asynccontextmanager
async def cycle(_app):
    """Une application montée ne lance pas son propre démarrage : on le déclenche ici (comptes, base SQLite, modèle)."""
    async with liquidityom.router.lifespan_context(liquidityom):
        yield


app = FastAPI(title="OEMI — Plateforme", version="1.0", lifespan=cycle)


@app.get("/api/health", include_in_schema=False)
def health():
    return {"status": "ok", "apps": ["/fluxvision/", "/liquidity/", "/liquidityom/"]}


@app.get("/", include_in_schema=False)
def accueil():
    return FileResponse(ACCUEIL)


app.mount("/accueil-assets", StaticFiles(directory=RACINE / "accueil_assets"), name="accueil-assets")   # three.js de l'accueil 3D (local, sans CDN)
app.mount("/fluxvision", fluxvision)
app.mount("/liquidity", liquidity)
app.mount("/liquidityom", liquidityom)
