"""Extraction ANStat / RGPH 2021 — résultats globaux, district autonome d'Abidjan.

Source officielle : « RGPH-2021 Résultats globaux » (publié par le ministère du Plan et du
Développement, données ANStat/INS), population recensée au 14/12/2021 + ménages.

Le PDF écrit les milliers avec des espaces (« 1 340 083 »), ce qui rend la découpe en colonnes
ambiguë. Plutôt que de deviner, l'analyseur énumère les découpages possibles et ne retient que
celui qui satisfait les invariants du tableau (F + H ≈ total, rapport de masculinité publié,
taille moyenne ≈ total / ménages, avec tolérance). Une ligne ambiguë ou incohérente est REJETÉE, jamais devinée.

Usage :
    python src/extract_anstat.py            # télécharge le PDF (sinon repli sur l'extrait déjà versionné)
    python src/extract_anstat.py --offline  # utilise uniquement l'extrait texte versionné
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from itertools import product
from pathlib import Path

import requests

from oemi_common import PROC, RAW, REF, USER_AGENT, log, norm_name, sha256_file, slug

PDF_URL = "https://plan.gouv.ci/uploads/publications/RGPH2021-RESULTATS-GLOBAUX-VF.pdf"
OUT_DIR = RAW / "anstat_rgph2021"
SNAPSHOT = OUT_DIR / "rgph2021_resultats_globaux_page1_extract.txt"

# Unités du district autonome d'Abidjan telles qu'écrites dans le tableau officiel (page 1)
COMMUNES = ["ABOBO", "ADJAME", "ATTECOUBE", "COCODY", "KOUMASSI", "MARCORY", "PLATEAU", "PORT-BOUET",
            "TREICHVILLE", "YOPOUGON"]
SOUS_PREFECTURES = ["ANYAMA", "BINGERVILLE", "BROFODOUME", "SONGON"]
TOTALS = {"TOTAL-VILLE ABIDJAN ABIDJAN": "TOTAL_VILLE", "TOTAL-S/P ABIDJAN": "TOTAL_SP",
          "DISTRICT AUTONOME ABIDJAN": "TOTAL_DISTRICT"}
DISPLAY = {"ADJAME": "Adjamé", "ATTECOUBE": "Attécoubé", "PORT-BOUET": "Port-Bouët",
           "BROFODOUME": "Brofodoumé"}


def display_name(unit: str) -> str:
    return DISPLAY.get(unit, unit.title())


def _numbers(tokens: list[str]):
    """Énumère les découpages de jetons en nombres (groupes de milliers = 3 chiffres)."""
    def rec(i, k):
        if k == 0:
            if i == len(tokens):
                yield []
            return
        if i >= len(tokens):
            return
        first = tokens[i]
        if len(first) > 3 or (len(first) > 1 and first.startswith("0")):
            return
        val, j = first, i + 1
        while True:
            for rest in rec(j, k - 1):
                yield [int(val)] + rest
            if j < len(tokens) and len(tokens[j]) == 3:
                val += tokens[j]
                j += 1
            else:
                break
    yield from rec(0, 5)


def parse_row(line: str):
    """Retourne (clé_unité, dict) ou None. Lève ValueError si ligne ambiguë/incohérente."""
    s = re.sub(r"\s+", " ", line.strip())
    m = re.match(r"^(?P<label>[A-Za-zÀ-ÿ/'\- ]+?) (?P<rest>\d[\d ]*) (?P<size>\d\.\d)$", s)
    if not m:
        return None
    raw_label = m["label"].upper().strip()
    key = None
    for t in TOTALS:
        if raw_label.endswith(t) or raw_label == t:
            key = TOTALS[t]
    if key is None:
        for u in COMMUNES + SOUS_PREFECTURES:
            if raw_label == u or raw_label.endswith(" " + u):
                key = u
    if key is None:
        return None
    size = float(m["size"])
    tokens = m["rest"].split()
    good = []
    for a, b, total, ratio, hh in _numbers(tokens):
        if abs(a + b - total) > 2 or not (70 <= ratio <= 200) or hh <= 0:
            continue
        # La taille moyenne publiée porte sur les ménages ordinaires (hors collectivités) : elle peut être
        # un peu inférieure à total/ménages (ex. Plateau : 4,54 calculé vs 4,4 publié). Tolérance asymétrique.
        if not (-0.06 <= total / hh - size <= 0.25):
            continue
        # 1re colonne = femmes, 2e = hommes (vérifié via le rapport de masculinité publié)
        if abs(100 * b / a - ratio) <= 1.0:
            good.append(dict(female=a, male=b, total=total, ratio=ratio, households=hh, size=size))
    if len(good) != 1:
        raise ValueError(f"découpage ambigu ou incohérent ({len(good)} solutions) : {line.strip()}")
    return key, good[0]


def parse_text(text: str):
    rows, rejected = {}, []
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        try:
            res = parse_row(line)
        except ValueError as e:
            rejected.append({"line": line.strip(), "reason": str(e)})
            continue
        if res:
            rows[res[0]] = res[1]
    return rows, rejected


def get_text(offline: bool) -> tuple[str, str, str | None]:
    """Retourne (texte, origine, sha256 du PDF si téléchargé)."""
    if not offline:
        try:
            import pdfplumber

            pdf_path = OUT_DIR / "RGPH2021-RESULTATS-GLOBAUX-VF.pdf"
            if not pdf_path.exists():
                r = requests.get(PDF_URL, headers={"User-Agent": USER_AGENT}, timeout=120)
                r.raise_for_status()
                pdf_path.write_bytes(r.content)
            with pdfplumber.open(pdf_path) as pdf:
                text = pdf.pages[0].extract_text() or ""
            return text, "PDF officiel téléchargé", sha256_file(pdf_path)
        except Exception as e:  # réseau, PDF modifié, etc.
            log.warning("Téléchargement/lecture du PDF impossible (%s) — repli sur l'extrait versionné.", e)
    return SNAPSHOT.read_text(encoding="utf-8"), "extrait texte versionné (p.1 du PDF officiel)", None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()
    text, origin, sha = get_text(args.offline)
    rows, rejected = parse_text(text)
    missing = [u for u in COMMUNES + SOUS_PREFECTURES + list(TOTALS.values()) if u not in rows]
    if missing:
        log.warning("Unités non extraites : %s", missing)
    if len(rows) == 0:  # texte du PDF non conforme : repli sur l'extrait versionné
        log.warning("Aucune ligne reconnue dans %s — repli sur l'extrait versionné.", origin)
        text, origin, sha = SNAPSHOT.read_text(encoding="utf-8"), "extrait texte versionné", None
        rows, rejected = parse_text(text)

    PROC.mkdir(parents=True, exist_ok=True)
    zones, pops, totals = [], [], []
    for u in COMMUNES + SOUS_PREFECTURES:
        if u not in rows:
            continue
        r = rows[u]
        level = "COMMUNE" if u in COMMUNES else "SOUS_PREFECTURE"
        zone_code = f"CI-ABJ-{slug(u)}"
        name = display_name(u)
        zones.append(dict(zone_code=zone_code, zone_name=name, zone_level=level, commune=name,
                          departement="Abidjan", district="Abidjan"))
        pops.append(dict(zone_code=zone_code, year_ref=2021, population_total=r["total"],
                         population_male=r["male"], population_female=r["female"],
                         masculinity_ratio=r["ratio"], households=r["households"],
                         avg_household_size=r["size"], source_page=1))
    for k in TOTALS.values():
        if k in rows:
            r = rows[k]
            totals.append(dict(total_key=k, population_total=r["total"], population_male=r["male"],
                               population_female=r["female"], masculinity_ratio=r["ratio"],
                               households=r["households"], avg_household_size=r["size"]))

    def write(path: Path, data: list[dict]):
        if not data:
            return
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0].keys()))
            w.writeheader()
            w.writerows(data)

    write(REF / "zones_abidjan.csv", zones)
    write(PROC / "anstat_rgph2021_abidjan.csv", pops)
    write(PROC / "anstat_rgph2021_abidjan_totaux.csv", totals)
    meta = {"origin": origin, "pdf_url": PDF_URL, "pdf_sha256": sha, "rows_parsed": len(rows),
            "rows_rejected": rejected, "missing": missing}
    (PROC / "anstat_extraction_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("ANStat/RGPH 2021 : %d unités + %d totaux extraits (%s) ; %d lignes rejetées.",
             len(pops), len(totals), origin, len(rejected))


if __name__ == "__main__":
    main()
