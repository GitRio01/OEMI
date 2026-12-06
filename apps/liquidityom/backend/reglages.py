"""Configuration de l'application web OEMI Liquidity OM.

Les valeurs sont lues dans app_web/.env (copier .env.example), puis dans les variables d'environnement.
"""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

APP_WEB = Path(__file__).resolve().parents[1]            # .../app_web
FRONTEND = APP_WEB / "frontend"


@lru_cache
def _fichier_env() -> dict:
    vals: dict[str, str] = {}
    f = APP_WEB / ".env"
    if f.exists():
        for ligne in f.read_text(encoding="utf-8").splitlines():
            ligne = ligne.strip()
            if ligne and not ligne.startswith("#") and "=" in ligne:
                k, v = ligne.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


def get(cle: str, defaut: str | None = None) -> str | None:
    v = os.environ.get(cle)
    if v is None or v == "":
        v = _fichier_env().get(cle)
    return v if v not in (None, "") else defaut


def base_sqlite() -> Path:
    p = Path(get("OEMI_DB", str(APP_WEB / "donnees_app" / "oemi_app.sqlite3")))
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _dossier_pipeline() -> Path:
    """Dossier contenant src/ (code du modèle), data/ et models/ (modèle entraîné).

    Ordre de recherche : variable OEMI_PIPELINE_DIR, puis app_web/moteur_ia (copie embarquée, par défaut),
    puis le dossier parent (ancienne disposition realisation/src, data, models)."""
    candidats = [get("OEMI_PIPELINE_DIR"), APP_WEB / "moteur_ia", APP_WEB.parent]
    for c in candidats:
        if not c:
            continue
        p = Path(c)
        if not p.is_absolute():
            p = (APP_WEB / p).resolve()
        if all((p / f).exists() for f in ("src/config.py", "src/models.py", "models/urban_xgb.json", "data/urban_daily.parquet")):
            return p
    raise RuntimeError(
        "Modèle Liquidity OM introuvable. Attendu : app_web/moteur_ia/ avec src/, data/ et models/ "
        "(ou OEMI_PIPELINE_DIR=chemin vers un dossier realisation de LiquidityOM dans app_web/.env).")


PIPELINE = _dossier_pipeline()
SRC = PIPELINE / "src"
if str(SRC) not in sys.path:                              # réutilise config.py et models.py du pipeline
    sys.path.insert(0, str(SRC))

DEMO = (get("OEMI_DEMO", "1") == "1")                    # affiche les comptes de démonstration
DATE_REFERENCE_DEFAUT = get("OEMI_DATE_REFERENCE", "2026-10-23")
SEUIL_ALERTE_DEFAUT = float(get("OEMI_SEUIL_ALERTE", "0.5"))
