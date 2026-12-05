"""Point d'entrée unique de la plateforme OEMI : une page d'accueil et deux applications, chacune sous sa propre URL.

    http://localhost:8030/              accueil (choix de l'application)
    http://localhost:8030/fluxvision/   Flux Vision adapté (flux de population, Max it, territoires)
    http://localhost:8030/liquidity/    Liquidité Orange Money (ITL, IPS, rééquilibrage)
    http://localhost:8030/fluxvision/docs  et  /liquidity/docs   documentation de chaque API

Lancement (depuis ce dossier, environnement virtuel actif) :
    uvicorn gateway:app --port 8030

Chaque application reste autonome (voir apps/<nom>/README.md) : on peut aussi la lancer seule, avec son propre `uvicorn backend.main:app`.
Les deux lisent la même base Neon, en lecture seule, avec le même fichier .env (à la racine de ce dossier).
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from apps.fluxvision.backend.main import app as fluxvision
from apps.liquidity.backend.main import app as liquidity

ACCUEIL = Path(__file__).resolve().parent / "accueil.html"

app = FastAPI(title="OEMI — Plateforme", version="1.0")


@app.get("/api/health", include_in_schema=False)
def health():
    return {"status": "ok", "apps": ["/fluxvision/", "/liquidity/"]}


@app.get("/", include_in_schema=False)
def accueil():
    return FileResponse(ACCUEIL)


app.mount("/fluxvision", fluxvision)
app.mount("/liquidity", liquidity)
