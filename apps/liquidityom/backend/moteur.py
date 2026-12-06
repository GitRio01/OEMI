"""Moteur de prévision de l'application : exécute le modèle XGBoost entraîné (src/pipeline.py) et
en tire, pour chaque point Orange Money :

* le risque de rupture de cash jour par jour (J+1 … J+7), personnalisé avec le solde du point ;
* la projection des soldes espèces et électronique (UV) sans réapprovisionnement ;
* la date de rupture prévue et le montant à prévoir ;
* un calendrier des jours à risque au-delà de J+7 (historique du point et de sa localité).

Les données sont SYNTHÉTIQUES. La « date de référence » joue le rôle d'« aujourd'hui » : elle doit
tomber dans la période de test du modèle (juillet → octobre 2026), jamais vue à l'entraînement.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
from datetime import date
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.stats import norm

import reglages  # ajoute src/ (pipeline) au chemin d'import
from reglages import SEUIL_ALERTE_DEFAUT

import config as SRC_CFG  # src/config.py du pipeline  # noqa: E402
from models import (FEATURE_FAMILIES, _calendar_features, _platt, build_urban_frame,  # noqa: E402
                    explain_urban, haversine, predict_urban, rebalancing)

log = logging.getLogger("oemi.moteur")
HORIZON = 7
Z90 = 1.2816                       # quantile 90 % de la loi normale (montant prudent)
NOMS_FAMILLES = list(FEATURE_FAMILIES)


def niveau(p: float, seuil: float = SEUIL_ALERTE_DEFAUT) -> str:
    if p >= max(seuil, 0.6):
        return "eleve"
    if p >= min(seuil, 0.3):
        return "modere"
    return "faible"


def _arrondi_sup(x: float, pas: int = 10_000) -> int:
    return int(np.ceil(max(0.0, x) / pas) * pas)


class Moteur:
    def __init__(self):
        import xgboost as xgb
        d = SRC_CFG.DATA_DIR
        self.daily = pd.read_parquet(d / "urban_daily.parquet")
        self.points = pd.read_csv(d / "points_om.csv")
        self.flux = pd.read_parquet(d / "commune_flux.parquet")
        self.rural_df = pd.read_parquet(d / "rural_scores.parquet")
        self.modele = xgb.XGBRegressor()
        self.modele.load_model(SRC_CFG.MODEL_DIR / "urban_xgb.json")
        self.info = json.loads((SRC_CFG.MODEL_DIR / "urban_info.json").read_text(encoding="utf-8"))
        self.points_idx = self.points.set_index("point_id")
        self.debut_test = pd.Timestamp(SRC_CFG.URBAN_TEST_START)
        fin = self.daily.date.max()
        self.date_min = (self.debut_test - pd.Timedelta(days=1)).date()
        self.date_max = (fin - pd.Timedelta(days=HORIZON)).date()
        self._frames: dict[int, pd.DataFrame] | None = None
        self._verrou = threading.Lock()
        self._taux_contexte()

    # ------------------------------------------------------------------ préparation
    def _frames_horizons(self) -> dict[int, pd.DataFrame]:
        """Tables de variables du modèle, une par horizon (calculées une fois, ~5 s)."""
        if self._frames is None:
            with self._verrou:
                if self._frames is None:
                    log.info("Préparation des variables du modèle (7 horizons)…")
                    fr = {}
                    for h in range(1, HORIZON + 1):
                        f = build_urban_frame(self.daily, self.points, self.flux, horizon=h)
                        fr[h] = f[f.date >= self.debut_test].reset_index(drop=True)
                    self._frames = fr
        return self._frames

    def _taux_contexte(self):
        """Taux de rupture historiques (avant la période de test) par point et par contexte
        calendaire : sert au calendrier au-delà de l'horizon du modèle."""
        h = self.daily[self.daily.date < self.debut_test][["date", "point_id", "rupture"]].copy()
        h = h.merge(self.points[["point_id", "commune"]], on="point_id")
        cal = _calendar_features(h.date)
        h["periode_paie"] = cal.periode_paie.values
        h["veille_fete"] = cal.veille_fete.values
        marche = {c: v[3] for c, v in SRC_CFG.COMMUNES.items()}
        h["jour_marche"] = (h.date.dt.dayofweek == h.commune.map(marche)).astype(int).values
        cles = ["periode_paie", "veille_fete", "jour_marche"]
        com = h.groupby(["commune"] + cles).rupture.agg(["sum", "count"]).reset_index()
        com["taux_commune"] = com["sum"] / com["count"]
        pt = h.groupby(["point_id", "commune"] + cles).rupture.agg(["sum", "count"]).reset_index()
        pt = pt.merge(com[["commune"] + cles + ["taux_commune"]], on=["commune"] + cles, how="left")
        m = 20.0                                                   # lissage vers la commune
        pt["taux"] = (pt["sum"] + m * pt.taux_commune) / (pt["count"] + m)
        self.taux_ctx = pt.set_index(["point_id"] + cles).taux.to_dict()
        self.taux_base = h.groupby("point_id").rupture.mean().to_dict()

    # ------------------------------------------------------------------ exécution du modèle
    @lru_cache(maxsize=32)
    def previsions(self, ref: str) -> pd.DataFrame:
        """Exécute le modèle pour la date de référence : une ligne par (point, horizon)."""
        r = pd.Timestamp(ref)
        parts = []
        for h, f in self._frames_horizons().items():
            jour = f[f.date == r + pd.Timedelta(days=h)]
            if jour.empty:
                continue
            p = predict_urban(self.modele, self.info, jour)
            e = explain_urban(self.modele, p)
            p = p.assign(**{"effet_" + k: e[k].values for k in e.columns})
            parts.append(p)
        if not parts:
            raise ValueError(f"Aucune donnée pour la date {ref}.")
        out = pd.concat(parts, ignore_index=True)
        s = out.type.map(self.info["sigma"]).values
        out["sigma"] = s
        out["mu"] = np.log(out.prev_cash_out) - s ** 2 / 2
        out["date_str"] = out.date.dt.strftime("%Y-%m-%d")
        return out

    def borne(self, ref: str | None) -> str:
        d = pd.Timestamp(ref).date() if ref else date.fromisoformat(reglages.DATE_REFERENCE_DEFAUT)
        d = min(max(d, self.date_min), self.date_max)
        return d.isoformat()

    # ------------------------------------------------------------------ soldes
    def solde_simule(self, point_id: str, ref: str) -> dict:
        """Solde de démonstration (si le prestataire n'a rien déclaré) : reproductible."""
        pt = self.points_idx.loc[point_id]
        g = np.random.default_rng(int(hashlib.sha1(f"{point_id}|{ref}".encode()).hexdigest()[:8], 16))
        especes = pt.fonds_caisse_fcfa * g.uniform(0.45, 1.05)
        uv = pt.cashout_base_fcfa * pt.ratio_cashin * g.uniform(0.5, 1.6)
        return {"especes": _arrondi_sup(especes, 5000), "uv": _arrondi_sup(uv, 5000), "source": "simulation"}

    def risque(self, solde_debut, cashin_ref, mu, sigma) -> np.ndarray:
        seuil = np.maximum(np.asarray(solde_debut, float) + 0.5 * np.asarray(cashin_ref, float), 1.0)
        return _platt(1 - norm.cdf((np.log(seuil) - mu) / sigma), self.info["calib"])

    # ------------------------------------------------------------------ simulation d'un point
    def _simuler(self, lignes: list, especes: float, uv: float, fonds: float, seuil: float) -> dict:
        """Deux lectures complémentaires, jour par jour :
        * risque : probabilité de rupture si le prestataire repart chaque matin de son fonds habituel
          (à J+1, c'est son solde réel) : ce sont les « jours à risque » ;
        * autonomie : jusqu'à quand le solde actuel suffit-il, sans aucun réapprovisionnement ?"""
        jours, b, u = [], float(especes), float(uv)
        for r in lignes:
            debut = b if r.horizon == 1 else max(fonds, b)
            risque = float(self.risque(debut, r.cashin_ref, r.mu, r.sigma))
            risque_sans = float(self.risque(b, r.cashin_ref, r.mu, r.sigma))
            q90 = float(np.exp(r.mu + Z90 * r.sigma))
            uv_dispo = u + 0.5 * r.prev_cash_out
            effets = {k: round(float(r["effet_" + k]), 1) for k in NOMS_FAMILLES}
            jours.append({
                "date": r.date_str, "horizon": int(r.horizon),
                "retraits_prevus": round(float(r.prev_cash_out), -3), "depots_prevus": round(float(r.cashin_ref), -3),
                "retraits_prudents": round(q90, -3),
                "especes_debut": round(debut, -3), "especes_sans_reappro": round(b, -3), "uv_debut": round(u, -3),
                "risque": round(risque, 3), "risque_sans_reappro": round(risque_sans, 3),
                "niveau": niveau(risque, seuil),
                "epuise": bool(r.prev_cash_out > b + r.cashin_ref or risque_sans >= 0.8),
                "montant_especes": _arrondi_sup(q90 - (debut + 0.5 * r.cashin_ref)),
                "uv_insuffisant": bool(r.cashin_ref > uv_dispo),
                "montant_uv": _arrondi_sup(r.cashin_ref * 1.2 - uv_dispo),
                "raisons": raisons(r, effets), "effets": effets,
            })
            b = max(0.0, b + r.cashin_ref - r.prev_cash_out)
            u = max(0.0, u + r.prev_cash_out - r.cashin_ref)
        alerte = next((j for j in jours if j["risque"] >= seuil), None)
        epuise = next((j for j in jours if j["epuise"]), None)
        uv_alerte = next((j for j in jours if j["uv_insuffisant"]), None)
        rmax = max(j["risque"] for j in jours)
        return {
            "jours": jours, "risque_demain": jours[0]["risque"], "risque_max": rmax, "niveau": niveau(rmax, seuil),
            "date_rupture": alerte["date"] if alerte else None,
            "jours_avant_rupture": alerte["horizon"] if alerte else None,
            "montant_a_prevoir": alerte["montant_especes"] if alerte else 0,
            "date_epuisement": epuise["date"] if epuise else None,
            "autonomie_jours": (epuise["horizon"] - 1) if epuise else HORIZON,
            "date_manque_uv": uv_alerte["date"] if uv_alerte else None,
            "montant_uv_a_prevoir": uv_alerte["montant_uv"] if uv_alerte else 0,
        }

    def projection(self, point_id: str, ref: str, especes: float, uv: float,
                   seuil: float = SEUIL_ALERTE_DEFAUT) -> dict:
        p = self.previsions(ref)
        p = p[p.point_id == point_id].sort_values("horizon")
        if p.empty:
            raise KeyError(point_id)
        pt = self.points_idx.loc[point_id]
        sim = self._simuler([Ligne(x) for x in p.to_dict("records")], especes, uv, float(pt.fonds_caisse_fcfa), seuil)
        return {"point_id": point_id, "commune": pt.commune, "type": pt.type, "lat": float(pt.lat), "lon": float(pt.lon),
                "fonds_habituel": float(pt.fonds_caisse_fcfa), "date_reference": ref, "especes": especes, "uv": uv,
                "seuil": seuil, **sim}

    def calendrier(self, point_id: str, ref: str, especes: float, uv: float, nb_jours: int = 30,
                   seuil: float = SEUIL_ALERTE_DEFAUT) -> list[dict]:
        proj = self.projection(point_id, ref, especes, uv, seuil)
        out = [{"date": j["date"], "source": "modele", "score": j["risque"], "niveau": j["niveau"],
                "raisons": j["raisons"], "montant": j["montant_especes"]} for j in proj["jours"]]
        pt = self.points_idx.loc[point_id]
        marche = SRC_CFG.COMMUNES[pt.commune][3]
        base = self.taux_base.get(point_id, 0.05)
        debut = pd.Timestamp(ref) + pd.Timedelta(days=HORIZON + 1)
        dates = pd.Series(pd.date_range(debut, periods=max(0, nb_jours - HORIZON)))
        if len(dates):
            cal = _calendar_features(dates)
            for i, d in enumerate(dates):
                c = cal.iloc[i]
                jm = int(d.dayofweek == marche)
                t = self.taux_ctx.get((point_id, int(c.periode_paie), int(c.veille_fete), jm), base)
                niv = "eleve" if (t >= 0.30 or t >= 3 * base) else "modere" if (t >= 0.15 or t >= 1.8 * base) else "faible"
                rs = []
                if c.periode_paie:
                    rs.append("Période de paie")
                if c.veille_fete:
                    rs.append(f"Veille de {c.prochaine_fete}")
                if c.jour_ferie:
                    rs.append(f"{c.prochaine_fete} (férié)")
                if jm:
                    rs.append("Jour de marché")
                out.append({"date": d.strftime("%Y-%m-%d"), "source": "calendrier", "score": round(float(t), 3),
                            "niveau": niv, "raisons": rs, "montant": None})
        return out

    def historique(self, point_id: str, ref: str, nb: int = 30) -> list[dict]:
        r = pd.Timestamp(ref)
        h = self.daily[(self.daily.point_id == point_id) & (self.daily.date <= r) & (self.daily.date > r - pd.Timedelta(days=nb))]
        return [{"date": d.strftime("%Y-%m-%d"), "retraits": float(o), "depots": float(i), "rupture": int(x)}
                for d, o, i, x in zip(h.date, h.cash_out_fcfa, h.cash_in_fcfa, h.rupture)]

    def voisins(self, point_id: str, ref: str, km: float = 3.0, n: int = 5) -> list[dict]:
        p = self.previsions(ref)
        j1 = p[p.horizon == 1].set_index("point_id")
        me = self.points_idx.loc[point_id]
        autres = j1.drop(index=point_id)
        d = haversine(me.lat, me.lon, autres.lat.values, autres.lon.values)
        autres = autres.assign(distance_km=d)
        autres = autres[autres.distance_km <= km].sort_values("distance_km").head(n)
        return [{"point_id": i, "commune": r.commune, "type": r.type, "distance_km": round(float(r.distance_km), 2),
                 "risque_demain": round(float(r.ITL), 3), "niveau": niveau(float(r.ITL))} for i, r in autres.iterrows()]

    # ------------------------------------------------------------------ réseau
    def reseau(self, ref: str, soldes: dict[str, dict], seuil: float = SEUIL_ALERTE_DEFAUT) -> pd.DataFrame:
        """Une ligne par point : risque jour par jour, date de rupture, autonomie, montants."""
        p = self.previsions(ref).sort_values(["point_id", "horizon"])
        lignes = []
        for pid, g in p.groupby("point_id", sort=False):
            s = soldes.get(pid) or self.solde_simule(pid, ref)
            g0 = g.iloc[0]
            sim = self._simuler([Ligne(x) for x in g.to_dict("records")], float(s["especes"]), float(s["uv"]),
                                float(g0.fonds_caisse_fcfa), seuil)
            jours = sim.pop("jours")
            lignes.append({"point_id": pid, "commune": g0.commune, "type": g0.type, "lat": float(g0.lat), "lon": float(g0.lon),
                           "especes": s["especes"], "uv": s["uv"], "source_solde": s.get("source", "simulation"),
                           "fonds_habituel": float(g0.fonds_caisse_fcfa),
                           "risques": [j["risque"] for j in jours], **sim,
                           "raisons_rupture": next((j["raisons"] for j in jours if j["date"] == sim["date_rupture"]), []),
                           "retraits_prevus_demain": round(float(g0.prev_cash_out), -3),
                           "retraits_prevus_7j": round(float(g.prev_cash_out.sum()), -3)})
        df = pd.DataFrame(lignes)
        df["jours_avant_rupture"] = df.jours_avant_rupture.astype("Int64")
        return df

    def reequilibrage(self, ref: str, horizon: int = 1, km: float = 3.0, seuil: float = 0.5) -> list[dict]:
        p = self.previsions(ref)
        r = rebalancing(p[p.horizon == horizon], max_km=km, itl_min=seuil)
        return json.loads(r.to_json(orient="records", force_ascii=False)) if len(r) else []

    def rural(self, ref: str, nb_semaines: int = 6) -> dict:
        r = pd.Timestamp(ref)
        sem = self.rural_df[(self.rural_df.semaine >= r - pd.Timedelta(days=6)) & (self.rural_df.semaine < r + pd.Timedelta(weeks=nb_semaines))]
        if sem.empty:
            sem = self.rural_df[self.rural_df.semaine >= self.rural_df.semaine.max() - pd.Timedelta(weeks=nb_semaines)]
        lignes = []
        for loc, g in sem.sort_values("semaine").groupby("localite"):
            g0 = g.iloc[0]
            lignes.append({"localite": loc, "zone": g0.zone, "filiere": g0.filiere, "lat": float(g0.lat), "lon": float(g0.lon),
                           "semaines": g.semaine.dt.strftime("%Y-%m-%d").tolist(),
                           "ips": [round(float(x), 1) for x in g.IPS], "besoin": [round(float(x), -5) for x in g.prev_besoin],
                           "ips_max": round(float(g.IPS.max()), 1), "besoin_total": round(float(g.prev_besoin.sum()), -5)})
        lignes.sort(key=lambda x: -x["ips_max"])
        return {"localites": lignes}


class Ligne(dict):
    """Ligne de prévision accessible par attribut (r.mu) ou par clé (r["effet_Jour de paie"])."""
    __getattr__ = dict.get


def raisons(r, effets: dict) -> list[str]:
    rs = []
    if r.periode_paie:
        rs.append("Période de paie")
    if r.veille_fete:
        rs.append(f"Veille de {r.prochaine_fete}")
    if getattr(r, "jour_ferie", 0):
        rs.append(f"{r.prochaine_fete} (férié)")
    if r.jour_marche:
        rs.append("Jour de marché")
    if effets.get("Flux de population prévu", 0) >= 8:
        rs.append("Forte affluence prévue")
    if effets.get("Historique du point", 0) >= 15:
        rs.append("Activité récente en hausse")
    return rs


_MOTEUR: Moteur | None = None


def moteur() -> Moteur:
    global _MOTEUR
    if _MOTEUR is None:
        _MOTEUR = Moteur()
    return _MOTEUR


def jours_fr(d: str) -> str:
    j = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
    m = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
    x = date.fromisoformat(d)
    return f"{j[x.weekday()]} {x.day} {m[x.month - 1]}"

