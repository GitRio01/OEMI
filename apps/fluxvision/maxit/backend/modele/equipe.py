"""Emplacement prévu pour le MODÈLE PRÉDICTIF DE L'ÉQUIPE.

Quand le modèle sera prêt :
  1. Compléter la classe ci-dessous (chargement du modèle, préparation des variables, prédiction).
  2. Régler MODELE_PREDICTIF=equipe (et MODELE_EQUIPE_CHEMIN) dans backend/.env.
L'agent IA, l'API et l'application mobile n'ont rien d'autre à changer : ils ne dépendent que de
l'interface `ModelePredictif`.

Le plus simple est souvent de garder le catalogue et les données du modèle provisoire et de ne
remplacer que le calcul du score : hériter de `ModeleProvisoire` et surcharger `evaluer`.
"""
from __future__ import annotations

from config import get
from modele.interface import EntreeEvaluation, ResultatEvaluation
from modele.provisoire import ModeleProvisoire


class ModeleEquipe(ModeleProvisoire):
    nom = "Modèle prédictif de l'équipe"
    version = "1.0"
    provisoire = False

    def __init__(self):
        super().__init__()
        self.chemin = get("MODELE_EQUIPE_CHEMIN")
        # Exemple : self.modele = joblib.load(self.chemin)  ou  xgboost.XGBRegressor().load_model(self.chemin)
        self.modele = None

    def evaluer(self, entree: EntreeEvaluation) -> ResultatEvaluation:
        if self.modele is None:
            raise NotImplementedError(
                "Le modèle de l'équipe n'est pas encore branché : compléter modele/equipe.py "
                "ou repasser MODELE_PREDICTIF=provisoire.")
        # 1. construire les variables d'entrée à partir de `entree` et des données de la commune
        # 2. prédiction = self.modele.predict(...)
        # 3. renvoyer un ResultatEvaluation (score 0-100, verdict, facteurs explicatifs, prévisions, hypothèses)
        raise NotImplementedError
