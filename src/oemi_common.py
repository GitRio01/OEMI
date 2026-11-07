"""Utilitaires partagés du pipeline OEMI (Membre 1)."""
from __future__ import annotations

import hashlib
import logging
import os
from urllib.parse import quote_plus
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
REJ = ROOT / "data" / "rejected"
REF = ROOT / "data" / "reference"
for _p in (RAW, PROC, REJ, REF):
    _p.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT / ".env")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("oemi")

USER_AGENT = os.getenv("HTTP_USER_AGENT", "OEMI-student-prototype/2.0 (contact: a-renseigner)")


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def db_engine(database: bool = True):
    """Connexion PostgreSQL via psycopg 3. `database=False` cible la base admin postgres."""
    user = os.getenv("DB_USER", "postgres")
    pw = quote_plus(os.getenv("DB_PASSWORD", ""))
    host = os.getenv("DB_HOST", "127.0.0.1")
    port = os.getenv("DB_PORT", "5432")
    name = os.getenv("DB_NAME", "oemi") if database else os.getenv("DB_ADMIN_DB", "postgres")
    return create_engine(
        f"postgresql+psycopg://{user}:{pw}@{host}:{port}/{name}",
        pool_pre_ping=True,
    )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_name(s: str) -> str:
    """Nom normalisé pour rapprochement : sans accents, majuscules, sans ponctuation."""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", " ", s).strip().upper()
    return s


def slug(s: str) -> str:
    return norm_name(s).replace(" ", "-")


def pilot_communes() -> set[str]:
    raw = os.getenv("PILOT_COMMUNES", "Cocody,Marcory,Plateau")
    return {norm_name(x) for x in raw.split(",") if x.strip()}


def upsert_source(conn, code, name, producer, stype, terms, url="", version="v1",
                  level=None, period=None, sha=None, status="ACTIVE", notes=""):
    conn.execute(
        text(
            """INSERT INTO source_catalog(source_code,source_name,producer,source_type,license_or_terms,
                 source_url,collected_at,dataset_version,geographic_level,reference_period,file_sha256,
                 access_status,notes)
               VALUES(:c,:n,:p,:t,:l,:u,:ts,:v,:lv,:rp,:sha,:st,:no)
               ON CONFLICT (source_code) DO UPDATE SET
                 source_name=EXCLUDED.source_name, producer=EXCLUDED.producer,
                 license_or_terms=EXCLUDED.license_or_terms, source_url=EXCLUDED.source_url,
                 collected_at=EXCLUDED.collected_at, dataset_version=EXCLUDED.dataset_version,
                 geographic_level=EXCLUDED.geographic_level, reference_period=EXCLUDED.reference_period,
                 file_sha256=EXCLUDED.file_sha256, access_status=EXCLUDED.access_status, notes=EXCLUDED.notes"""
        ),
        dict(c=code, n=name, p=producer, t=stype, l=terms, u=url, ts=utcnow(), v=version,
             lv=level, rp=period, sha=sha, st=status, no=notes),
    )
    return conn.execute(text("SELECT source_id FROM source_catalog WHERE source_code=:c"), {"c": code}).scalar_one()


# Catégorisation OSM utile au cas d'usage « implantation d'un supermarché » (CDC §2.3, §9.3)
FOOD_SHOPS = {"supermarket", "convenience", "mall", "department_store", "general", "greengrocer", "wholesale"}
MAIN_ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary"}


def osm_category(tags: dict) -> str:
    amenity, shop, highway = tags.get("amenity"), tags.get("shop"), tags.get("highway")
    if amenity == "marketplace":
        return "marche"
    if shop in FOOD_SHOPS:
        return "commerce_alimentaire"
    if amenity == "pharmacy" or shop == "chemist":
        return "pharmacie"
    if amenity in {"bank", "atm"}:
        return "banque"
    if amenity in {"hospital", "clinic", "doctors"}:
        return "sante"
    if amenity in {"school", "university", "college", "kindergarten"}:
        return "education"
    if amenity in {"bus_station", "taxi", "ferry_terminal"} or tags.get("public_transport") or highway == "bus_stop":
        return "transport"
    if highway in MAIN_ROADS:
        return "voirie_principale"
    if highway:
        return "voirie_autre"
    if shop:
        return "commerce_autre"
    if amenity:
        return "service_autre"
    return "autre"
