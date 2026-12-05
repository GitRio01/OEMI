"""Outils exposés à l'IA (format « function calling » compatible OpenAI / DeepSeek) et leur exécution."""
from __future__ import annotations

import json
from typing import Any

from modele import charger_modele
from modele.interface import EntreeEvaluation

EMPLACEMENTS = ["marche", "bord_de_route", "residentiel", "bureaux", "gare"]


def definitions() -> list[dict]:
    communes = [c["commune"] for c in charger_modele().communes()]
    commune = {"type": "string", "enum": communes, "description": "Commune pilote"}
    return [
        {"type": "function", "function": {
            "name": "evaluer_activite",
            "description": "Exécute le modèle prédictif : évalue le potentiel d'une activité commerciale dans une commune "
                           "(score 0-100, verdict, facteurs explicatifs, jours forts, conseils).",
            "parameters": {"type": "object", "properties": {
                "commune": commune,
                "activite": {"type": "string", "description": "Activité envisagée, en mots simples (ex. « salon de coiffure », « garba »)"},
                "budget_fcfa": {"type": "integer", "description": "Budget de démarrage en FCFA, si connu"},
                "emplacement": {"type": "string", "enum": EMPLACEMENTS, "description": "Type d'emplacement, si connu"},
            }, "required": ["commune", "activite"]}}},
        {"type": "function", "function": {
            "name": "recommander_activites",
            "description": "Exécute le modèle prédictif sur tout le catalogue et renvoie les activités les plus adaptées à une commune.",
            "parameters": {"type": "object", "properties": {
                "commune": commune,
                "budget_fcfa": {"type": "integer", "description": "Budget de démarrage en FCFA, si connu"},
                "emplacement": {"type": "string", "enum": EMPLACEMENTS},
                "nombre": {"type": "integer", "description": "Nombre d'activités à proposer (3 par défaut)", "minimum": 1, "maximum": 6},
            }, "required": ["commune"]}}},
        {"type": "function", "function": {
            "name": "prevoir_frequentation",
            "description": "Prévoit la fréquentation des prochains jours dans une commune : jours forts, effet de fin de mois, fêtes à venir.",
            "parameters": {"type": "object", "properties": {
                "commune": commune,
                "jours": {"type": "integer", "description": "Horizon en jours (7 par défaut)", "minimum": 1, "maximum": 30},
            }, "required": ["commune"]}}},
        {"type": "function", "function": {
            "name": "profil_commune",
            "description": "Décrit une commune pilote : qui y passe (résidents, navetteurs, visiteurs), rythme de la semaine, dynamisme Orange Money.",
            "parameters": {"type": "object", "properties": {"commune": commune}, "required": ["commune"]}}},
        {"type": "function", "function": {
            "name": "lister_activites",
            "description": "Liste les activités que le modèle sait évaluer, avec un budget indicatif.",
            "parameters": {"type": "object", "properties": {}}}},
    ]


def executer(nom: str, arguments: dict[str, Any]) -> tuple[dict, dict | None]:
    """Exécute un outil. Renvoie (résultat pour l'IA, carte à afficher dans l'application ou None)."""
    m = charger_modele()
    try:
        if nom == "evaluer_activite":
            r = m.evaluer(EntreeEvaluation(commune=arguments["commune"], activite=arguments["activite"],
                                           budget_fcfa=arguments.get("budget_fcfa"), emplacement=arguments.get("emplacement")))
            d = r.model_dump()
            return d, {"type": "evaluation", **d}
        if nom == "recommander_activites":
            rs = m.recommander(arguments["commune"], arguments.get("budget_fcfa"), arguments.get("emplacement"),
                               int(arguments.get("nombre") or 3))
            d = {"commune": rs[0].commune if rs else arguments["commune"],
                 "classement": [{"activite": r.activite_libelle, "score": r.score, "verdict": r.verdict,
                                 "raison_principale": r.facteurs[0].explication} for r in rs],
                 "hypotheses": rs[0].hypotheses if rs else []}
            return d, {"type": "recommandation", **d}
        if nom == "prevoir_frequentation":
            d = m.prevoir_frequentation(arguments["commune"], int(arguments.get("jours") or 7))
            return d, {"type": "frequentation", **d}
        if nom == "profil_commune":
            c = next((x for x in m.communes() if x["commune"].lower() == str(arguments["commune"]).lower()), None)
            if c is None:
                raise ValueError(f"Commune non couverte. Communes pilotes : {', '.join(x['commune'] for x in m.communes())}.")
            return c, None
        if nom == "lister_activites":
            return {"activites": m.activites()}, None
        return {"erreur": f"Outil inconnu : {nom}"}, None
    except (ValueError, NotImplementedError, KeyError) as e:
        return {"erreur": str(e)}, None


def resultat_json(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False, default=str)
