"""Filtre l'inventaire des portails ouverts (HDX contient des milliers de ressources mondiales).

Garde les ressources pertinentes pour OEMI (Côte d'Ivoire / Abidjan + thèmes utiles + formats exploitables),
leur attribue un score de pertinence et écrit data/raw/open_portals/inventaire_filtre.csv (à ouvrir dans Excel).
Usage : python src/filter_inventory.py [--min-score 3]
"""
import argparse
import re

import pandas as pd

from oemi_common import RAW, log

PLACE = r"c[oô]te d.?ivoire|ivory coast|\bciv\b|abidjan"
THEMES = {  # thème -> (expression, points)
    "limites administratives": (r"administrative|boundar|limites|admin ?[0-4]", 3),
    "abidjan / villes": (r"abidjan|ville|city|urban|settlement", 3),
    "population / démographie": (r"population|demograph|census|recensement|rgph|worldpop|ménages|households", 3),
    "commerces / marchés": (r"market|march[ée]|commerce|retail|shop|supermarch", 3),
    "équipements / POI": (r"facilit|poi|points? of interest|equipement|équipement|health|sant[ée]|school|[ée]cole", 2),
    "transport / routes": (r"road|route|transport|gtfs|transit|bus|network", 2),
    "bâtiments / urbain": (r"building|b[âa]timent|urban|settlement|landcover|land use", 1),
}
FORMATS = {"csv", "geojson", "json", "xlsx", "xls", "zip", "shp", "kml", "gpkg", "gml", "xml", "ods", "tab", "tsv", "pdf","html","shp.zip","web app"}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--min-score", type=int, default=3)
    a = ap.parse_args()
    files = sorted((RAW / "open_portals").glob("inventaire_open_data_*.csv"))
    if not files:
        raise SystemExit("Aucun inventaire : lancer d'abord harvest_open_portals.py --inventory")
    df = pd.read_csv(files[-1], encoding="utf-8-sig").fillna("")
    text = (df.title.astype(str) + " " + df.url.astype(str) + " " + df.dataset_page.astype(str)).str.lower()
    df["lieu_ok"] = text.str.contains(PLACE, regex=True)
    df["score"] = df.lieu_ok.astype(int) * 4
    df["themes"] = ""
    for name, (rx, pts) in THEMES.items():
        hit = text.str.contains(rx, regex=True)
        df.loc[hit, "score"] += pts
        df.loc[hit, "themes"] += name + "; "
    keep = df[df.lieu_ok & df.format.isin(FORMATS) & (df.score >= a.min_score)].copy()
    keep = keep.sort_values("score", ascending=False).drop_duplicates("url")
    out = RAW / "open_portals" / "inventaire_filtre.csv"
    keep[["score", "themes", "title", "org", "license", "format", "url", "dataset_page", "modified"]].to_csv(
        out, index=False, encoding="utf-8-sig")
    log.info("%d ressources retenues sur %d (Côte d'Ivoire/Abidjan, formats exploitables) -> %s", len(keep), len(df), out)


if __name__ == "__main__":
    main()
