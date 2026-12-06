"""Point d'entrée unique de la plateforme OEMI : une page d'accueil et deux applications, chacune sous sa propre URL.

    http://localhost:8030/              accueil (choix de l'application)
    http://localhost:8030/fluxvision/   Flux Vision adapté (flux de population, Max it, territoires)
    http://localhost:8030/liquidity/    Liquidité Orange Money (ITL, IPS, rééquilibrage)
    http://localhost:8030/liquidityom/  Liquidity OM de Bony : espace prestataires Orange Money + console Orange (modèle XGBoost embarqué)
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

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from apps.fluxvision.backend.main import app as fluxvision, flux_localites
from apps.liquidity.backend.main import app as liquidity

RACINE = Path(__file__).resolve().parent
ACCUEIL = RACINE / "accueil.html"

# Liquidity OM (Bony) est une application autonome dont les modules (base, moteur, reglages…) s'importent à plat :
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
