"""Modèle PROVISOIRE d'évaluation d'activité, en attendant le modèle prédictif de l'équipe.

Il combine, de façon transparente et explicable, les indicateurs de Flux Vision Adapté par commune
(données SYNTHÉTIQUES) et un catalogue d'activités dont les paramètres sont des HYPOTHÈSES de travail
(affinités par type de clientèle, budgets indicatifs). Il sert à faire tourner l'application de bout en
bout ; ses résultats ne doivent pas être présentés comme une prédiction validée.
"""
from __future__ import annotations

import json
import math
import unicodedata
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from config import ICI, REALISATION, communes_pilotes
from modele.interface import EntreeEvaluation, Facteur, ModelePredictif, ResultatEvaluation

# --------------------------------------------------------------------------- catalogue (hypothèses)
# affinite : part de la clientèle attendue par profil (résidents, navetteurs, visiteurs)
# semaine  : dépendance aux jours ouvrés (1 = vit des jours de bureau, 0 = vit du week-end)
# numerique : usage attendu du paiement mobile (0 à 1)
# budget   : (minimum, conseillé) en FCFA — ordres de grandeur à valider avec des commerçants
CATALOGUE = {
    "restaurant_maquis": dict(libelle="Maquis / restaurant", affinite=(0.3, 0.5, 0.2), semaine=0.6, numerique=0.5,
                              budget=(1_500_000, 3_000_000), emplacements={"bureaux", "bord_de_route", "marche"},
                              mots=["maquis", "restaurant", "resto", "cantine"]),
    "repas_a_emporter": dict(libelle="Vente de repas à emporter (garba, attiéké…)", affinite=(0.3, 0.55, 0.15), semaine=0.7,
                             numerique=0.4, budget=(150_000, 400_000), emplacements={"bureaux", "gare", "bord_de_route"},
                             mots=["garba", "attieke", "attiéké", "repas", "emporter", "alloco", "nourriture"]),
    "alimentation_generale": dict(libelle="Boutique d'alimentation générale", affinite=(0.7, 0.2, 0.1), semaine=0.2,
                                  numerique=0.6, budget=(1_000_000, 2_500_000), emplacements={"residentiel", "bord_de_route"},
                                  mots=["boutique", "alimentation", "epicerie", "épicerie", "superette"]),
    "point_orange_money": dict(libelle="Point Orange Money (dépôts, retraits)", affinite=(0.45, 0.35, 0.2), semaine=0.4,
                               numerique=1.0, budget=(500_000, 1_500_000), emplacements={"marche", "gare", "residentiel", "bord_de_route"},
                               mots=["orange money", "mobile money", "transfert", "cabine", "kiosque", "dépôt", "retrait"]),
    "telephonie_accessoires": dict(libelle="Téléphonie et accessoires", affinite=(0.25, 0.4, 0.35), semaine=0.5, numerique=0.7,
                                   budget=(800_000, 2_000_000), emplacements={"marche", "bureaux", "gare"},
                                   mots=["telephone", "téléphone", "accessoire", "portable", "cellulaire", "chargeur"]),
    "salon_coiffure": dict(libelle="Salon de coiffure / beauté", affinite=(0.6, 0.25, 0.15), semaine=0.1, numerique=0.5,
                           budget=(600_000, 1_500_000), emplacements={"residentiel"},
                           mots=["coiffure", "salon", "beaute", "beauté", "tresse", "barbier", "onglerie"]),
    "pressing": dict(libelle="Pressing", affinite=(0.45, 0.5, 0.05), semaine=0.6, numerique=0.6, budget=(1_000_000, 2_500_000),
                     emplacements={"bureaux", "residentiel"}, mots=["pressing", "blanchisserie", "linge"]),
    "vetements": dict(libelle="Vente de vêtements et chaussures", affinite=(0.25, 0.25, 0.5), semaine=0.2, numerique=0.6,
                      budget=(700_000, 2_000_000), emplacements={"marche"},
                      mots=["vetement", "vêtement", "habit", "chaussure", "pagne", "friperie", "mode"]),
    "fruits_legumes": dict(libelle="Fruits et légumes", affinite=(0.65, 0.25, 0.1), semaine=0.2, numerique=0.3,
                           budget=(100_000, 300_000), emplacements={"marche", "residentiel"},
                           mots=["fruit", "legume", "légume", "vivrier", "tomate", "banane"]),
    "impression_bureautique": dict(libelle="Impression, photocopie, bureautique", affinite=(0.15, 0.7, 0.15), semaine=0.9,
                                   numerique=0.6, budget=(1_000_000, 2_000_000), emplacements={"bureaux"},
                                   mots=["impression", "photocopie", "imprimerie", "cyber", "bureautique", "secretariat"]),
    "couture": dict(libelle="Atelier de couture", affinite=(0.6, 0.2, 0.2), semaine=0.2, numerique=0.4,
                    budget=(400_000, 1_000_000), emplacements={"residentiel", "marche"},
                    mots=["couture", "couturier", "couturiere", "tailleur"]),
    "boulangerie_patisserie": dict(libelle="Boulangerie / pâtisserie de quartier", affinite=(0.6, 0.3, 0.1), semaine=0.3,
                                   numerique=0.5, budget=(2_000_000, 5_000_000), emplacements={"residentiel", "bord_de_route"},
                                   mots=["boulangerie", "patisserie", "pâtisserie", "pain", "gateau", "gâteau"]),
}
POIDS = {"profil": 0.35, "flux": 0.15, "regularite": 0.15, "dynamisme": 0.15, "paiement": 0.10, "budget": 0.10}
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def _norm(txt: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", txt.lower()) if unicodedata.category(c) != "Mn")


def _clip(x: float, lo: float = 0, hi: float = 100) -> float:
    return max(lo, min(hi, x))


class ModeleProvisoire(ModelePredictif):
    nom = "Modèle provisoire OEMI (règles explicables sur données Flux Vision)"
    version = "0.1-provisoire"
    provisoire = True

    def __init__(self, chemin: Path | None = None):
        d = json.loads((chemin or ICI / "donnees" / "communes.json").read_text(encoding="utf-8"))
        self.source = d["source"]
        self.toutes = d["communes"]
        self.pilotes = {c: self.toutes[c] for c in communes_pilotes() if c in self.toutes}
        dens = {c: v["presence_moyenne_jour"] / v["nb_hexagones"] for c, v in self.toutes.items()}
        self._dens = (math.log(min(dens.values())), math.log(max(dens.values())), dens)
        pm = [v["paiements_marchands_pour_1000"] for v in self.toutes.values()]
        self._pm = (min(pm), max(pm))
        ev = [v["iae_evolution_12_mois_pct"] for v in self.toutes.values()]
        self._ev = (min(ev), max(ev))
        cal = REALISATION / "data" / "calendriers" / "calendrier_evenements.csv"
        self.calendrier = pd.read_csv(cal, sep=";", encoding="utf-8-sig") if cal.is_file() else pd.DataFrame()

    # ------------------------------------------------------------------ référentiels
    def _commune(self, nom: str) -> tuple[str, dict]:
        n = _norm(nom)
        for c, v in self.pilotes.items():
            if _norm(c) == n or _norm(c) in n:
                return c, v
        couvertes = ", ".join(self.pilotes)
        raise ValueError(f"La commune « {nom} » n'est pas couverte. Communes pilotes : {couvertes}.")

    def _activite(self, txt: str) -> str:
        if txt in CATALOGUE:
            return txt
        n = _norm(txt)
        meilleur, score = None, 0
        for code, a in CATALOGUE.items():
            s = sum(1 for m in a["mots"] + [a["libelle"]] if _norm(m) in n) + (2 if _norm(code.replace("_", " ")) in n else 0)
            if s > score:
                meilleur, score = code, s
        if not meilleur:
            raise ValueError(f"Activité « {txt} » non reconnue. Activités évaluables : "
                             + ", ".join(a["libelle"] for a in CATALOGUE.values()) + ".")
        return meilleur

    def communes(self) -> list[dict]:
        return [{"commune": c, "presence_moyenne_jour": v["presence_moyenne_jour"], "profils_pct": v["profils_pct"],
                 "iae_evolution_12_mois_pct": v["iae_evolution_12_mois_pct"]} for c, v in self.pilotes.items()]

    def activites(self) -> list[dict]:
        return [{"code": k, "libelle": a["libelle"], "budget_indicatif_fcfa": a["budget"][1]} for k, a in CATALOGUE.items()]

    # ------------------------------------------------------------------ évaluation
    def evaluer(self, entree: EntreeEvaluation) -> ResultatEvaluation:
        commune, v = self._commune(entree.commune)
        code = self._activite(entree.activite)
        a = CATALOGUE[code]
        p = v["profils_pct"]
        parts = (p["residents"] / 100, p["navetteurs"] / 100, (p["visiteurs"] + p["transfrontaliers"]) / 100)
        dot = sum(w * s for w, s in zip(a["affinite"], parts))
        f_profil = _clip(15 + (dot - 0.22) / (0.60 - 0.22) * 85)
        lo, hi, dens = self._dens
        f_flux = _clip(30 + (math.log(dens[commune]) - lo) / (hi - lo) * 70)
        js = v["indice_jour_semaine"]
        wd = sum(js[j] for j in JOURS[:5]) / 500
        we = (js["samedi"] + js["dimanche"]) / 200
        attendu = a["semaine"] * wd + (1 - a["semaine"]) * we      # fréquentation rencontrée aux jours où l'activité vend
        f_reg = _clip((attendu - 0.45) / 0.65 * 100)
        f_dyn = _clip(30 + (v["iae_evolution_12_mois_pct"] - self._ev[0]) / (self._ev[1] - self._ev[0]) * 70)
        f_pay = _clip(50 + (((v["paiements_marchands_pour_1000"] - self._pm[0]) / (self._pm[1] - self._pm[0])) - 0.5) * 100 * a["numerique"])
        bmin, bcons = a["budget"]
        if entree.budget_fcfa is None:
            f_bud, txt_bud = 50.0, "Budget non indiqué : à préciser pour affiner l'avis."
        elif entree.budget_fcfa < bmin:
            f_bud, txt_bud = 15.0, f"Budget inférieur au minimum indicatif ({bmin:,.0f} FCFA) pour cette activité.".replace(",", " ")
        elif entree.budget_fcfa < bcons:
            f_bud = 40 + 40 * (entree.budget_fcfa - bmin) / (bcons - bmin)
            txt_bud = f"Budget suffisant pour démarrer, en dessous du montant conseillé ({bcons:,.0f} FCFA).".replace(",", " ")
        else:
            f_bud, txt_bud = 90.0, "Budget au niveau du montant conseillé pour cette activité."
        score = (POIDS["profil"] * f_profil + POIDS["flux"] * f_flux + POIDS["regularite"] * f_reg + POIDS["dynamisme"] * f_dyn
                 + POIDS["paiement"] * f_pay + POIDS["budget"] * f_bud)
        txt_empl = None
        if entree.emplacement:
            if entree.emplacement in a["emplacements"]:
                score += 4
                txt_empl = "Type d'emplacement adapté à cette activité."
            else:
                score -= 6
                txt_empl = "Type d'emplacement peu habituel pour cette activité : vérifier le passage sur place."
        score = round(_clip(score), 1)
        verdict = "favorable" if score >= 60 else ("mitige" if score >= 45 else "risque")
        libv = {"favorable": "Activité plutôt favorable", "mitige": "Activité à étudier de près", "risque": "Activité risquée ici"}[verdict]

        prof_dom = max(("résidents", parts[0]), ("navetteurs", parts[1]), ("visiteurs", parts[2]), key=lambda x: x[1])
        cible = ["résidents", "navetteurs", "visiteurs"][max(range(3), key=lambda i: a["affinite"][i])]
        fac = [
            Facteur(nom="Clientèle présente", score=round(f_profil), effet=self._eff(f_profil),
                    explication=f"À {commune}, la clientèle est surtout composée de {prof_dom[0]} ({prof_dom[1]:.0%}). "
                                f"Cette activité vise d'abord les {cible}."),
            Facteur(nom="Densité de passage", score=round(f_flux), effet=self._eff(f_flux),
                    explication=f"Environ {v['presence_moyenne_jour']:,.0f} personnes présentes par jour dans la commune.".replace(",", " ")),
            Facteur(nom="Régularité de la semaine", score=round(f_reg), effet=self._eff(f_reg),
                    explication=self._txt_regularite(we, a["semaine"], f_reg)),
            Facteur(nom="Dynamisme économique", score=round(f_dyn), effet=self._eff(f_dyn),
                    explication=f"L'activité Orange Money de la commune a progressé de {v['iae_evolution_12_mois_pct']:+.0f} points en un an."),
            Facteur(nom="Paiement mobile", score=round(f_pay), effet=self._eff(f_pay),
                    explication=f"{v['paiements_marchands_pour_1000']:.1f} paiements marchands Orange Money pour 1 000 personnes présentes."),
            Facteur(nom="Budget", score=round(f_bud), effet=self._eff(f_bud), explication=txt_bud),
        ]
        if txt_empl:
            fac.append(Facteur(nom="Emplacement", score=70 if "adapté" in txt_empl else 30,
                               effet="positif" if "adapté" in txt_empl else "negatif", explication=txt_empl))
        fac.sort(key=lambda f: abs(f.score - 50), reverse=True)

        poids_j = {j: (a["semaine"] if i < 5 else 1 - a["semaine"]) * js[j] for i, j in enumerate(JOURS)}
        forts = sorted(poids_j, key=poids_j.get, reverse=True)[:2]
        prev = {"jours_forts": forts, "jour_le_plus_calme": min(js, key=js.get),
                "fin_de_mois": f"Du 25 au 3 du mois, les retraits Orange Money sont {v['indice_retraits_fin_de_mois'] - 100:+d} % au-dessus de la moyenne : période plus favorable aux ventes.",
                "tendance": "en hausse" if v["iae_evolution_12_mois_pct"] > 5 else "stable"}
        conseils = []
        if f_reg < 50:
            conseils.append("Concentrez l'ouverture sur les jours ouvrés et adaptez le stock au creux du week-end.")
        if f_profil < 50:
            conseils.append(f"Adaptez l'offre aux {prof_dom[0]}, majoritaires dans la commune.")
        if a["numerique"] >= 0.5:
            conseils.append("Proposez le paiement Orange Money marchand : il est déjà bien utilisé dans la commune.")
        if f_bud < 40:
            conseils.append("Démarrez plus petit (ou en équipement d'occasion) puis réinvestissez les premiers bénéfices.")
        conseils.append("Vérifiez sur place la concurrence dans la rue visée : elle n'est pas mesurée par le modèle.")
        return ResultatEvaluation(
            commune=commune, activite=code, activite_libelle=a["libelle"], score=score, verdict=verdict, verdict_libelle=libv,
            facteurs=fac, previsions=prev, conseils=conseils[:3], confiance="faible", modele=f"{self.nom} v{self.version}",
            hypotheses=["Modèle provisoire, en attendant le modèle prédictif de l'équipe.",
                        "Indicateurs calculés sur des données simulées (Flux Vision Adapté), pas sur des données Orange réelles.",
                        "Budgets indicatifs et affinités de clientèle : hypothèses à valider avec des commerçants.",
                        "La concurrence et le loyer ne sont pas pris en compte."])

    @staticmethod
    def _txt_regularite(we: float, semaine: float, f: float) -> str:
        if we < 0.8 and f >= 60:
            return "La commune est très animée en semaine et se vide le week-end : cela convient à cette activité de jours ouvrés."
        if we < 0.8:
            return "Le week-end, la commune se vide fortement : une activité qui vit du week-end y souffre."
        if semaine >= 0.6:
            return "La fréquentation est régulière toute la semaine, sans pic de bureaux marqué."
        return "La fréquentation est régulière toute la semaine, week-end compris."

    @staticmethod
    def _eff(s: float) -> str:
        return "positif" if s >= 60 else ("negatif" if s < 40 else "neutre")

    # ------------------------------------------------------------------ fréquentation
    def prevoir_frequentation(self, commune: str, jours: int = 7) -> dict:
        commune, v = self._commune(commune)
        js = v["indice_jour_semaine"]
        aujourd_hui = date.today()
        prochains = []
        for k in range(1, jours + 1):
            d = aujourd_hui + timedelta(days=k)
            prochains.append({"date": d.isoformat(), "jour": JOURS[d.weekday()],
                              "indice_frequentation": js[JOURS[d.weekday()]],
                              "fin_de_mois": d.day >= 25 or d.day <= 3})
        evts = []
        if not self.calendrier.empty:
            c = self.calendrier.copy()
            c["date_debut"] = pd.to_datetime(c.date_debut, errors="coerce")
            fin = pd.Timestamp(aujourd_hui + timedelta(days=max(jours, 45)))
            c = c[(c.date_debut >= pd.Timestamp(aujourd_hui)) & (c.date_debut <= fin) &
                  c.zone.fillna("").str.contains("National|Abidjan") & c.type.isin(["fete", "jour_de_paie", "evenement"])]
            evts = [{"date": r.date_debut.date().isoformat(), "evenement": r.element, "statut": r.statut_donnee}
                    for r in c.itertuples()]
        return {"commune": commune, "presence_moyenne_jour": v["presence_moyenne_jour"], "prochains_jours": prochains,
                "jours_les_plus_frequentes": sorted(js, key=js.get, reverse=True)[:2],
                "effet_fin_de_mois_pct": v["indice_retraits_fin_de_mois"] - 100,
                "evenements_a_venir": evts,
                "note": "Indice 100 = journée moyenne. Les grandes fêtes (Noël, Tabaski, Korité) vident en partie Abidjan "
                        "(jusqu'à -23 % de présence dans les données simulées).",
                "source": self.source}
