"""Charge des indicateurs PDF vérifiés dans le canal complémentaire, sans remplacement."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
INPUT_ROOT = ROOT.parent
PROCESSED = ROOT / "data" / "processed"
INPUT_CSV = PROCESSED / "pdf_selected_indicators.csv"
REPORT_JSON = PROCESSED / "pdf_merge_report.json"
REPORT_MD = PROCESSED / "pdf_merge_report.md"
DDL = ROOT / "sql" / "06_merge_new_data.sql"
INSERT_SQL = ROOT / "sql" / "08_insert_verified_pdf_observations.sql"

SOURCE_METADATA = {
    "les_transports_en_chiffres_2023_1.pdf": {
        "name": "Les transports en chiffres 2023",
        "producer": "Ministère des Transports de Côte d'Ivoire — DPSPP",
        "period": "2021-2023",
        "notes": "Statistiques annuelles; accidents corporels uniquement; transport lagunaire et SOTRA à l'échelle d'Abidjan.",
    },
    "les_transports_en_chiffres_1er_semestre_2024_version_finale.pdf": {
        "name": "Les transports en chiffres — 1er semestre 2024",
        "producer": "Ministère des Transports de Côte d'Ivoire — DPSPP",
        "period": "S1 2023-S1 2024",
        "notes": "Comparaisons semestrielles; données aériennes d'Abidjan et indicateurs routiers nationaux.",
    },
    "Chiffres_Cles_CIV_2025.pdf": {
        "name": "Chiffres clés de la Côte d'Ivoire 2025",
        "producer": "ANStat; sources indiquées dans le document: ANStat/RGPH2021/EDS2021",
        "period": "2015-2025",
        "notes": "Série démographique nationale; les valeurs postérieures au recensement ne sont pas des populations communales RGPH.",
    },
    "Analyses_Thematiques_Tome2_Migration.pdf": {
        "name": "RGPH 2021 — Rapport thématique, Tome 2 : Migration",
        "producer": "ANStat",
        "period": "Migration récente 2020-2021; indices durée de vie",
        "notes": "La migration résidentielle est distincte des déplacements quotidiens et des flux domicile-travail.",
    },
}

PDF_ASSESSMENTS = {
    "Cahier_des_charges_Orange_EcoMobility_Intelligence_Professionnel.pdf":
        "Cahier des charges et spécifications du projet; pas une source de statistiques observées.",
    "RGPH2021-RESULTATS-GLOBAUX-VF.pdf":
        "Population des 14 unités du district déjà chargée depuis la même source; aucune ligne locale recopiée.",
    "SMI_CIV-Round 1 Report_.pdf":
        "Enquête OIM 2023 limitée au Bounkani (317 villages); hors zone d'étude OEMI Abidjan, non importée.",
    "SSATP_UTM_FinalReport_COTEDIVOIRE - FINAL EDIT.pdf":
        "Rapport de politiques de mobilité urbaine (2018); contexte qualitatif ancien, non converti en observations.",
}

REQUIRED_FIELDS = {
    "source_pdf", "dataset_code", "data_domain", "indicator", "geography_level",
    "geography_name", "year_ref", "period", "value", "unit", "source_page",
    "source_table", "note",
}


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _source_record(filename: str, checksum: str) -> dict[str, Any]:
    metadata = SOURCE_METADATA[filename]
    return {
        "source_code": f"PDF_{checksum[:12]}".upper(),
        "source_name": metadata["name"],
        "producer": metadata["producer"],
        "source_type": "STATISTICAL_PDF",
        "license_or_terms": "Publication officielle; citer le producteur et le document. Licence de réutilisation à confirmer.",
        "source_url": None,
        "collected_at": datetime.now(timezone.utc).replace(tzinfo=None),
        "dataset_version": f"sha256:{checksum}",
        "geographic_level": "NATIONAL, DISTRICT ou AEROPORT selon l'indicateur",
        "reference_period": metadata["period"],
        "file_sha256": checksum,
        "access_status": "ACTIVE",
        "notes": metadata["notes"],
    }


def _read_candidates() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], Counter[str]]:
    with INPUT_CSV.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not REQUIRED_FIELDS.issubset(reader.fieldnames):
            raise ValueError(f"Colonnes manquantes dans {INPUT_CSV.name}")
        rows = list(reader)

    candidates: list[dict[str, Any]] = []
    sources: dict[str, dict[str, Any]] = {}
    checksums: dict[str, str] = {}
    seen: set[str] = set()
    duplicates: Counter[str] = Counter()
    for row_number, row in enumerate(rows, start=2):
        filename = row["source_pdf"].strip()
        if filename not in SOURCE_METADATA:
            raise ValueError(f"Source PDF non autorisée, ligne {row_number}: {filename}")
        source_path = INPUT_ROOT / filename
        if not source_path.is_file():
            raise FileNotFoundError(f"PDF source introuvable: {source_path}")
        try:
            year = int(row["year_ref"])
            value = float(row["value"])
            page = int(row["source_page"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Année, valeur ou page invalide, ligne {row_number}") from exc
        if year < 1900 or year > 2200 or page < 1:
            raise ValueError(f"Année ou page hors plage, ligne {row_number}")
        if not row["indicator"].strip() or not row["unit"].strip() or not row["geography_name"].strip():
            raise ValueError(f"Indicateur, unité ou géographie manquant, ligne {row_number}")

        if filename not in checksums:
            checksums[filename] = _file_hash(source_path)
            sources[filename] = _source_record(filename, checksums[filename])
        checksum = checksums[filename]
        normalized = {key: (value.strip() if isinstance(value, str) else value) for key, value in row.items()}
        normalized["year_ref"] = year
        normalized["source_page"] = page
        normalized["value"] = value
        record_material = {
            "source_sha256": checksum,
            "dataset_code": normalized["dataset_code"],
            "indicator": normalized["indicator"],
            "geography_level": normalized["geography_level"],
            "geography_name": normalized["geography_name"],
            "year_ref": year,
            "period": normalized["period"],
            "value": value,
            "unit": normalized["unit"],
            "source_page": page,
            "source_table": normalized["source_table"],
        }
        record_key = _hash(_canonical(record_material))
        if record_key in seen:
            duplicates[filename] += 1
            continue
        seen.add(record_key)
        candidates.append({
            "record_key": record_key,
            "dataset_code": normalized["dataset_code"],
            "data_domain": normalized["data_domain"],
            "indicator": normalized["indicator"],
            "category": normalized.get("category") or None,
            "subcategory": None,
            "geography_level": normalized["geography_level"],
            "geography_name": normalized["geography_name"],
            "year_ref": year,
            "value": value,
            "unit": normalized["unit"],
            "dimensions_json": json.dumps({
                "period": normalized["period"],
                "source_page": page,
                "source_table": normalized["source_table"],
            }, ensure_ascii=False, sort_keys=True),
            "raw_json": json.dumps(normalized, ensure_ascii=False, sort_keys=True),
            "_source_pdf": filename,
        })
    return candidates, sources, duplicates


def _insert_source(conn, source: dict[str, Any]) -> tuple[int, bool]:
    from sqlalchemy import text

    inserted_id = conn.execute(text("""
        INSERT INTO source_catalog
          (source_code,source_name,producer,source_type,license_or_terms,source_url,collected_at,
           dataset_version,geographic_level,reference_period,file_sha256,access_status,notes)
        VALUES
          (:source_code,:source_name,:producer,:source_type,:license_or_terms,:source_url,:collected_at,
           :dataset_version,:geographic_level,:reference_period,:file_sha256,:access_status,:notes)
        ON CONFLICT (source_code) DO NOTHING
        RETURNING source_id
    """), source).scalar_one_or_none()
    if inserted_id is not None:
        return int(inserted_id), True
    source_id = conn.execute(
        text("SELECT source_id FROM source_catalog WHERE source_code=:code"),
        {"code": source["source_code"]},
    ).scalar_one()
    return int(source_id), False


def _insert_observation(conn, source_id: int, record: dict[str, Any]) -> bool:
    from sqlalchemy import text

    inserted = conn.execute(text("""
        INSERT INTO observations_complementaires
          (record_key,source_id,dataset_code,data_domain,indicator,category,subcategory,geography_level,
           geography_name,year_ref,value,unit,dimensions_json,raw_json,loaded_at)
        VALUES
          (:record_key,:source_id,:dataset_code,:data_domain,:indicator,:category,:subcategory,:geography_level,
           :geography_name,:year_ref,:value,:unit,CAST(:dimensions_json AS jsonb),CAST(:raw_json AS jsonb),:loaded_at)
        ON CONFLICT (record_key) DO NOTHING
        RETURNING record_key
    """), {
        **{key: value for key, value in record.items() if not key.startswith("_")},
        "source_id": source_id,
        "loaded_at": datetime.now(timezone.utc).replace(tzinfo=None),
    }).scalar_one_or_none()
    return inserted is not None


def _sql_literal(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return repr(value)
    return "'" + str(value).replace("'", "''") + "'"


def _export_insert_sql(
    path: Path,
    candidates: list[dict[str, Any]],
    sources: dict[str, dict[str, Any]],
) -> None:
    source_values = []
    for source in sources.values():
        columns = (
            "source_code", "source_name", "producer", "source_type", "license_or_terms",
            "source_url", "collected_at", "dataset_version", "geographic_level",
            "reference_period", "file_sha256", "access_status", "notes",
        )
        source_values.append(
            "(" + ",".join(_sql_literal(source[column]) for column in columns) + ")"
        )

    observation_values = []
    for record in candidates:
        source_pdf = record["_source_pdf"]
        source_code = sources[source_pdf]["source_code"]
        columns = (
            "record_key", "dataset_code", "data_domain", "indicator", "category",
            "subcategory", "geography_level", "geography_name", "year_ref", "value",
            "unit", "dimensions_json", "raw_json",
        )
        values = [_sql_literal(record[column]) for column in columns[:11]]
        values.extend(
            f"CAST({_sql_literal(record[column])} AS jsonb)"
            for column in columns[11:]
        )
        observation_values.append(
            "(" + ",".join([_sql_literal(source_code), *values]) + ")"
        )

    sql = [
        "-- Généré par src/load_pdf_supplements.py; source et observations ajoutées sans remplacement.",
        "BEGIN;",
        f"\\ir {DDL.as_posix()}",
        "SET client_encoding TO 'UTF8';",
        "INSERT INTO source_catalog",
        "  (source_code,source_name,producer,source_type,license_or_terms,source_url,collected_at,",
        "   dataset_version,geographic_level,reference_period,file_sha256,access_status,notes)",
        "VALUES",
        "  " + ",\n  ".join(source_values),
        "ON CONFLICT (source_code) DO NOTHING;",
        "",
        "INSERT INTO observations_complementaires",
        "  (record_key,source_id,dataset_code,data_domain,indicator,category,subcategory,geography_level,",
        "   geography_name,year_ref,value,unit,dimensions_json,raw_json,loaded_at)",
        "SELECT v.record_key, s.source_id, v.dataset_code, v.data_domain, v.indicator, v.category,",
        "       v.subcategory, v.geography_level, v.geography_name, v.year_ref, v.value, v.unit,",
        "       v.dimensions_json, v.raw_json, CURRENT_TIMESTAMP",
        "FROM (VALUES",
        "  " + ",\n  ".join(observation_values),
        ") AS v(source_code,record_key,dataset_code,data_domain,indicator,category,subcategory,",
        "       geography_level,geography_name,year_ref,value,unit,dimensions_json,raw_json)",
        "JOIN source_catalog s ON s.source_code=v.source_code",
        "ON CONFLICT (record_key) DO NOTHING;",
        "COMMIT;",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(sql), encoding="utf-8")


def _write_report(
    candidates: list[dict[str, Any]],
    duplicates: Counter[str],
    apply: bool,
    inserted_by_file: Counter[str] | None = None,
    db_duplicates_by_file: Counter[str] | None = None,
) -> None:
    by_file = Counter(record["_source_pdf"] for record in candidates)
    results = []
    all_names = list(SOURCE_METADATA) + list(PDF_ASSESSMENTS)
    for filename in all_names:
        if filename in SOURCE_METADATA:
            candidate_count = by_file[filename]
            inserted = inserted_by_file[filename] if inserted_by_file else None
            db_duplicates = db_duplicates_by_file[filename] if db_duplicates_by_file else None
            results.append({
                "file": filename,
                "total_rows": candidate_count + duplicates[filename],
                "duplicates_in_extract": duplicates[filename],
                "new_rows": inserted if apply else candidate_count,
                "database_duplicates": db_duplicates,
                "table": "observations_complementaires",
                "transformations": "Extraction manuelle vérifiée; année, unité, période, géographie, page/table et note de portée conservées en dimensions/raw_json.",
                "status": "chargement appliqué (ON CONFLICT DO NOTHING)" if apply else "candidats distincts; conflits PostgreSQL non vérifiés",
            })
        else:
            results.append({
                "file": filename,
                "total_rows": "N/A — document de référence",
                "duplicates_in_extract": "N/A",
                "new_rows": 0,
                "database_duplicates": 0 if apply else None,
                "table": "Aucun chargement",
                "transformations": PDF_ASSESSMENTS[filename],
                "status": "évalué, non importé",
            })
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "apply" if apply else "dry-run",
        "inserted_rows": sum(inserted_by_file.values()) if inserted_by_file else 0,
        "files": results,
    }
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# Évaluation et fusion des indicateurs PDF",
        "",
        f"- Mode : **{report['mode']}**",
        f"- Observations structurées candidates : {sum(by_file.values()):,}.",
        f"- Observations réellement insérées : {report['inserted_rows']:,}.",
        "- Destination : `observations_complementaires`; données existantes inchangées (`ON CONFLICT DO NOTHING`).",
        "- Les valeurs nationales et district-wide ne sont pas ventilées par commune; les indicateurs migratoires ne représentent pas les trajets quotidiens.",
        "",
        "| Fichier | Lignes extraites | Doublons | Nouvelles lignes | Table cible | Transformation / statut |",
        "|---|---:|---:|---:|---|---|",
    ]
    for item in results:
        duplicate_count = item["duplicates_in_extract"]
        if item["database_duplicates"] is not None:
            try:
                duplicate_count = int(duplicate_count or 0) + int(item["database_duplicates"] or 0)
            except (TypeError, ValueError):
                if int(item["database_duplicates"] or 0):
                    raise
        lines.append(
            f"| `{item['file']}` | {item['total_rows']} | {duplicate_count} | {item['new_rows']} | "
            f"`{item['table']}` | {item['transformations']} ({item['status']}) |"
        )
    lines.extend([
        "",
        "## Évaluation d'usage",
        "",
        "- Les rapports 2023 et S1 2024 ajoutent des séries d'achalandage SOTRA/lagunaire, trafic aérien d'Abidjan, fret et sécurité routière. Elles sont agrégées et ne remplacent pas `mobilite_agregee` (qui attend une valeur par zone et période).",
        "- Le rapport Migration RGPH ajoute des indicateurs de migration résidentielle au niveau du district; ils ne doivent pas être interprétés comme des flux de navetteurs ou de déplacements quotidiens.",
        "- `Chiffres_Cles_CIV_2025.pdf` ajoute une série démographique nationale. La valeur de 2021 n'est pas réinsérée dans `population_territoriale`; les autres années restent au niveau NATIONAL.",
        "- RGPH global n'est pas dupliqué: les 14 lignes locales existantes proviennent déjà du RGPH 2021. Le cahier des charges, le SMI Bounkani (hors périmètre) et le rapport SSATP 2018 restent des références documentaires.",
        "- La licence de réutilisation des statistiques PDF n'est pas explicite dans les fichiers; conserver l'attribution et la vérifier avant redistribution.",
        "",
        "### Références de provenance",
        "",
        "Chaque observation porte la page, le tableau/graphique, la période et le texte de contexte dans `dimensions_json` et `raw_json`; le `source_catalog` conserve le SHA-256 du PDF source.",
    ])
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(apply: bool = False) -> dict[str, Any]:
    candidates, sources, duplicates = _read_candidates()
    inserted_by_file: Counter[str] = Counter()
    db_duplicates_by_file: Counter[str] = Counter()
    if apply:
        from sql_utils import run_sql_file
        from oemi_common import db_engine
        from sqlalchemy import text

        engine = db_engine()
        run_sql_file(engine, DDL)
        with engine.begin() as conn:
            table = conn.execute(text("SELECT to_regclass('public.observations_complementaires')")).scalar_one()
            if table is None:
                raise RuntimeError("La table observations_complementaires n'existe pas après le DDL.")
            source_ids = {}
            for filename, source in sources.items():
                source_ids[filename] = _insert_source(conn, source)[0]
            for record in candidates:
                filename = record["_source_pdf"]
                inserted = _insert_observation(conn, source_ids[filename], record)
                inserted_by_file[filename] += int(inserted)
                db_duplicates_by_file[filename] += int(not inserted)
        engine.dispose()
    _write_report(candidates, duplicates, apply, inserted_by_file, db_duplicates_by_file)
    return {
        "mode": "apply" if apply else "dry-run",
        "candidate_rows": len(candidates),
        "inserted_rows": sum(inserted_by_file.values()),
        "report": str(REPORT_MD.relative_to(ROOT)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--apply", action="store_true", help="Insérer uniquement les clés absentes dans PostgreSQL.")
    actions.add_argument(
        "--export-sql",
        nargs="?",
        const=str(INSERT_SQL),
        help="Générer le SQL idempotent à exécuter avec psql (chemin optionnel).",
    )
    args = parser.parse_args()
    if args.export_sql:
        candidates, sources, duplicates = _read_candidates()
        destination = Path(args.export_sql)
        if not destination.is_absolute():
            destination = ROOT / destination
        _export_insert_sql(destination, candidates, sources)
        _write_report(candidates, duplicates, apply=False)
        result = {
            "mode": "export-sql",
            "candidate_rows": len(candidates),
            "sql_file": str(destination),
            "report": str(REPORT_MD.relative_to(ROOT)),
        }
    else:
        result = run(apply=args.apply)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
