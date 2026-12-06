"""Modèles du MVP OEMI : prévision de cash-out (urbain), ITL, IPS, fusion et recommandations.

Principes :
  * validation chronologique stricte (aucune information du futur dans les variables) ;
  * comparaison systématique à une référence naïve ;
  * scores explicables (contributions par famille de facteurs).
"""
from __future__ import annotations

import json
import numpy as np
import pandas as pd
import xgboost as xgb
from scipy.stats import norm
from sklearn.linear_model import LogisticRegression

from config import (COMMUNES, DATA_DIR, EVENTS, HORIZON_MAX, IPS_WEIGHTS, MAJOR_EVENTS,
                    MODEL_DIR, PRIORITY_WEIGHTS, RURAL_HORIZON_WEEKS, RURAL_TEST_START, SEED,
                    URBAN_TEST_START)

# --------------------------------------------------------------------------- métriques
def metrics(y: np.ndarray, p: np.ndarray) -> dict:
    y, p = np.asarray(y, float), np.asarray(p, float)
    return {"MAE": float(np.mean(np.abs(y - p))),
            "RMSE": float(np.sqrt(np.mean((y - p) ** 2))),
            "WAPE": float(np.sum(np.abs(y - p)) / np.sum(np.abs(y)))}


def auc(y: np.ndarray, s: np.ndarray) -> float:
    """AUC ROC (statistique de Mann-Whitney), sans dépendance externe."""
    y = np.asarray(y)
    order = np.argsort(s)
    ranks = np.empty(len(s))
    ranks[order] = np.arange(1, len(s) + 1)
    n1 = y.sum()
    n0 = len(y) - n1
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


# =========================================================================== MODE URBAIN
FEATURE_FAMILIES = {
    "Jour de paie": ["dom", "jours_fin_mois", "periode_paie"],
    "Fêtes et jours fériés": ["veille_fete", "veille_grande_fete", "jour_ferie", "jours_avant_fete"],
    "Jour de marché": ["jour_marche"],
    "Jour de la semaine": ["dow"],
    "Flux de population prévu": ["flux_prevu_rel"],
    "Historique du point": ["log_lag7", "log_lag14", "log_lag21", "log_lag28", "log_rmean28",
                            "cv28", "taux_rupture28"],
    "Profil du point": ["type_code", "commune_code", "log_fonds"],
}
URBAN_FEATURES = [f for fam in FEATURE_FAMILIES.values() for f in fam]
TYPE_CODES = {"Marché": 0, "Gare routière": 1, "Bureaux": 2, "Résidentiel": 3}
COMMUNE_CODES = {c: i for i, c in enumerate(COMMUNES)}


def _calendar_features(dates: pd.Series) -> pd.DataFrame:
    ev_dates = {pd.Timestamp(d): n for d, n in EVENTS.items()}
    ev_sorted = np.array(sorted(ev_dates), dtype="datetime64[ns]")
    d = pd.to_datetime(dates).values.astype("datetime64[ns]")
    idx = np.searchsorted(ev_sorted, d)                      # prochain événement >= date
    idx = np.clip(idx, 0, len(ev_sorted) - 1)
    nxt = ev_sorted[idx]
    days_to = (nxt - d).astype("timedelta64[D]").astype(int)
    days_to = np.where(days_to < 0, 30, days_to)
    names = np.array([ev_dates[pd.Timestamp(x)] for x in nxt])
    dt = pd.to_datetime(dates)
    out = pd.DataFrame({
        "dow": dt.dt.dayofweek.values,
        "dom": dt.dt.day.values,
        "jours_fin_mois": (dt.dt.days_in_month - dt.dt.day).values,
    })
    out["periode_paie"] = ((out.dom >= 25) | (out.dom <= 4)).astype(int)
    out["jour_ferie"] = (days_to == 0).astype(int)
    out["veille_fete"] = ((days_to >= 1) & (days_to <= 3)).astype(int)
    out["veille_grande_fete"] = (out.veille_fete.astype(bool) & np.isin(names, list(MAJOR_EVENTS))).astype(int)
    out["jours_avant_fete"] = np.minimum(days_to, 30)
    out["prochaine_fete"] = names
    return out


def build_urban_frame(daily: pd.DataFrame, points: pd.DataFrame, flux: pd.DataFrame,
                      horizon: int = 1, seed: int = SEED) -> pd.DataFrame:
    """Une ligne = (point, date cible). Les variables d'historique s'arrêtent à J-7, donc
    elles sont disponibles pour tout horizon de 1 à 7 jours. Le flux de population est une
    *prévision* (bruit croissant avec l'horizon), comme le fournirait la branche Mobilité."""
    rng = np.random.default_rng(seed + horizon)
    df = daily.drop(columns=["veille_fete"], errors="ignore").sort_values(["point_id", "date"]).copy()
    g = df.groupby("point_id")
    log_out = np.log(df.cash_out_fcfa)
    for k in (7, 14, 21, 28):
        df[f"log_lag{k}"] = g.cash_out_fcfa.shift(k).pipe(np.log)
    shifted = g.cash_out_fcfa.shift(7)
    roll = shifted.groupby(df.point_id).rolling(28, min_periods=20)
    df["rmean28"] = roll.mean().reset_index(level=0, drop=True)
    df["log_rmean28"] = np.log(df.rmean28)
    df["cv28"] = roll.std().reset_index(level=0, drop=True) / df.rmean28
    df["taux_rupture28"] = g.rupture.shift(7).groupby(df.point_id).rolling(28, min_periods=20) \
        .mean().reset_index(level=0, drop=True)
    df["cashin_ref"] = g.cash_in_fcfa.shift(7).groupby(df.point_id).rolling(28, min_periods=20) \
        .mean().reset_index(level=0, drop=True)
    df["log_y"] = log_out

    df = df.merge(points[["point_id", "commune", "type", "lat", "lon"]], on="point_id")
    cal = _calendar_features(df.date)
    df = pd.concat([df.reset_index(drop=True), cal], axis=1)
    market = {c: v[3] for c, v in COMMUNES.items()}
    df["jour_marche"] = (df.dow == df.commune.map(market)).astype(int)

    fl = flux.copy()
    fl["flux_rel"] = fl.flux_presence / fl.groupby("commune").flux_presence.transform("mean")
    df = df.merge(fl[["date", "commune", "flux_rel"]], on=["date", "commune"], how="left")
    df["flux_prevu_rel"] = df.flux_rel * rng.lognormal(0, 0.012 * horizon, len(df))
    df["type_code"] = df.type.map(TYPE_CODES)
    df["commune_code"] = df.commune.map(COMMUNE_CODES)
    df["log_fonds"] = np.log(df.fonds_caisse_fcfa)
    df["horizon"] = horizon
    return df.dropna(subset=["log_lag28", "log_rmean28", "taux_rupture28"]).reset_index(drop=True)


def train_urban(frame: pd.DataFrame) -> tuple[xgb.XGBRegressor, dict]:
    train = frame[frame.date < URBAN_TEST_START]
    model = xgb.XGBRegressor(n_estimators=600, learning_rate=0.05, max_depth=6, subsample=0.8,
                             colsample_bytree=0.8, min_child_weight=20, random_state=SEED,
                             n_jobs=4, objective="reg:squarederror")
    # on retient les 2 derniers mois du train pour l'arrêt anticipé (pas de fuite vers le test)
    cut = pd.Timestamp(URBAN_TEST_START) - pd.Timedelta(days=60)
    tr, va = train[train.date < cut], train[train.date >= cut]
    model.set_params(early_stopping_rounds=40)
    model.fit(tr[URBAN_FEATURES], tr.log_y - tr.log_rmean28,
              eval_set=[(va[URBAN_FEATURES], va.log_y - va.log_rmean28)], verbose=False)
    # dispersion résiduelle (échelle log) par type, estimée sur la validation
    res = va.log_y - (va.log_rmean28 + model.predict(va[URBAN_FEATURES]))
    sigma = res.groupby(va.type).std().to_dict()
    naive_res = va.log_y - va.log_lag7
    sigma_naive = naive_res.groupby(va.type).std().to_dict()
    # calibration logistique (Platt) des probabilités sur la validation : monotone et lisse
    seuil = np.log(va.fonds_caisse_fcfa + 0.5 * va.cashin_ref)
    raw = 1 - norm.cdf((seuil - (va.log_rmean28 + model.predict(va[URBAN_FEATURES]))) / va.type.map(sigma))
    raw_n = 1 - norm.cdf((seuil - va.log_lag7) / va.type.map(sigma_naive))
    cal = LogisticRegression().fit(_logit(raw).reshape(-1, 1), va.rupture)
    cal_n = LogisticRegression().fit(_logit(raw_n).reshape(-1, 1), va.rupture)
    return model, {"sigma": sigma, "sigma_naive": sigma_naive, "best_iteration": int(model.best_iteration),
                   "calib": [float(cal.coef_[0, 0]), float(cal.intercept_[0])],
                   "calib_naive": [float(cal_n.coef_[0, 0]), float(cal_n.intercept_[0])]}


def _logit(p):
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def _platt(p, ab):
    return 1 / (1 + np.exp(-(ab[0] * _logit(p) + ab[1])))


def predict_urban(model: xgb.XGBRegressor, info: dict, frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    mu = out.log_rmean28 + model.predict(out[URBAN_FEATURES])
    s = out.type.map(info["sigma"]).values
    out["prev_cash_out"] = np.exp(mu + s ** 2 / 2)
    out["prev_naive"] = np.exp(out.log_lag7)          # référence : même jour la semaine passée
    seuil = out.fonds_caisse_fcfa + 0.5 * out.cashin_ref
    out["ITL"] = _platt(1 - norm.cdf((np.log(seuil) - mu) / s), info["calib"])
    s_n = out.type.map(info["sigma_naive"]).values
    out["ITL_naive"] = _platt(1 - norm.cdf((np.log(seuil) - out.log_lag7) / s_n), info["calib_naive"])
    out["besoin_complement_fcfa"] = np.maximum(0, out.prev_cash_out - seuil)
    out["excedent_fcfa"] = np.maximum(0, seuil - out.prev_cash_out * 1.25)
    return out


def explain_urban(model: xgb.XGBRegressor, rows: pd.DataFrame) -> pd.DataFrame:
    """Contributions (SHAP natif XGBoost) agrégées par famille, exprimées en % d'effet sur la
    demande prévue par rapport au niveau habituel du point."""
    contrib = model.get_booster().predict(xgb.DMatrix(rows[URBAN_FEATURES]), pred_contribs=True)
    contrib = pd.DataFrame(contrib[:, :-1], columns=URBAN_FEATURES, index=rows.index)
    fam = pd.DataFrame({f: contrib[cols].sum(axis=1) for f, cols in FEATURE_FAMILIES.items()})
    return (np.exp(fam) - 1) * 100


def capture_rate(y: np.ndarray, score: np.ndarray, dates: np.ndarray, share: float = 0.2) -> float:
    """Part des ruptures réelles captées si l'on réapprovisionne chaque jour les `share`
    points au score le plus élevé (indicateur opérationnel)."""
    df = pd.DataFrame({"y": y, "s": score, "d": dates})
    df["rk"] = df.groupby("d").s.rank(ascending=False, pct=True)
    return float(df.loc[df.rk <= share, "y"].sum() / df.y.sum())


def rebalancing(day: pd.DataFrame, max_km: float = 3.0, itl_min: float = 0.5) -> pd.DataFrame:
    """Appariement glouton : points en tension ← points voisins excédentaires."""
    need = day[(day.ITL >= itl_min) & (day.besoin_complement_fcfa > 0)].sort_values("ITL", ascending=False)
    give = day[(day.ITL < 0.15) & (day.excedent_fcfa > 0)].copy()
    stock = give.set_index("point_id").excedent_fcfa.to_dict()
    recos = []
    for r in need.itertuples():
        if give.empty:
            break
        d = haversine(r.lat, r.lon, give.lat.values, give.lon.values)
        for j in np.argsort(d):
            if d[j] > max_km:
                break
            pid = give.point_id.iloc[j]
            if stock[pid] <= 0:
                continue
            amount = min(stock[pid], r.besoin_complement_fcfa)
            stock[pid] -= amount
            recos.append({"point_en_tension": r.point_id, "commune": r.commune, "ITL": r.ITL,
                          "point_donneur": pid, "distance_km": round(float(d[j]), 2),
                          "montant_fcfa": round(amount, -4)})
            break
        else:
            recos.append({"point_en_tension": r.point_id, "commune": r.commune, "ITL": r.ITL,
                          "point_donneur": "Super-distributeur / banque", "distance_km": None,
                          "montant_fcfa": round(r.besoin_complement_fcfa, -4)})
    return pd.DataFrame(recos)


def underserved_zones(day: pd.DataFrame, cell: float = 0.012) -> pd.DataFrame:
    """Cellules (~1,3 km) où la demande prévue par point et la tension sont élevées :
    candidates à l'ouverture d'un nouveau point."""
    d = day.copy()
    d["cell_lat"] = (d.lat / cell).round() * cell
    d["cell_lon"] = (d.lon / cell).round() * cell
    z = d.groupby(["cell_lat", "cell_lon"]).agg(
        commune=("commune", lambda s: s.mode().iat[0]), nb_points=("point_id", "size"),
        demande_prevue_fcfa=("prev_cash_out", "sum"), ITL_moyen=("ITL", "mean")).reset_index()
    z["demande_par_point"] = z.demande_prevue_fcfa / z.nb_points
    z["score_ouverture"] = 100 * (z.ITL_moyen.rank(pct=True) * 0.6 + z.demande_par_point.rank(pct=True) * 0.4)
    return z.sort_values("score_ouverture", ascending=False)


def haversine(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp, dl = p2 - p1, np.radians(lon2 - lon1)
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


# =========================================================================== MODE RURAL
RURAL_FEATURES = ["intensite_calendrier", "revenus_prevus_log", "flux_prevus_log", "log_lag52",
                  "log_dernier_obs", "log_rmean8", "production_relative", "densite_cooperatives",
                  "accessibilite", "filiere_code", "semaine_annee"]


def build_rural_frame(rural: pd.DataFrame, locs: pd.DataFrame, h: int = RURAL_HORIZON_WEEKS,
                      seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    df = rural.sort_values(["localite", "semaine"]).merge(
        locs[["localite", "production_relative", "densite_cooperatives", "accessibilite", "lat", "lon"]])
    g = df.groupby("localite")
    df["log_lag52"] = np.log(g.besoin_liquidite_fcfa.shift(52))
    # dernière observation disponible à l'origine (t-h), avec report si semaine manquante
    df["log_dernier_obs"] = np.log(g.besoin_liquidite_fcfa.transform(lambda s: s.ffill().shift(h)))
    df["log_rmean8"] = np.log(g.besoin_liquidite_fcfa.transform(
        lambda s: s.shift(h).rolling(8, min_periods=4).mean()))
    # revenus et flux : prévisions (calendrier officiel + estimations de récolte), bruitées
    df["revenus_prevus"] = df.revenus_agricoles_fcfa * rng.lognormal(0, 0.12, len(df))
    df["flux_prevus"] = df.flux_saisonniers * rng.lognormal(0, 0.10, len(df))
    df["revenus_prevus_log"] = np.log1p(df.revenus_prevus)
    df["flux_prevus_log"] = np.log1p(df.flux_prevus)
    df["filiere_code"] = (df.filiere == "anacarde").astype(int)
    df["semaine_annee"] = df.semaine.dt.isocalendar().week.astype(int).values
    df["log_y"] = np.log(df.besoin_liquidite_fcfa)
    # complétude des données sur les 12 semaines précédant l'origine
    df["completude"] = g.besoin_liquidite_fcfa.transform(
        lambda s: s.notna().astype(float).shift(h).rolling(12, min_periods=1).mean())
    return df


def train_rural(frame: pd.DataFrame) -> tuple[xgb.XGBRegressor, dict]:
    tr = frame[(frame.semaine < RURAL_TEST_START) & frame.log_y.notna() & frame.log_lag52.notna()]
    model = xgb.XGBRegressor(n_estimators=400, learning_rate=0.04, max_depth=4, subsample=0.85,
                             colsample_bytree=0.85, min_child_weight=5, random_state=SEED, n_jobs=4)
    # dispersion estimée hors échantillon : modèle entraîné sans la dernière année du train
    cut = pd.Timestamp(RURAL_TEST_START) - pd.Timedelta(weeks=52)
    early, late = tr[tr.semaine < cut], tr[tr.semaine >= cut]
    model.fit(early[RURAL_FEATURES], early.log_y)
    sigma = float((late.log_y - model.predict(late[RURAL_FEATURES])).std())
    model.fit(tr[RURAL_FEATURES], tr.log_y)                # ré-entraînement sur tout le train
    return model, {"sigma": sigma}


def compute_ips(frame: pd.DataFrame, weights: dict | None = None) -> pd.DataFrame:
    """IPS 0-100 : normalisation min-max sur la période de référence (avant test) puis pondération."""
    w = weights or IPS_WEIGHTS
    ref = frame[frame.semaine < RURAL_TEST_START]
    comp = {
        "calendrier": frame.intensite_calendrier,
        "flux_saisonniers": frame.flux_prevus,
        "revenus_attendus": frame.revenus_prevus,
        "cooperatives": frame.densite_cooperatives,
        "accessibilite": frame.accessibilite,
    }
    ref_comp = {
        "calendrier": ref.intensite_calendrier, "flux_saisonniers": ref.flux_prevus,
        "revenus_attendus": ref.revenus_prevus, "cooperatives": ref.densite_cooperatives,
        "accessibilite": ref.accessibilite,
    }
    out = frame.copy()
    total = sum(w.values())
    out["IPS"] = 0.0
    for k, v in comp.items():
        lo, hi = ref_comp[k].quantile(0.01), ref_comp[k].quantile(0.99)
        n = ((v - lo) / (hi - lo)).clip(0, 1)
        out[f"n_{k}"] = n
        out["IPS"] += 100 * w[k] / total * n
    out["score_priorite"] = PRIORITY_WEIGHTS["indice"] * out.IPS + \
        PRIORITY_WEIGHTS["completude"] * 100 * out.completude.fillna(0)
    return out


# =========================================================================== persistance
def save_json(obj: dict, name: str) -> None:
    MODEL_DIR.mkdir(exist_ok=True, parents=True)
    (MODEL_DIR / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False))


def load_inputs():
    daily = pd.read_parquet(DATA_DIR / "urban_daily.parquet")
    points = pd.read_csv(DATA_DIR / "points_om.csv")
    flux = pd.read_parquet(DATA_DIR / "commune_flux.parquet")
    rural = pd.read_parquet(DATA_DIR / "rural_weekly.parquet")
    locs = pd.read_csv(DATA_DIR / "localities.csv")
    return daily, points, flux, rural, locs
