"""Orchestrateur du pipeline Membre 1.

    python src/run_pipeline.py                         # ANStat + chargement (aucun accès à OSM)
    python src/run_pipeline.py --with-osm              # + extraction OSM des communes pilotes
    python src/run_pipeline.py --with-osm --with-boundaries --with-synthetic
Chaque étape est indépendante ; une étape réseau en échec n'empêche pas le chargement des autres sources
(la famille manquante est alors signalée dans le rapport qualité).
"""
import argparse
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent


def step(name, *args) -> bool:
    print(f"\n=== {name}")
    return subprocess.run([sys.executable, str(SRC / args[0]), *args[1:]]).returncode == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--with-osm", action="store_true")
    ap.add_argument("--with-boundaries", action="store_true")
    ap.add_argument("--with-inventory", action="store_true", help="inventaire data.gouv.ci / HDX")
    ap.add_argument("--with-synthetic", action="store_true")
    ap.add_argument("--offline", action="store_true", help="ANStat : utiliser l'extrait versionné")
    a = ap.parse_args()
    ok = step("1. ANStat / RGPH 2021", "extract_anstat.py", *(["--offline"] if a.offline else []))
    if not ok:
        sys.exit("Extraction ANStat en échec : arrêt.")
    if a.with_boundaries:
        step("2a. Limites géographiques (geoBoundaries)", "harvest_open_portals.py", "--download-boundaries")
    if a.with_inventory:
        step("2b. Inventaire portails ouverts", "harvest_open_portals.py", "--inventory")
    if a.with_osm:
        step("3. OpenStreetMap (communes pilotes)", "extract_osm.py")
    if a.with_synthetic:
        step("4. Mobilité synthétique (FICTIF)", "generate_synthetic_mobility.py", "--days", "28")
    if not step("5. Transformation, qualité, chargement PostgreSQL/PostGIS", "load_all.py"):
        sys.exit(1)


if __name__ == "__main__":
    main()
