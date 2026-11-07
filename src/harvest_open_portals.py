"""Inventaire et téléchargement de données ouvertes (annexe B du cahier des charges).

Portails interrogés (API détectée automatiquement : udata ou CKAN) :
  * data.gouv.ci  — Portail national des données ouvertes de Côte d'Ivoire (annexe B)
  * HDX           — Humanitarian Data Exchange (CKAN) : limites administratives, etc. (source complémentaire)
et fichiers de référence géographique :
  * geoBoundaries (CIV ADM1-ADM3) — limites administratives sous licence ouverte (source complémentaire)

IMPORTANT : l'API exacte de data.gouv.ci n'a pas pu être vérifiée depuis l'environnement de
développement (accès réseau restreint). Le script essaie les deux dialectes (udata puis CKAN), journalise
ce qui répond, et produit un INVENTAIRE (CSV) que l'équipe valide manuellement avant tout chargement
(décision « inventaire des données ouvertes effectivement disponibles », annexe C). Les licences sont
recopiées telles que publiées ; rien n'est supposé libre de droits.

Usage :
    python src/harvest_open_portals.py --inventory            # inventaire seul (rapide)
    python src/harvest_open_portals.py --download-boundaries  # geoBoundaries ADM1..ADM3
    python src/harvest_open_portals.py --download --max-mb 50 # télécharge CSV/GeoJSON/XLSX de l'inventaire
"""
from __future__ import annotations

import argparse
import csv
import json
import re

import requests

from oemi_common import RAW, USER_AGENT, log, sha256_file, utcnow

OUT = RAW / "open_portals"
GEO = RAW / "geoboundaries"
OUT.mkdir(parents=True, exist_ok=True)
GEO.mkdir(parents=True, exist_ok=True)
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json"}
QUERIES = ["abidjan", "commune", "marché", "recensement", "population", "limites administratives",
           "santé", "école", "transport", "route", "commerce", "entreprise"]
WANTED_FORMATS = {"csv", "geojson", "json", "xlsx", "xls", "zip", "shp", "kml"}
GEOBOUNDARIES = ("https://media.githubusercontent.com/media/wmgeolab/geoBoundaries/main/releaseData/"
                 "gbOpen/CIV/{lvl}/geoBoundaries-CIV-{lvl}_simplified.geojson")


def search_udata(base: str, q: str):
    r = requests.get(f"{base}/api/1/datasets/", params={"q": q, "page_size": 50}, headers=HEADERS, timeout=60)
    r.raise_for_status()
    for d in r.json().get("data", []):
        for res in d.get("resources", []):
            yield dict(title=d.get("title"), org=(d.get("organization") or {}).get("name"),
                       license=d.get("license"), format=(res.get("format") or "").lower(),
                       url=res.get("url"), dataset_page=d.get("page"), modified=d.get("last_modified"))


def search_ckan(base: str, q: str):
    r = requests.get(f"{base}/api/3/action/package_search", params={"q": q, "rows": 50}, headers=HEADERS, timeout=60)
    r.raise_for_status()
    for d in r.json().get("result", {}).get("results", []):
        for res in d.get("resources", []):
            yield dict(title=d.get("title"), org=(d.get("organization") or {}).get("title"),
                       license=d.get("license_title"), format=(res.get("format") or "").lower(),
                       url=res.get("url"), dataset_page=f"{base}/dataset/{d.get('name')}",
                       modified=d.get("metadata_modified"))


def inventory(portals: dict[str, str]) -> list[dict]:
    rows = []
    for name, base in portals.items():
        worked = False
        for dialect, fn in (("udata", search_udata), ("ckan", search_ckan)):
            try:
                found = 0
                for q in QUERIES:
                    for row in fn(base, q):
                        rows.append({"portal": name, "api": dialect, "query": q, **row})
                        found += 1
                log.info("%s : API %s OK (%d ressources)", name, dialect, found)
                worked = True
                break
            except (requests.RequestException, ValueError) as e:
                log.info("%s : API %s indisponible (%s)", name, dialect, str(e)[:120])
        if not worked:
            log.warning("%s : aucune API reconnue — inventaire manuel requis (voir docs/DATA_CATALOG.md).", name)
    # dédoublonnage par URL
    seen, uniq = set(), []
    for r in rows:
        if r["url"] and r["url"] not in seen:
            seen.add(r["url"])
            uniq.append(r)
    return uniq


def write_inventory(rows: list[dict]) -> None:
    if not rows:
        return
    stamp = utcnow().strftime("%Y%m%dT%H%M%SZ")
    path = OUT / f"inventaire_open_data_{stamp}.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    log.info("Inventaire : %d ressources -> %s", len(rows), path)


def download(rows: list[dict], max_mb: int) -> None:
    manifest = []
    for r in rows:
        if r["format"] not in WANTED_FORMATS or not r["url"]:
            continue
        fname = re.sub(r"[^A-Za-z0-9._-]+", "_", r["url"].split("/")[-1])[:120] or "resource"
        dest = OUT / f"{r['portal']}_{fname}"
        try:
            with requests.get(r["url"], headers={"User-Agent": USER_AGENT}, stream=True, timeout=120) as resp:
                resp.raise_for_status()
                size = 0
                with dest.open("wb") as f:
                    for chunk in resp.iter_content(1 << 20):
                        size += len(chunk)
                        if size > max_mb * (1 << 20):
                            raise ValueError(f"> {max_mb} Mo")
                        f.write(chunk)
            manifest.append({**r, "file": dest.name, "bytes": size, "sha256": sha256_file(dest),
                             "downloaded_at": utcnow().isoformat()})
        except (requests.RequestException, ValueError) as e:
            log.warning("Échec %s : %s", r["url"], e)
            dest.unlink(missing_ok=True)
    (OUT / "manifest_downloads.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("%d fichiers téléchargés (manifeste : manifest_downloads.json)", len(manifest))


def download_boundaries() -> None:
    for lvl in ("ADM1", "ADM2", "ADM3"):
        url = GEOBOUNDARIES.format(lvl=lvl)
        dest = GEO / f"geoBoundaries-CIV-{lvl}_simplified.geojson"
        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=180)
            r.raise_for_status()
            if r.content[:20].startswith(b"version https://git-lfs"):
                raise ValueError("pointeur Git LFS reçu au lieu du fichier")
            dest.write_bytes(r.content)
            log.info("geoBoundaries %s : %s (%d Ko)", lvl, dest.name, len(r.content) // 1024)
        except (requests.RequestException, ValueError) as e:
            log.warning("geoBoundaries %s indisponible : %s", lvl, e)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inventory", action="store_true")
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--download-boundaries", action="store_true")
    ap.add_argument("--max-mb", type=int, default=50)
    a = ap.parse_args()
    if a.download_boundaries:
        download_boundaries()
    if a.inventory or a.download:
        rows = inventory({"data.gouv.ci": "https://data.gouv.ci", "HDX": "https://data.humdata.org"})
        write_inventory(rows)
        if a.download:
            download(rows, a.max_mb)
    if not (a.inventory or a.download or a.download_boundaries):
        ap.print_help()


if __name__ == "__main__":
    main()
