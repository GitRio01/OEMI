"""Extrait et charge sans remplacement les couches OSM pertinentes du district d'Abidjan."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
INPUT_ROOT = ROOT.parent
SOURCE_FILE = INPUT_ROOT / "ivory-coast-261103-free.gpkg" / "ivory-coast.gpkg"
REPORT_JSON = ROOT / "data" / "processed" / "geofabrik_merge_report.json"
REPORT_MD = ROOT / "data" / "processed" / "geofabrik_merge_report.md"
DDL = ROOT / "sql" / "07_osm_geofabrik_features.sql"
LAYERS = {
    "gis_osm_pois_free": ("node", 3),
    "gis_osm_transport_free": ("node", 1),
    "gis_osm_places_free": ("node", 4),
    "gis_osm_roads_free": ("way", 2),
}
SHOP_CLASSES = {
    "alcohol", "bakery", "beauty", "beverages", "bicycle", "books", "butcher",
    "car", "clothes", "computer", "convenience", "department_store", "doityourself",
    "electronics", "florist", "furniture", "garden_centre", "general", "greengrocer",
    "hairdresser", "hardware", "hifi", "jewelry", "kiosk", "mall", "mobile_phone",
    "motorcycle", "newsagent", "optician", "outdoor", "shoes", "sports", "stationery",
    "supermarket", "toys", "travel_agency", "wholesale", "chemist",
}
AMENITY_CLASSES = {
    "atm", "bank", "bar", "bus_station", "cafe", "clinic", "college", "doctors",
    "fast_food", "ferry_terminal", "fuel", "hospital", "kindergarten", "marketplace",
    "pharmacy", "pub", "restaurant", "school", "taxi", "university",
}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _ogr2ogr_path(requested: str | None) -> str:
    executable = requested or os.getenv("OGR2OGR") or shutil.which("ogr2ogr")
    if not executable or not Path(executable).is_file():
        raise FileNotFoundError("ogr2ogr introuvable; préciser --ogr2ogr ou définir OGR2OGR.")
    return executable


def _run_ogr(ogr2ogr: str, *args: str) -> None:
    result = subprocess.run(
        [ogr2ogr, *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(f"ogr2ogr a échoué ({result.returncode}): {result.stderr.strip()}")


def _wkt_bounds(wkt: str) -> tuple[float, float, float, float]:
    values = re.findall(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?", wkt)
    if not values or len(values) % 2:
        raise ValueError("Géométrie WKT de limite vide ou invalide.")
    coordinates = [float(value) for value in values]
    xs, ys = coordinates[::2], coordinates[1::2]
    return min(xs), min(ys), max(xs), max(ys)


def _category(layer: str, fclass: str) -> str | None:
    from oemi_common import osm_category

    if layer == "gis_osm_transport_free":
        return "transport"
    if layer == "gis_osm_roads_free":
        return osm_category({"highway": fclass})
    if layer != "gis_osm_pois_free":
        return None
    if fclass in SHOP_CLASSES:
        return osm_category({"shop": fclass})
    if fclass in AMENITY_CLASSES:
        return osm_category({"amenity": fclass})
    return None


def _export_candidates(ogr2ogr: str, work_dir: Path) -> tuple[str, dict[str, list[dict[str, str]]]]:
    boundary_csv = work_dir / "abidjan_boundary.csv"
    _run_ogr(
        ogr2ogr, "-f", "CSV", str(boundary_csv), str(SOURCE_FILE), "gis_osm_adminareas_a_free",
        "-where", "name = 'Abidjan'", "-lco", "GEOMETRY=AS_WKT",
    )
    with boundary_csv.open("r", encoding="utf-8-sig", newline="") as stream:
        boundary_rows = list(csv.DictReader(stream))
    if len(boundary_rows) != 1 or not boundary_rows[0].get("geom"):
        raise ValueError("La limite administrative OSM « Abidjan » doit être présente une seule fois.")
    boundary_wkt = boundary_rows[0]["geom"]
    xmin, ymin, xmax, ymax = _wkt_bounds(boundary_wkt)

    layer_rows: dict[str, list[dict[str, str]]] = {}
    for layer in LAYERS:
        path = work_dir / f"{layer}.csv"
        _run_ogr(
            ogr2ogr, "-f", "CSV", str(path), str(SOURCE_FILE), layer,
            "-spat", str(xmin), str(ymin), str(xmax), str(ymax),
            "-lco", "GEOMETRY=AS_WKT",
        )
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        for row in rows:
            if not row.get("geom") or not row.get("osm_id") or not row.get("fclass"):
                raise ValueError(f"Géométrie, osm_id ou fclass absent dans {layer}.")
        layer_rows[layer] = rows
    return boundary_wkt, layer_rows


def _source_record(checksum: str) -> dict[str, Any]:
    return {
        "source_code": f"OSM_GEOFABRIK_{checksum[:10]}".upper(),
        "source_name": "Geofabrik — OpenStreetMap Côte d'Ivoire (GeoPackage)",
        "producer": "Geofabrik GmbH; données © contributeurs OpenStreetMap",
        "source_type": "OSM_GPKG",
        "license_or_terms": "Open Database License (ODbL) 1.0; attribution © contributeurs OpenStreetMap.",
        "source_url": None,
        "collected_at": datetime(2026, 11, 3),
        "dataset_version": "Geofabrik export 2026-11-03",
        "geographic_level": "Objets intersectant le district autonome d'Abidjan",
        "reference_period": "2026-11-03",
        "file_sha256": checksum,
        "access_status": "ACTIVE",
        "notes": "Couches ponctuelles et routières filtrées avec la limite admin_level4 Abidjan; géométries conservées dans une table dédiée.",
    }


def _stage_rows(layer_rows: dict[str, list[dict[str, str]]], checksum: str) -> tuple[list[dict[str, Any]], Counter[str]]:
    rows: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for layer, features in layer_rows.items():
        osm_type, priority = LAYERS[layer]
        for feature in features:
            counts[layer] += 1
            osm_id = feature["osm_id"].strip()
            fclass = feature["fclass"].strip()
            raw_attributes = {key: value for key, value in feature.items() if key != "geom"}
            category = _category(layer, fclass)
            feature_key = hashlib.sha256(
                f"{checksum}:{osm_type}:{osm_id}".encode("utf-8")
            ).hexdigest()
            rows.append({
                "feature_key": feature_key,
                "layer_name": layer,
                "priority": priority,
                "osm_id": osm_id,
                "osm_type": osm_type,
                "fclass": fclass,
                "category": category,
                "name": feature.get("name") or None,
                "attributes_json": json.dumps(raw_attributes, ensure_ascii=False, sort_keys=True),
                "geom_wkt": feature["geom"],
            })
    return rows, counts


def _source_id(conn, source: dict[str, Any]) -> int:
    from sqlalchemy import text

    source_id = conn.execute(text("""
        INSERT INTO source_catalog
          (source_code,source_name,producer,source_type,license_or_terms,source_url,collected_at,
           dataset_version,geographic_level,reference_period,file_sha256,access_status,notes)
        VALUES
          (:source_code,:source_name,:producer,:source_type,:license_or_terms,:source_url,:collected_at,
           :dataset_version,:geographic_level,:reference_period,:file_sha256,:access_status,:notes)
        ON CONFLICT (source_code) DO NOTHING
        RETURNING source_id
    """), source).scalar_one_or_none()
    if source_id is not None:
        return int(source_id)
    return int(conn.execute(
        text("SELECT source_id FROM source_catalog WHERE source_code=:code"),
        {"code": source["source_code"]},
    ).scalar_one())


def _prepare_stage(conn, boundary_wkt: str, rows: list[dict[str, Any]]) -> None:
    from sqlalchemy import text

    conn.execute(text("CREATE TEMP TABLE gpkg_abidjan_boundary (geom geometry(Geometry,4326) NOT NULL)"))
    conn.execute(text("""
        INSERT INTO gpkg_abidjan_boundary(geom)
        VALUES (ST_MakeValid(ST_GeomFromText(:wkt,4326)))
    """), {"wkt": boundary_wkt})
    conn.execute(text("""
        CREATE TEMP TABLE gpkg_abidjan_stage (
          feature_key CHAR(64) NOT NULL,
          layer_name VARCHAR(80) NOT NULL,
          priority SMALLINT NOT NULL,
          osm_id VARCHAR(24) NOT NULL,
          osm_type VARCHAR(20) NOT NULL,
          fclass VARCHAR(100),
          category VARCHAR(60),
          name TEXT,
          attributes_json JSONB NOT NULL,
          geom geometry(Geometry,4326) NOT NULL
        )
    """))
    insert_stage = text("""
        INSERT INTO gpkg_abidjan_stage
          (feature_key,layer_name,priority,osm_id,osm_type,fclass,category,name,attributes_json,geom)
        VALUES
          (:feature_key,:layer_name,:priority,:osm_id,:osm_type,:fclass,:category,:name,
           CAST(:attributes_json AS jsonb),ST_GeomFromText(:geom_wkt,4326))
    """)
    for start in range(0, len(rows), 1000):
        conn.execute(insert_stage, rows[start:start + 1000])
    conn.execute(text("CREATE INDEX ON gpkg_abidjan_stage USING GIST(geom)"))
    conn.execute(text("ANALYZE gpkg_abidjan_stage"))


FEATURES_CTE = """
WITH clipped AS (
  SELECT s.*,
         CASE WHEN ST_Covers(b.geom,s.geom) THEN s.geom
              ELSE ST_Intersection(ST_MakeValid(s.geom),b.geom) END AS clipped_geom
  FROM gpkg_abidjan_stage s
  CROSS JOIN gpkg_abidjan_boundary b
  WHERE ST_Intersects(b.geom,s.geom)
),
deduplicated AS (
  SELECT
    (array_agg(feature_key ORDER BY priority,layer_name))[1] AS feature_key,
    (array_agg(layer_name ORDER BY priority,layer_name))[1] AS layer_name,
    array_agg(DISTINCT layer_name ORDER BY layer_name) AS source_layers,
    osm_id,osm_type,
    (array_agg(fclass ORDER BY priority,layer_name))[1] AS fclass,
    (array_agg(category ORDER BY priority,layer_name)
      FILTER (WHERE category IS NOT NULL))[1] AS category,
    (array_agg(name ORDER BY priority,layer_name)
      FILTER (WHERE name IS NOT NULL AND name <> ''))[1] AS name,
    jsonb_agg(jsonb_build_object('layer',layer_name,'attributes',attributes_json)
      ORDER BY priority,layer_name) AS attributes_json,
    (array_agg(clipped_geom ORDER BY priority,layer_name))[1] AS geom
  FROM clipped
  WHERE NOT ST_IsEmpty(clipped_geom)
    AND ST_Dimension(clipped_geom)=ST_Dimension(geom)
  GROUP BY osm_id,osm_type
)
"""


def _measure(conn) -> dict[str, Any]:
    from sqlalchemy import text

    table_exists = conn.execute(
        text("SELECT to_regclass('public.osm_geofabrik_features') IS NOT NULL")
    ).scalar_one()
    raw_in_area = int(conn.execute(text(FEATURES_CTE + """
        SELECT COUNT(*) FROM clipped
    """)).scalar_one())
    previous_load_expression = """
          COUNT(*) FILTER (WHERE EXISTS (
            SELECT 1 FROM osm_geofabrik_features e WHERE e.feature_key=d.feature_key
          )) AS duplicate_previous_load
    """ if table_exists else "0 AS duplicate_previous_load"
    values = conn.execute(text(FEATURES_CTE + f"""
        SELECT
          d.layer_name,
          COUNT(*) AS distinct_in_area,
          COUNT(*) FILTER (WHERE EXISTS (
            SELECT 1 FROM lieux_osm o
            WHERE o.osm_id::text=d.osm_id AND o.osm_type=d.osm_type
          )) AS duplicate_core,
          {previous_load_expression}
        FROM deduplicated d
        GROUP BY d.layer_name
    """)).mappings().all()
    layers = {
        str(row["layer_name"]): {
            key: int(row[key]) for key in ("distinct_in_area", "duplicate_core", "duplicate_previous_load")
        }
        for row in values
    }
    return {
        "layers": layers,
        "raw_in_area": raw_in_area,
        "duplicate_source_features_in_area": raw_in_area - sum(
            item["distinct_in_area"] for item in layers.values()
        ),
    }


def _insert_features(conn, source_id: int) -> Counter[str]:
    from sqlalchemy import text

    result = conn.execute(text(FEATURES_CTE + """
        INSERT INTO osm_geofabrik_features
          (feature_key,source_id,layer_name,source_layers,osm_id,osm_type,fclass,category,name,
           attributes_json,geom,collected_at)
        SELECT d.feature_key,:source_id,d.layer_name,d.source_layers,d.osm_id,d.osm_type,d.fclass,
               d.category,d.name,d.attributes_json,d.geom,TIMESTAMP '2026-11-03 00:00:00'
        FROM deduplicated d
        WHERE NOT EXISTS (
          SELECT 1 FROM lieux_osm o
          WHERE o.osm_id::text=d.osm_id AND o.osm_type=d.osm_type
        )
        ON CONFLICT (feature_key) DO NOTHING
        RETURNING layer_name
    """), {"source_id": source_id})
    counts: Counter[str] = Counter()
    for row in result:
        counts[str(row[0])] += 1
    return counts


def _write_report(
    total_features: int,
    source_duplicates: int,
    bbox_counts: Counter[str],
    counts_by_layer: dict[str, dict[str, int]],
    raw_in_area: int,
    duplicate_source_features_in_area: int,
    inserted_by_layer: Counter[str],
    apply: bool,
) -> None:
    rows = []
    for layer in LAYERS:
        counts = counts_by_layer.get(layer, {})
        rows.append({
            "layer": layer,
            "bbox_candidates": bbox_counts[layer],
            "distinct_in_abidjan": counts.get("distinct_in_area", 0),
            "database_duplicates": counts.get("duplicate_core", 0) + counts.get("duplicate_previous_load", 0),
            "new_rows": inserted_by_layer[layer] if apply else max(
                0, counts.get("distinct_in_area", 0)
                - counts.get("duplicate_core", 0)
                - counts.get("duplicate_previous_load", 0)),
            "table": "osm_geofabrik_features",
        })
    totals = {
        key: sum(values.get(key, 0) for values in counts_by_layer.values())
        for key in ("distinct_in_area", "duplicate_core", "duplicate_previous_load")
    }
    report = {
        "generated_at": datetime.now().astimezone().isoformat(),
        "mode": "apply" if apply else "dry-run",
        "source_file": str(SOURCE_FILE.relative_to(INPUT_ROOT)),
        "total_source_features": total_features,
        "repeated_osm_ids_within_layers": source_duplicates,
        "bbox_candidates": dict(bbox_counts),
        "raw_features_intersecting_abidjan": raw_in_area,
        "duplicate_source_features_in_area": duplicate_source_features_in_area,
        "distinct_features_in_abidjan": totals["distinct_in_area"],
        "duplicates_in_core_or_previous_load": totals["duplicate_core"] + totals["duplicate_previous_load"],
        "inserted_features": sum(inserted_by_layer.values()),
        "files": rows,
        "excluded": {
            "buildings": "Non importés dans les tables Overture existantes : identifiant OSM et type d'objet ne sont pas directement comparables aux identifiants Overture; cible dédiée à définir si leur usage est confirmé.",
            "polygon_layers": "Non importés dans lieux_osm : le GeoPackage ne distingue pas de façon fiable way et relation pour les polygones.",
            "national_outside_district": "Exclus par l'intersection PostGIS avec la limite admin_level4 Abidjan du même GeoPackage.",
        },
        "safety": "Aucun UPDATE/DELETE; les objets identifiés dans lieux_osm sont exclus et les rechargements utilisent ON CONFLICT DO NOTHING.",
    }
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# Import GeoPackage OSM — district d'Abidjan",
        "",
        f"- Mode : **{report['mode']}**",
        f"- Fichier source : `{report['source_file']}`",
        f"- Entités dans tout le GeoPackage : {total_features:,}; répétitions d'`osm_id` au sein des couches : {source_duplicates:,}.",
        f"- Candidats spatialement filtrés (rectangle) : {sum(bbox_counts.values()):,}.",
        f"- Entités intersectant la limite avant dédoublonnage : {raw_in_area:,}; doublons/répétitions parmi les couches retenues : {duplicate_source_features_in_area:,}.",
        f"- Entités distinctes intersectant Abidjan après dédoublonnage : {report['distinct_features_in_abidjan']:,}.",
        f"- Doublons déjà en base / rechargements : {report['duplicates_in_core_or_previous_load']:,}.",
        f"- Entités réellement insérées : {report['inserted_features']:,}.",
        "- La table dédiée conserve les géométries PostGIS et classes brutes; `category` n'est renseignée que lorsque le rapprochement avec `osm_category()` est sûr.",
        "- Aucune géométrie des zones existantes n'est modifiée.",
        "",
        "| Couche | Candidats bbox | Entités distinctes district | Doublons base | Nouvelles lignes | Table cible |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        lines.append(
            f"| `{row['layer']}` | {row['bbox_candidates']:,} | {row['distinct_in_abidjan']:,} | "
            f"{row['database_duplicates']:,} | {row['new_rows']:,} | `{row['table']}` |"
        )
    lines.extend([
        "",
        "## Fichiers et géométries écartés",
        "",
        f"- Bâtiments : {report['excluded']['buildings']}",
        f"- Couches polygonales : {report['excluded']['polygon_layers']}",
        f"- Données nationales hors zone : {report['excluded']['national_outside_district']}",
        "",
        "## Rejouabilité et licence",
        "",
        f"- {report['safety']}",
        "- Attribution requise : © contributeurs OpenStreetMap; licence ODbL 1.0 (README fourni avec le GeoPackage).",
        "- Les routes sont découpées à la limite du district; les points sont conservés si couverts par celle-ci.",
    ])
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(apply: bool = False, ogr2ogr: str | None = None) -> dict[str, Any]:
    if not SOURCE_FILE.is_file():
        raise FileNotFoundError(f"GeoPackage source introuvable: {SOURCE_FILE}")
    checksum = _sha256_file(SOURCE_FILE)
    from merge_new_data import _gpkg_summary
    total_features, source_duplicates, _ = _gpkg_summary(SOURCE_FILE)
    ogr = _ogr2ogr_path(ogr2ogr)
    with tempfile.TemporaryDirectory(prefix="oemi-geofabrik-") as work:
        boundary_wkt, layer_rows = _export_candidates(ogr, Path(work))
        staged_rows, bbox_counts = _stage_rows(layer_rows, checksum)

        from oemi_common import db_engine
        from sql_utils import run_sql_file

        engine = db_engine()
        if apply:
            run_sql_file(engine, DDL)
        with engine.connect() as conn:
            transaction = conn.begin()
            try:
                _prepare_stage(conn, boundary_wkt, staged_rows)
                counts = _measure(conn)
                inserted_by_layer = Counter()
                if apply:
                    source_id = _source_id(conn, _source_record(checksum))
                    inserted_by_layer = _insert_features(conn, source_id)
                    transaction.commit()
                else:
                    transaction.rollback()
            except Exception:
                transaction.rollback()
                raise
        engine.dispose()
    _write_report(
        total_features,
        source_duplicates,
        bbox_counts,
        counts["layers"],
        counts["raw_in_area"],
        counts["duplicate_source_features_in_area"],
        inserted_by_layer,
        apply,
    )
    return {
        "mode": "apply" if apply else "dry-run",
        "total_source_features": total_features,
        "distinct_features_in_abidjan": sum(
            values["distinct_in_area"] for values in counts["layers"].values()
        ),
        "inserted_features": sum(inserted_by_layer.values()),
        "report": str(REPORT_MD.relative_to(ROOT)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Insérer les géométries absentes.")
    parser.add_argument("--ogr2ogr", help="Chemin de l'exécutable ogr2ogr si absent de PATH.")
    args = parser.parse_args()
    print(json.dumps(run(args.apply, args.ogr2ogr), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
