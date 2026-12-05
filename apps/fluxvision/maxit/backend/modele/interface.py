"""Contrat entre l'agent IA et le modèle prédictif.

L'agent ne connaît que cette interface : pour brancher le modèle de l'équipe, il suffit d'écrire une
classe qui hérite de `ModelePredictif` (voir `modele/equipe.py`) et de régler MODELE_PREDICTIF=equipe.
Les sorties sont des dictionnaires simples, directement sérialisables en JSON pour l'IA et l'application.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Literal, Optional

from pydantic import BaseModel, Field

Emplacement = Literal["marche", "bord_de_route", "residentiel", "bureaux", "gare"]


class EntreeEvaluation(BaseModel):
    commune: str = Field(description="Commune pilote où s'installer")
    activite: str = Field(description="Code d'activité du catalogue ou description libre")
    budget_fcfa: Optional[int] = Field(None, description="Budget de démarrage en FCFA")
    emplacement: Optional[Emplacement] = Field(None, description="Type d'emplacement envisagé")


class Facteur(BaseModel):
    nom: str
    score: float = Field(description="0 à 100 ; 50 = neutre")
    effet: Literal["positif", "negatif", "neutre"]
    explication: str


class ResultatEvaluation(BaseModel):
    commune: str
    activite: str
    activite_libelle: str
    score: float = Field(description="Indice de potentiel 0-100")
    verdict: Literal["favorable", "mitige", "risque"]
    verdict_libelle: str
    facteurs: list[Facteur]
    previsions: dict = Field(default_factory=dict, description="Jours forts, période du mois, tendance")
    conseils: list[str] = Field(default_factory=list)
    hypotheses: list[str] = Field(default_factory=list, description="Hypothèses et limites à dire au client")
    confiance: Literal["faible", "moyenne", "elevee"]
    modele: str


class ModelePredictif(ABC):
    nom: str = "abstrait"
    version: str = "0"
    provisoire: bool = True

    @abstractmethod
    def communes(self) -> list[dict]:
        """Communes couvertes, avec un court profil."""

    @abstractmethod
    def activites(self) -> list[dict]:
        """Catalogue des activités évaluables (code, libellé)."""

    @abstractmethod
    def evaluer(self, entree: EntreeEvaluation) -> ResultatEvaluation:
        """Évalue une activité dans une commune : score, verdict, facteurs, prévisions."""

    def recommander(self, commune: str, budget_fcfa: int | None = None, emplacement: str | None = None,
                    n: int = 3) -> list[ResultatEvaluation]:
        """Classe toutes les activités du catalogue pour une commune (implémentation par défaut)."""
        res = [self.evaluer(EntreeEvaluation(commune=commune, activite=a["code"], budget_fcfa=budget_fcfa,
                                             emplacement=emplacement)) for a in self.activites()]
        return sorted(res, key=lambda r: r.score, reverse=True)[:n]

    @abstractmethod
    def prevoir_frequentation(self, commune: str, jours: int = 7) -> dict:
        """Prévision de fréquentation et calendrier à venir pour la commune."""

    def description(self) -> dict:
        return {"nom": self.nom, "version": self.version, "provisoire": self.provisoire}
