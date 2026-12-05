"""Prépare le fichier donnees/communes.json utilisé par le modèle provisoire.

Il résume, pour chaque commune d'Abidjan, les indicateurs de Flux Vision Adapté : fréquentation
redressée, profils de présence, rythme de la semaine, dynamique Orange Money (IAE), intensité du
paiement marchand. Source : fichiers Parquet de `realisation/data/` (données SYNTHÉTIQUES du MVP).

Usage :  python preparer_donnees.py
"""
import json
from pathlib import Path

import pandas as pd

ICI = Path(__file__).resolve().parent
DATA = ICI.parents[1] / "data"
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def main() -> None:
    e = pd.read_parquet(DATA / "estimations.parquet")
    iae = pd.read_parquet(DATA / "indice_activite.parquet")
    e["dow"] = e.date.dt.dayofweek
    jour = e.groupby(["commune", "date"]).agg(
        presence=("estim_recalibree", "sum"), residents=("residents_presents", "sum"), navetteurs=("navetteurs", "sum"),
        visiteurs=("visiteurs", "sum"), transfrontaliers=("transfrontaliers", "sum"),
        paiements=("om_paiements_marchands_nb", "sum"), volume=("om_volume_fcfa", "sum"), retraits=("om_retraits_nb", "sum")).reset_index()
    jour["dow"] = jour.date.dt.dayofweek
    jour["dom"] = jour.date.dt.day
    out = {"source": "Flux Vision Adapté — données SYNTHÉTIQUES (MVP)", "periode": [str(e.date.min().date()), str(e.date.max().date())],
           "communes": {}}
    for c, g in jour.groupby("commune"):
        tot = g[["residents", "navetteurs", "visiteurs", "transfrontaliers"]].sum()
        dow = g.groupby("dow").presence.mean()
        dom = g.groupby("dom").retraits.mean()
        ia = iae[iae.commune == c].sort_values("mois")
        recent = g[g.date >= g.date.max() - pd.Timedelta(days=90)]
        out["communes"][c] = {
            "presence_moyenne_jour": round(float(g.presence.mean())),
            "profils_pct": {k: round(float(100 * v / tot.sum()), 1) for k, v in tot.items()},
            "indice_jour_semaine": {JOURS[i]: round(float(100 * dow[i] / dow.mean())) for i in range(7)},
            "indice_retraits_fin_de_mois": round(float(100 * dom[(dom.index >= 25) | (dom.index <= 3)].mean() / dom.mean())),
            "iae_dernier": round(float(ia.IAE.iloc[-1]), 1),
            "iae_evolution_12_mois_pct": round(float(ia.IAE.iloc[-1] - ia.IAE.iloc[0]), 1),
            "paiements_marchands_pour_1000": round(float(1000 * recent.paiements.sum() / recent.presence.sum()), 2),
            "volume_om_fcfa_par_personne": round(float(recent.volume.sum() / recent.presence.sum())),
            "nb_hexagones": int(e[e.commune == c].h3.nunique()),
        }
    (ICI / "donnees").mkdir(exist_ok=True)
    (ICI / "donnees" / "communes.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(out['communes'])} communes écrites dans donnees/communes.json")


if __name__ == "__main__":
    main()
