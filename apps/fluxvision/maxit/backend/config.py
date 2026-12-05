"""Configuration du backend, lue dans `backend/.env` (voir `.env.example`).

Les communes pilotes sont lues dans PILOT_COMMUNES ; à défaut, dans le fichier `env` du projet
(`realisation/env`), pour rester aligné avec le reste de l'étude.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values

ICI = Path(__file__).resolve().parent
REALISATION = ICI.parents[1]


@lru_cache
def conf() -> dict:
    valeurs: dict = {}
    for f in (REALISATION / "env", REALISATION / ".env", ICI / ".env"):   # le dernier lu l'emporte
        if f.is_file():
            valeurs.update({k: v for k, v in dotenv_values(f).items() if v is not None})
    valeurs.update({k: v for k, v in os.environ.items() if k.isupper()})
    return valeurs


def get(cle: str, defaut: str | None = None) -> str | None:
    v = conf().get(cle)
    return v if v not in (None, "") else defaut


def communes_pilotes() -> list[str]:
    return [c.strip() for c in (get("PILOT_COMMUNES", "Cocody,Marcory,Plateau") or "").split(",") if c.strip()]


DOSSIER_AUDIO = Path(get("DOSSIER_AUDIO", str(ICI / "audio_temp")))
DOSSIER_AUDIO.mkdir(parents=True, exist_ok=True)
