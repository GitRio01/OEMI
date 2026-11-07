"""Extraction OpenStreetMap par commune : commerces, services, équipements, transport, voirie principale.

Un fichier brut JSON par commune est écrit dans data/raw/osm/ (jamais écrasé : horodaté).
Licence ODbL — attribution « © contributeurs OpenStreetMap » obligatoire dans toute restitution.

Bonnes pratiques respectées : User-Agent identifiable, 1 requête/s vers Nominatim, reprises avec
attente progressive sur Overpass (429/504), serveurs miroirs. Les voies secondaires/pistes ne sont
pas extraites (volume inutile pour le MVP) : seules les voies principales et les arrêts le sont.

Usage :
    python src/extract_osm.py                      # communes de PILOT_COMMUNES (.env)
    python src/extract_osm.py --communes Cocody,Yopougon
    python src/extract_osm.py --all-district       # les 14 unités du district (long)
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import time

import requests

from oemi_common import RAW, REF, USER_AGENT, log, norm_name, sha256_file, utcnow

NOMINATIM = "https://nominatim.openstreetmap.org/search"
OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
HEADERS = {"User-Agent": USER_AGENT}
OUT = RAW / "osm"
OUT.mkdir(parents=True, exist_ok=True)

SHOPS = "supermarket|convenience|mall|department_store|general|greengrocer|wholesale|chemist|bakery|butcher"
AMENITIES = ("marketplace|bank|atm|pharmacy|hospital|clinic|doctors|school|university|college|"
             "kindergarten|bus_station|taxi|ferry_terminal|restaurant|fast_food|fuel")
ROADS = "motorway|trunk|primary|secondary|tertiary"


def build_query(area_id: int | None = None, bbox: tuple | None = None) -> str:
    """Requête Overpass QL : par 'area' exacte (relation admin.) ou, à défaut, par boîte englobante."""
    if area_id is not None:
        head, flt = f"area({area_id})->.a;", "(area.a)"
    else:
        s, w, n, e = bbox
        head, flt = "", f"({s},{w},{n},{e})"
    return (
        "[out:json][timeout:180];\n" + head + "\n(\n"
        f'  nwr["shop"~"^({SHOPS})$"]{flt};\n'
        f'  nwr["amenity"~"^({AMENITIES})$"]{flt};\n'
        f'  nwr["public_transport"]{flt};\n'
        f'  node["highway"="bus_stop"]{flt};\n'
        f'  way["highway"~"^({ROADS})$"]{flt};\n'
        ");\nout center tags;"
    )


def geocode(place: str) -> dict:
    time.sleep(1.1)  # politique d'usage Nominatim : max 1 requête/seconde
    r = requests.get(NOMINATIM, params={"q": place, "format": "jsonv2", "limit": 5, "polygon_geojson": 1},
                     headers=HEADERS, timeout=60)
    r.raise_for_status()
    hits = r.json()
    if not hits:
        raise SystemExit(f"Zone introuvable dans Nominatim : {place}")
    # Préférer une relation administrative (permet une requête par 'area' exacte)
    for h in hits:
        if h.get("osm_type") == "relation" and h.get("category") == "boundary":
            return h
    return hits[0]


def overpass(query: str, retries: int = 4) -> dict:
    last = None
    for attempt in range(retries):
        for url in OVERPASS_ENDPOINTS:
            try:
                r = requests.post(url, data={"data": query}, headers=HEADERS, timeout=300)
                if r.status_code in (429, 502, 503, 504):
                    last = f"{url} -> HTTP {r.status_code}"
                    continue
                r.raise_for_status()
                return r.json()
            except requests.RequestException as e:
                last = f"{url} -> {e}"
        wait = 15 * (attempt + 1)
        log.warning("Overpass indisponible (%s). Nouvelle tentative dans %ss.", last, wait)
        time.sleep(wait)
    raise SystemExit(f"Overpass : échec après {retries} tentatives ({last})")


def zones_from_reference() -> list[dict]:
    path = REF / "zones_abidjan.csv"
    if not path.exists():
        raise SystemExit("data/reference/zones_abidjan.csv absent : lancer d'abord src/extract_anstat.py")
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def extract_zone(zone: dict) -> str:
    place = f"{zone['commune']}, Abidjan, Côte d'Ivoire"
    hit = geocode(place)
    if hit.get("osm_type") == "relation":
        area_id = 3600000000 + int(hit["osm_id"])
        query = build_query(area_id=area_id)
        scope = f"area relation {hit['osm_id']}"
    else:
        s, n, w, e = map(float, hit["boundingbox"])
        query = build_query(bbox=(s, w, n, e))
        scope = "bbox (repli : pas de relation administrative)"
    log.info("OSM %s : %s", zone["zone_code"], scope)
    data = overpass(query)
    stamp = utcnow().strftime("%Y%m%dT%H%M%SZ")
    out = OUT / f"osm_{zone['zone_code']}_{stamp}.json"
    payload = {
        "zone_code": zone["zone_code"], "query_place": place, "scope": scope,
        "nominatim": {k: hit.get(k) for k in ("osm_type", "osm_id", "display_name", "boundingbox")},
        "boundary_geojson": hit.get("geojson") if (hit.get("geojson") or {}).get("type") in ("Polygon", "MultiPolygon") else None,
        "source": "OpenStreetMap", "license": "ODbL — © contributeurs OpenStreetMap",
        "retrieved_at": stamp, "overpass_osm3s": data.get("osm3s", {}), "query": query,
        "elements": data.get("elements", []),
    }
    out.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    log.info("  %d objets -> %s (sha256 %s…)", len(payload["elements"]), out.name, sha256_file(out)[:12])
    return str(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--communes", help="Liste séparée par des virgules (défaut : PILOT_COMMUNES)")
    ap.add_argument("--all-district", action="store_true")
    args = ap.parse_args()
    zones = zones_from_reference()
    if not args.all_district:
        wanted = args.communes or os.getenv("PILOT_COMMUNES", "Cocody,Marcory,Plateau")
        names = {norm_name(x) for x in wanted.split(",") if x.strip()}
        zones = [z for z in zones if norm_name(z["commune"]) in names]
        if not zones:
            raise SystemExit(f"Aucune commune reconnue dans : {wanted}")
    for z in zones:
        extract_zone(z)


if __name__ == "__main__":
    main()
