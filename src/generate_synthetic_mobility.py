"""Génère de la fréquentation SIMULÉE par zone et par heure (tests du pipeline uniquement).

⚠ FICTIF. Ces valeurs ne mesurent aucun flux réel d'abonnés Orange. Elles sont chargées avec
data_status='SYNTHETIC' et ne doivent jamais être présentées comme observées (CDC §6.2, §13.1).

Principe : fréquentation horaire = population RGPH 2021 de la zone × part présente × profil horaire ×
profil hebdomadaire × bruit. Le profil « business » (hypothèse de test pour Plateau, quartier d'affaires)
concentre la présence en journée ouvrée ; tous les autres sont « residential ». Ces hypothèses servent à
produire des séries plausibles pour tester la prévision (membre 2), pas à décrire la réalité.

Usage : python src/generate_synthetic_mobility.py --days 28 [--zones all|pilot]
"""
from __future__ import annotations

import argparse
import csv
import math
import random
from datetime import timedelta

from oemi_common import PROC, ROOT, log, norm_name, pilot_communes, utcnow

OUT = ROOT / "data" / "synthetic" / "mobility_synthetic.csv"
BUSINESS_ZONES = {"CI-ABJ-PLATEAU"}


def hour_profile(h: int, kind: str) -> float:
    if kind == "business":
        return 0.15 + 1.6 * math.exp(-((h - 13) ** 2) / 18)
    morning = math.exp(-((h - 8) ** 2) / 6)
    evening = math.exp(-((h - 18) ** 2) / 8)
    return 0.35 + 0.7 * morning + 0.9 * evening


def week_profile(weekday: int, kind: str) -> float:  # 0 = lundi
    if kind == "business":
        return 1.0 if weekday < 5 else 0.3
    return 0.9 if weekday < 5 else 1.15


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=28)
    ap.add_argument("--zones", choices=["all", "pilot"], default="pilot")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    pop_path = PROC / "anstat_rgph2021_abidjan.csv"
    if not pop_path.exists():
        raise SystemExit("Lancer d'abord src/extract_anstat.py (population réelle nécessaire).")
    with pop_path.open(encoding="utf-8-sig") as f:
        pops = list(csv.DictReader(f))
    if a.zones == "pilot":
        keep = pilot_communes()
        pops = [p for p in pops if norm_name(p["zone_code"].replace("CI-ABJ-", "").replace("-", " ")) in keep]
    rnd = random.Random(a.seed)
    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    start = today - timedelta(days=a.days)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["zone_code", "period_start", "period_end", "visitors_estimate"])
        for p in pops:
            kind = "business" if p["zone_code"] in BUSINESS_ZONES else "residential"
            base = int(p["population_total"]) * 0.02 if kind == "residential" else 15000
            for d in range(a.days):
                for h in range(24):
                    t0 = start + timedelta(days=d, hours=h)
                    mu = base * hour_profile(h, kind) * week_profile(t0.weekday(), kind)
                    v = max(0, int(rnd.gauss(mu, mu * 0.08)))
                    w.writerow([p["zone_code"], t0.isoformat(sep=" "), (t0 + timedelta(hours=1)).isoformat(sep=" "), v])
                    n += 1
    log.info("Synthétique (FICTIF) : %d lignes, %d zones -> %s", n, len(pops), OUT)


if __name__ == "__main__":
    main()
