"""Orchestrateur des sources complémentaires : collecte (réseau) puis chargement + contrôles.

    python src/run_extra.py                 # collecte WorldPop + Overture + GTFS puis chargement
    python src/run_extra.py --skip-collect  # chargement seul (fichiers déjà déposés à la main)
Prérequis : python src/run_pipeline.py --offline (zones et population RGPH) ; idéalement aussi --with-osm.
"""
import argparse
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent


def run(script, *args) -> bool:
    return subprocess.run([sys.executable, str(SRC / script), *args]).returncode == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skip-collect", action="store_true")
    ap.add_argument("--scope", choices=["pilot", "district"], default="pilot")
    ap.add_argument("--wp-year", default="2021")
    a = ap.parse_args()
    if not a.skip_collect:
        print("=== 1. Collecte (un échec réseau n'est pas bloquant)")
        run("collect_extra.py", "all", "--scope", a.scope, "--wp-year", a.wp_year)
    print("\n=== 2. Chargement PostGIS + contrôles")
    if not run("load_extra.py"):
        sys.exit(1)


if __name__ == "__main__":
    main()
