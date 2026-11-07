"""Collecte des sources COMPLÉMENTAIRES (hors annexe B) : WorldPop, Overture Maps, GTFS Abidjan.

    python src/collect_extra.py all                 # les trois
    python src/collect_extra.py worldpop --wp-year 2021
    python src/collect_extra.py overture --scope pilot      # communes pilotes (défaut) ou --scope district
    python src/collect_extra.py gtfs [--gtfs-url https://...zip]

Principes : le brut va dans data/raw/<source>/ avec un fichier .meta.json (URL, date, sha256) ; rien n'est
écrasé sans --force ; un échec réseau n'est JAMAIS fatal (la procédure manuelle est affichée).

⚠ Les URL de téléchargement WorldPop / GTFS ci-dessous sont des MOTIFS CONNUS, non garantis : les sites
réorganisent régulièrement leurs dossiers. Si aucune ne répond, le script indique où télécharger à la main
et où déposer le fichier ; le chargeur (load_extra.py) fonctionne dans les deux cas.
"""
from __future__ import annotations

import argparse
import glob
import json
from pathlib import Path

import requests

from oemi_common import RAW, USER_AGENT, log, sha256_file, utcnow

DISTRICT_BBOX = (-4.50, 5.15, -3.70, 5.60)  # approximatif (lon_min, lat_min, lon_max, lat_max) : district d'Abidjan
WP_DIR, OV_DIR, GTFS_DIR = RAW / "worldpop", RAW / "overture", RAW / "gtfs"
for _d in (WP_DIR, OV_DIR, GTFS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

WP_HUB = "https://hub.worldpop.org/geodata/listing?id=100"  # « Constrained individual countries 2015-2030 (100m) »
GTFS_HUB = "https://hub.tumidata.org/dataset/gtfs"


def wp_candidates(year: int) -> list[str]:
    """Motif réel observé sur data.worldpop.org (R2024B) : dossier ISO3 en MAJUSCULES, fichier en minuscules, « CN » = constrained."""
    base = "https://data.worldpop.org/GIS/Population/Global_2015_2030"
    return [
        f"{base}/R2024B/{year}/CIV/v1/100m/constrained/civ_pop_{year}_CN_100m_R2024B_v1.tif",
        f"{base}/R2025A/{year}/CIV/v1/100m/constrained/civ_pop_{year}_CN_100m_R2025A_v1.tif",
    ]


GTFS_CANDIDATES = [
    "https://gitlab.com/digitaltransport/data/africa/abidjan/raw/master/Donn%C3%A9es/abidjan.zip",
    "https://git.digitaltransport4africa.org/data/africa/abidjan/raw/master/Donn%C3%A9es/abidjan.zip",
]


def is_tiff(p: Path) -> bool:
    return p.read_bytes()[:4] in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")


def is_zip(p: Path) -> bool:
    return p.read_bytes()[:4] == b"PK\x03\x04"


def fetch(url: str, dest: Path, validator) -> bool:
    """Télécharge url -> dest ; refuse une page HTML d'erreur déguisée. Retourne True si fichier valide."""
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        with requests.get(url, headers={"User-Agent": USER_AGENT}, stream=True, timeout=180) as r:
            if r.status_code != 200:
                log.info("  %s -> HTTP %s", url, r.status_code)
                return False
            with tmp.open("wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        if not validator(tmp):
            log.info("  %s -> contenu inattendu (pas le bon format)", url)
            tmp.unlink(missing_ok=True)
            return False
        tmp.replace(dest)
        meta = {"url": url, "retrieved_at": utcnow().isoformat(), "sha256": sha256_file(dest), "bytes": dest.stat().st_size}
        dest.with_suffix(dest.suffix + ".meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return True
    except requests.RequestException as e:
        log.info("  %s -> %s", url, str(e)[:120])
        tmp.unlink(missing_ok=True)
        return False


def pilot_bbox() -> tuple[float, float, float, float]:
    """Union des boîtes englobantes Nominatim des communes OSM déjà extraites (+ marge) ; repli : district entier."""
    boxes = []
    for f in glob.glob(str(RAW / "osm" / "osm_CI-ABJ-*.json")):
        try:
            s, n, w, e = map(float, json.loads(Path(f).read_text(encoding="utf-8"))["nominatim"]["boundingbox"])
            boxes.append((w, s, e, n))
        except (KeyError, ValueError, TypeError):
            continue
    if not boxes:
        log.warning("Aucune commune OSM extraite : boîte du district entier utilisée (volumes plus importants).")
        return DISTRICT_BBOX
    m = 0.01
    return (min(b[0] for b in boxes) - m, min(b[1] for b in boxes) - m, max(b[2] for b in boxes) + m, max(b[3] for b in boxes) + m)


# ---------------------------------------------------------------- WorldPop
def collect_worldpop(year: int, force: bool) -> None:
    dest = WP_DIR / f"civ_pop_{year}_CON_100m.tif"
    if dest.exists() and not force:
        log.info("WorldPop : %s déjà présent (utiliser --force pour retélécharger).", dest.name)
        return
    log.info("WorldPop %s : tentative de téléchargement (motifs d'URL connus)…", year)
    for url in wp_candidates(year):
        if fetch(url, dest, is_tiff):
            log.info("WorldPop : OK -> %s", dest)
            return
    log.warning("WorldPop : téléchargement automatique impossible. PROCÉDURE MANUELLE :\n"
                "  1. Ouvrir %s\n  2. Choisir « Côte d'Ivoire » (CIV), année %s, version R2024B (ou la plus récente), format GeoTIFF\n"
                "  3. Enregistrer le fichier .tif dans %s (le nom importe peu ; l'année est lue dans le nom si présente)\n"
                "  4. Relancer : python src/load_extra.py", WP_HUB, year, WP_DIR)


# ---------------------------------------------------------------- Overture Maps
def plain_geometry(table):
    """Convertit une colonne géométrie « geoarrow » en WKB binaire simple (stockable en Parquet standard)."""
    import pyarrow as pa
    idx = table.schema.get_field_index("geometry")
    col = table.column(idx)
    if isinstance(col.type, pa.ExtensionType):
        col = pa.chunked_array([c.storage for c in col.chunks], type=col.type.storage_type)
    return table.set_column(idx, "geometry", col.cast(pa.binary()))


def collect_overture(scope: str, force: bool) -> None:
    try:
        import overturemaps
        import pyarrow.parquet as pq
    except ImportError:
        log.warning("Paquets manquants : pip install overturemaps pyarrow")
        return
    bbox = pilot_bbox() if scope == "pilot" else DISTRICT_BBOX
    try:
        from overturemaps import core
        release = core.get_latest_release()
    except Exception:  # noqa: BLE001
        release = "inconnue"
    log.info("Overture Maps (release %s) — boîte %s", release, bbox)
    for otype, label in (("place", "places"), ("building", "buildings")):
        dest = OV_DIR / f"overture_{label}_{scope}.parquet"
        if dest.exists() and not force:
            log.info("  %s déjà présent (--force pour refaire).", dest.name)
            continue
        try:
            reader = overturemaps.record_batch_reader(otype, bbox)
            if reader is None:
                log.warning("  %s : aucune donnée renvoyée.", otype)
                continue
            table = plain_geometry(reader.read_all())
            pq.write_table(table, dest)
            dest.with_suffix(".meta.json").write_text(json.dumps(
                {"overture_type": otype, "release": release, "bbox": bbox, "rows": table.num_rows,
                 "retrieved_at": utcnow().isoformat(), "sha256": sha256_file(dest)}, indent=2), encoding="utf-8")
            log.info("  %s : %d lignes -> %s", otype, table.num_rows, dest.name)
        except Exception as e:  # noqa: BLE001  (réseau S3, schéma, etc.)
            log.warning("  %s : échec (%s). Réessayer plus tard ; voir docs/SOURCES_COMPLEMENTAIRES.md.", otype, str(e)[:200])


# ---------------------------------------------------------------- GTFS
def collect_gtfs(url: str | None, force: bool) -> None:
    dest = GTFS_DIR / "gtfs_abidjan.zip"
    if dest.exists() and not force:
        log.info("GTFS : %s déjà présent.", dest.name)
        return
    for u in ([url] if url else GTFS_CANDIDATES):
        if fetch(u, dest, is_zip):
            log.info("GTFS : OK -> %s", dest)
            return
    log.warning("GTFS : téléchargement automatique impossible. PROCÉDURE MANUELLE :\n"
                "  1. Ouvrir %s (jeu « GTFS: Abidjan ») puis suivre le lien « Source » (dépôt GitLab Digital Transport for Africa)\n"
                "  2. Télécharger l'archive .zip du flux GTFS le plus récent (dossier Abidjan_2023 si présent)\n"
                "  3. La déposer dans %s (n'importe quel nom .zip)\n"
                "  ⚠ Licence indiquée : Creative Commons NON COMMERCIALE — incompatible avec une commercialisation B2B.", GTFS_HUB, GTFS_DIR)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="+", choices=["all", "worldpop", "overture", "gtfs"])
    ap.add_argument("--wp-year", type=int, default=2021, help="année WorldPop (défaut 2021 = année du RGPH)")
    ap.add_argument("--scope", choices=["pilot", "district"], default="pilot")
    ap.add_argument("--gtfs-url")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    what = {"worldpop", "overture", "gtfs"} if "all" in a.what else set(a.what)
    if "worldpop" in what:
        collect_worldpop(a.wp_year, a.force)
    if "overture" in what:
        collect_overture(a.scope, a.force)
    if "gtfs" in what:
        collect_gtfs(a.gtfs_url, a.force)


if __name__ == "__main__":
    main()
