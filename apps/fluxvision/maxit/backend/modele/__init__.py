"""Choix du modèle prédictif selon MODELE_PREDICTIF (provisoire par défaut, equipe quand il sera prêt)."""
from functools import lru_cache

from config import get
from modele.interface import ModelePredictif


@lru_cache
def charger_modele() -> ModelePredictif:
    choix = (get("MODELE_PREDICTIF", "provisoire") or "provisoire").lower()
    if choix == "equipe":
        from modele.equipe import ModeleEquipe
        return ModeleEquipe()
    from modele.provisoire import ModeleProvisoire
    return ModeleProvisoire()
