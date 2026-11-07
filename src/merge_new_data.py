"""Analyse et fusion additive des nouveaux fichiers tabulaires déposés à la racine.

Par défaut, produit un rapport sans écrire dans PostgreSQL :
    python src/merge_new_data.py

Pour insérer uniquement les clés absentes, après revue du rapport :
    python src/merge_new_data.py --apply

Les autres fichiers racine (PDF, OSM, GeoPackage, PBF) sont inventoriés et
documentés, mais ne sont pas importés sans conversion et validation spécifiques.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
import unicodedata
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
INPUT_ROOT = ROOT.parent
SQL_PATH = ROOT / "sql" / "06_merge_new_data.sql"
REPORT_MD = PROC / "merge_report.md"
REPORT_JSON = PROC / "merge_report.json"
PDF_REPORT_JSON = PROC / "pdf_merge_report.json"
GEOFABRIK_REPORT_JSON = PROC / "geofabrik_merge_report.json"
REJECTED_DIR = ROOT / "data" / "rejected"
CURRENT_YEAR = datetime.now(timezone.utc).year


def norm_name(value: Any) -> str:
    text_value = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", " ", text_value).strip().upper()


def slug(value: Any) -> str:
    return norm_name(value).replace(" ", "-")


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sql_text(statement: str) -> Any:
    from sqlalchemy import text as sqlalchemy_text

    return sqlalchemy_text(statement)


PORTAL_PREFIX = norm_name("Portail officiel des données ouvertes")


@dataclass(frozen=True)
class Rule:
    code: str
    domain: str
    target: str
    description: str


RULES = {
    norm_name("Accidents-du-travail"): Rule(
        "accidents_travail", "SOCIAL_SANTE_TRAVAIL", "observations_complementaires",
        "Année + catégorie et sous-catégorie conservées comme dimensions; valeur en nombre d'accidents.",
    ),
    norm_name("Evolution du Budget de l'Etat de Côte d'Ivoire entre 2000 et 2023 (milliard)"): Rule(
        "budget_etat", "ECONOMIE_FINANCES", "observations_complementaires",
        "Année tirée de INDICATEUR; valeur budgétaire conservée en milliards, devise à confirmer.",
    ),
    norm_name("Evolution_Nombre_Abonnes_1960_2023"): Rule(
        "abonnes_telecom", "TELECOMMUNICATIONS", "observations_complementaires",
        "Une observation par année et série (total / PEPT); cellules vides ignorées.",
    ),
    norm_name("Frequentations des musees et institutions assimilees"): Rule(
        "frequentation_musees", "CULTURE_TOURISME", "observations_complementaires",
        "Année, établissement, catégorie et détail conservés; effectif utilisé comme valeur.",
    ),
    norm_name("metadata_regions_20261104203030"): Rule(
        "metadata_regions", "DEMOGRAPHIE_TERRITOIRE", "observations_complementaires",
        "Population, superficie et densité éclatées en indicateurs; année de référence absente donc NULL.",
    ),
    norm_name("planification-electrification-rurale-proner"): Rule(
        "electrification_rurale", "ENERGIE", "observations_complementaires",
        "Année + nombre de localités et taux de couverture; les unités sont explicites.",
    ),
    norm_name("Psgouv 2023- juin 2024 final"): Rule(
        "psgouv_resultats", "PROGRAMMES_PUBLICS", "observations_complementaires",
        "Désignation utilisée comme indicateur; district/région, initiative et catégorie préservés.",
    ),
    norm_name("Repartition des localites selon le type Urbain Rural RGPH 2021"): Rule(
        "rgph_localites_urbain_rural", "DEMOGRAPHIE", "observations_complementaires",
        "Chaque ligne est éclatée en indicateurs de nombre, pourcentage, population et moyenne.",
    ),
}

PORTAL_FIELDS = (
    "Identifiant", "Titre", "Description", "Themes", "Concepts", "Couverture spatiale",
    "Page", "Api", "Date de création", "Date de mise a jour",
)


def _trim(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return [_trim(item) for item in value]
    return value


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _comparison_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _comparison_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_comparison_value(item) for item in value]
    if isinstance(value, str):
        value = value.strip()
        try:
            return format(Decimal(value).quantize(Decimal("0.000001")).normalize(), "f")
        except InvalidOperation:
            return value
    return value


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _read_csv(path: Path) -> tuple[list[dict[str, Any]], str]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        sample = stream.read(8192)
        stream.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        rows = []
        for raw in csv.DictReader(stream, dialect=dialect):
            rows.append({str(key): _trim(value) for key, value in raw.items() if key is not None})
            if None in raw and any(_trim(v) for v in (raw.get(None) or [])):
                rows[-1]["__malformed_extra_fields__"] = _trim(raw[None])
    return rows, dialect.delimiter


def _number(value: Any) -> float | None:
    if value is None:
        return None
    raw = str(value).strip().replace("\u00a0", "").replace("\u202f", "").replace(" ", "")
    if not raw:
        return None
    raw = raw.replace("%", "")
    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        raw = raw.replace(",", ".")
    try:
        number = float(raw)
    except ValueError:
        return None
    if not (number == number and abs(number) != float("inf")):
        return None
    return number


def _year(value: Any, required: bool = True) -> int | None:
    number = _number(value)
    if number is None:
        if required:
            raise ValueError("année absente ou non numérique")
        return None
    year = int(number)
    if number != year or year < 1900 or year > CURRENT_YEAR + 1:
        raise ValueError(f"année hors plage: {value}")
    return year


def _base_observation(
    rule: Rule,
    dataset_code: str,
    row: dict[str, Any],
    indicator: str,
    value: Any,
    unit: str | None,
    year: int | None,
    geography_level: str = "NATIONAL",
    geography_name: str = "Côte d'Ivoire",
    category: str | None = None,
    subcategory: str | None = None,
    dimensions: dict[str, Any] | None = None,
) -> dict[str, Any]:
    key_material = _canonical({"dataset": dataset_code, "row": row, "indicator": indicator})
    return {
        "record_key": _hash(key_material),
        "dataset_code": dataset_code,
        "domain": rule.domain,
        "indicator": indicator,
        "category": category,
        "subcategory": subcategory,
        "geography_level": geography_level,
        "geography_name": geography_name,
        "year_ref": year,
        "value": _number(value),
        "unit": unit,
        "dimensions_json": json.dumps(dimensions or {}, ensure_ascii=False, sort_keys=True),
        "raw_json": json.dumps(row, ensure_ascii=False, sort_keys=True, default=str),
    }


def _observations(rule: Rule, row: dict[str, Any]) -> list[dict[str, Any]]:
    if "__malformed_extra_fields__" in row:
        raise ValueError(f"colonnes excédentaires: {row['__malformed_extra_fields__']}")
    if rule.code == "accidents_travail":
        year = _year(row.get("Année"))
        value = row.get("Nombre d'accidents au travail")
        if _number(value) is None:
            raise ValueError("nombre d'accidents absent ou non numérique")
        return [_base_observation(rule, rule.code, row, "Nombre d'accidents au travail", value, "accidents", year,
                                  category=row.get("Catégorie"), subcategory=row.get("Sous-catégorie"))]

    if rule.code == "budget_etat":
        year = _year(row.get("INDICATEUR"))
        value = row.get("Budget de l'Etat milliards")
        if _number(value) is None:
            raise ValueError("budget absent ou non numérique")
        return [_base_observation(rule, rule.code, row, "Budget de l'Etat", value,
                                  "milliards (devise à confirmer)", year)]

    if rule.code == "abonnes_telecom":
        year = _year(row.get("Année"))
        definitions = (
            ("Nombre d'abonnés total", "abonnés total", "total"),
            ("Nombre d'abonnés PEPT", "abonnés PEPT", "PEPT"),
        )
        return [
            _base_observation(rule, rule.code, row, indicator, row.get(field), "abonnés", year,
                              category=category)
            for field, indicator, category in definitions
            if _number(row.get(field)) is not None
        ]

    if rule.code == "frequentation_musees":
        year = _year(row.get("ANNEE"))
        value = row.get("EFFECTIF")
        if _number(value) is None:
            raise ValueError("effectif absent ou non numérique")
        museum = row.get("MUSEES OU INSTITUTIONS ASSIMILEES") or "Non renseigné"
        detail = row.get("DETAILS")
        return [_base_observation(
            rule, rule.code, row, "Fréquentation des musées", value,
            "visiteurs" if norm_name(detail or "") == "VISITEURS" else "effectif", year,
            geography_level="INSTITUTION", geography_name=museum,
            category=row.get("CATEGORIE"), subcategory=detail,
        )]

    if rule.code == "metadata_regions":
        region = row.get("NOM")
        if not region:
            raise ValueError("nom de région absent")
        definitions = (
            ("POPULATION (Hbt)", "Population régionale", "habitants"),
            ("SUPERFICIE (Km²)", "Superficie régionale", "km²"),
            ("DENSITE (Hbt/Km²)", "Densité régionale", "habitants/km²"),
        )
        return [
            _base_observation(rule, rule.code, row, indicator, row.get(field), unit, None,
                              geography_level="REGION", geography_name=region,
                              dimensions={"reference_year": None, "file_date_is_not_reference_year": True})
            for field, indicator, unit in definitions
            if _number(row.get(field)) is not None
        ]

    if rule.code == "electrification_rurale":
        year = _year(row.get("Année"))
        definitions = (
            ("Nombre localités électrifiées", "Localités rurales électrifiées", "localités"),
            ("Taux de couverture (%)", "Taux de couverture de l'électrification rurale", "%"),
        )
        return [
            _base_observation(rule, rule.code, row, indicator, row.get(field), unit, year)
            for field, indicator, unit in definitions
            if _number(row.get(field)) is not None
        ]

    if rule.code == "psgouv_resultats":
        year = 2024
        region = row.get("Région")
        district = row.get("District")
        geography_level = "REGION" if region else "DISTRICT"
        geography_name = region or district or "Côte d'Ivoire"
        result = row.get("Résultats")
        return [_base_observation(
            rule, rule.code, row, row.get("Désignation") or "Résultat PSGouv", result, None, year,
            geography_level=geography_level, geography_name=geography_name,
            category=row.get("types d'initative"), subcategory=row.get("Catégorie"),
            dimensions={"district": district, "resultat_textuel": result if _number(result) is None else None,
                        "reference_period": "2023-06/2024"},
        )]

    if rule.code == "rgph_localites_urbain_rural":
        locality_type = row.get("Type de localité")
        if not locality_type:
            raise ValueError("type de localité absent")
        definitions = (
            ("Nombre de localités", "Nombre de localités", "localités"),
            ("% du total", "Part des localités", "%"),
            ("Population", "Population par type de localité", "habitants"),
            ("% Population", "Part de la population", "%"),
            ("Population moyenne par localité", "Population moyenne par localité", "habitants/localité"),
        )
        return [
            _base_observation(rule, rule.code, row, indicator, row.get(field), unit, 2021,
                              category=locality_type)
            for field, indicator, unit in definitions
            if _number(row.get(field)) is not None
        ]

    raise ValueError(f"règle de transformation inconnue: {rule.code}")


def _source_code(name: str, checksum: str) -> str:
    return f"NEW_{slug(name)[:18]}_{checksum[:8]}".upper()[:40]


def _source_record(name: str, checksum: str, version: str, row_count: int) -> dict[str, Any]:
    return {
        "source_code": _source_code(name, checksum),
        "source_name": name[:180],
        "producer": None,
        "source_type": "EXTERNAL_TABULAR",
        "license_or_terms": "À confirmer auprès de la source d'origine; le fichier ne fournit pas toujours la licence.",
        "source_url": None,
        "collected_at": utcnow(),
        "dataset_version": version[:100],
        "geographic_level": None,
        "reference_period": None,
        "file_sha256": checksum,
        "access_status": "PLANNED",
        "notes": f"Fichier livré à la racine; {row_count} lignes source; chargement additif OEMI.",
    }


def _insert_source(conn, source: dict[str, Any]) -> tuple[int, bool]:
    result = conn.execute(_sql_text("""
        INSERT INTO source_catalog
          (source_code,source_name,producer,source_type,license_or_terms,source_url,collected_at,
           dataset_version,geographic_level,reference_period,file_sha256,access_status,notes)
        VALUES
          (:source_code,:source_name,:producer,:source_type,:license_or_terms,:source_url,:collected_at,
           :dataset_version,:geographic_level,:reference_period,:file_sha256,:access_status,:notes)
        ON CONFLICT (source_code) DO NOTHING
        RETURNING source_id
    """), source)
    inserted_id = result.scalar_one_or_none()
    source_id = inserted_id or conn.execute(
        _sql_text("SELECT source_id FROM source_catalog WHERE source_code=:code"),
        {"code": source["source_code"]},
    ).scalar_one()
    return int(source_id), inserted_id is not None


def _insert_observation(conn, source_id: int, observation: dict[str, Any]) -> bool:
    result = conn.execute(_sql_text("""
        INSERT INTO observations_complementaires
          (record_key,source_id,dataset_code,data_domain,indicator,category,subcategory,geography_level,
           geography_name,year_ref,value,unit,dimensions_json,raw_json,loaded_at)
        VALUES
          (:record_key,:source_id,:dataset_code,:domain,:indicator,:category,:subcategory,:geography_level,
           :geography_name,:year_ref,:value,:unit,CAST(:dimensions_json AS jsonb),CAST(:raw_json AS jsonb),:loaded_at)
        ON CONFLICT (record_key) DO NOTHING
        RETURNING record_key
    """), {**observation, "source_id": source_id, "loaded_at": utcnow()})
    return result.scalar_one_or_none() is not None


def _portal_dataset(row: dict[str, Any], input_file: str) -> dict[str, Any]:
    if "__malformed_extra_fields__" in row:
        raise ValueError("colonnes excédentaires (ligne CSV mal formée)")
    identifier = row.get("Identifiant") or _hash(_canonical(row))[:16]
    code = f"DGC_{slug(str(identifier))[:22]}_{_hash(str(identifier))[:8]}".upper()[:40]
    link = row.get("Api") or row.get("Page")
    return {
        "source_code": code,
        "source_name": (row.get("Titre") or str(identifier))[:180],
        "producer": "Portail officiel des données ouvertes de Côte d'Ivoire",
        "source_type": "OPEN_DATA",
        "license_or_terms": "Licence et conditions de réutilisation à vérifier sur la fiche du jeu.",
        "source_url": link[:700] if link else None,
        "collected_at": utcnow(),
        "dataset_version": (row.get("Date de mise a jour") or row.get("Date de création") or "inventaire local")[:100],
        "geographic_level": (row.get("Couverture spatiale") or None),
        "reference_period": None,
        "file_sha256": None,
        "access_status": "PLANNED",
        "notes": json.dumps({key: row.get(key) for key in PORTAL_FIELDS if key not in
                             {"Identifiant", "Titre", "Api", "Page", "Date de mise a jour", "Date de création"}},
                            ensure_ascii=False, sort_keys=True),
        "_report_file": input_file,
    }


def _column_index(cell_ref: str) -> int:
    letters = re.match(r"[A-Z]+", cell_ref.upper())
    if not letters:
        return 0
    result = 0
    for char in letters.group(0):
        result = result * 26 + ord(char) - ord("A") + 1
    return result - 1


def _read_xlsx_first_sheet(path: Path) -> list[dict[str, Any]]:
    ns = {
        "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
        "rel": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    }
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
            shared_strings = [
                "".join(node.text or "" for node in item.findall(".//main:t", ns))
                for item in root.findall("main:si", ns)
            ]
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        relationships = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {item.attrib["Id"]: item.attrib["Target"] for item in relationships}
        sheets = workbook.findall("main:sheets/main:sheet", ns)
        if not sheets:
            return []
        target = targets[sheets[0].attrib[f"{{{ns['rel']}}}id"]].lstrip("/")
        sheet_path = target if target.startswith("xl/") else f"xl/{target}"
        sheet = ElementTree.fromstring(archive.read(sheet_path))
        raw_rows: list[list[str]] = []
        for row in sheet.findall(".//main:sheetData/main:row", ns):
            cells = row.findall("main:c", ns)
            values = [""] * (max((_column_index(c.attrib.get("r", "")) for c in cells), default=-1) + 1)
            for cell in cells:
                index = _column_index(cell.attrib.get("r", ""))
                value = cell.find("main:v", ns)
                inline = cell.find("main:is", ns)
                cell_value = value.text if value is not None else ""
                if cell.attrib.get("t") == "s" and cell_value:
                    cell_value = shared_strings[int(cell_value)]
                elif inline is not None:
                    cell_value = "".join(node.text or "" for node in inline.findall(".//main:t", ns))
                values[index] = cell_value
            raw_rows.append(values)
    if not raw_rows:
        return []
    headers = [str(value).strip() for value in raw_rows[0]]
    return [
        {headers[i]: row[i].strip() if i < len(row) else "" for i in range(len(headers)) if headers[i]}
        for row in raw_rows[1:] if any(str(value).strip() for value in row)
    ]


def _file_inventory() -> list[Path]:
    files = [path for path in INPUT_ROOT.iterdir() if path.is_file()]
    gpkg_dir = INPUT_ROOT / "ivory-coast-261103-free.gpkg"
    if gpkg_dir.is_dir():
        files.extend(path for path in gpkg_dir.iterdir() if path.is_file())
    return sorted(files, key=lambda path: path.name.casefold())


def _gpkg_summary(path: Path) -> tuple[int, int, str]:
    uri = f"file:{path.as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as db:
        layers = db.execute(
            "SELECT table_name FROM gpkg_contents WHERE data_type='features' ORDER BY table_name"
        ).fetchall()
        total, duplicates, summaries = 0, 0, []
        for (table,) in layers:
            safe_table = str(table).replace('"', '""')
            columns = {row[1] for row in db.execute(f'PRAGMA table_info("{safe_table}")')}
            count = db.execute(f'SELECT COUNT(*) FROM "{safe_table}"').fetchone()[0]
            dup = 0
            if "osm_id" in columns:
                distinct = db.execute(
                    f'SELECT COUNT(DISTINCT osm_id) FROM "{safe_table}"'
                ).fetchone()[0]
                dup = count - distinct
            total += count
            duplicates += dup
            summaries.append(f"{table}: {count:,} entités")
        return total, duplicates, "; ".join(summaries)


def _osm_xml_summary(path: Path) -> tuple[int, int, str]:
    counts: Counter[str] = Counter()
    keys: set[tuple[str, str]] = set()
    duplicates = 0
    for _, element in ElementTree.iterparse(path, events=("end",)):
        if element.tag in {"node", "way", "relation"}:
            kind = element.tag
            counts[kind] += 1
            key = (kind, element.attrib.get("id", ""))
            if key in keys:
                duplicates += 1
            keys.add(key)
            element.clear()
    return sum(counts.values()), duplicates, ", ".join(f"{key}: {value:,}" for key, value in sorted(counts.items()))


def analyze(apply: bool = False) -> dict[str, Any]:
    files = _file_inventory()
    entries: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    portal_seen: set[str] = set()
    portal_duplicates = Counter()
    csv_contents: dict[str, list[dict[str, Any]]] = {}
    source_catalog_rows: list[dict[str, Any]] = []
    rejected_rows = Counter()
    rejected_reasons: dict[str, Counter[str]] = {}
    rejected_records: list[dict[str, Any]] = []

    for path in files:
        relpath = str(path.relative_to(INPUT_ROOT))
        entry: dict[str, Any] = {
            "file": relpath,
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
            "total_rows": "N/A",
            "duplicates": "N/A",
            "new_rows": 0,
            "rejected_rows": 0,
            "table": "Aucun chargement automatique",
            "transformations": "Fichier de référence; validation/import spécifique requis.",
            "status": "documenté, non chargé",
        }
        suffix = path.suffix.casefold()
        stem_key = norm_name(path.stem)

        if suffix == ".csv":
            rows, delimiter = _read_csv(path)
            entry["total_rows"] = len(rows)
            entry["delimiter"] = delimiter
            csv_contents[path.name] = rows
            if stem_key.startswith(PORTAL_PREFIX):
                entry.update(table="source_catalog", transformations=(
                    "Catalogue de jeux; dédoublonnage par Identifiant global entre le fichier complet et ses vues filtrées; licence laissée à vérifier."
                ), status="analysé")
                local_seen: set[str] = set()
                rejected_reasons[path.name] = Counter()
                for record_index, row in enumerate(rows, start=1):
                    if "__malformed_extra_fields__" in row:
                        reason = "colonnes excédentaires (ligne CSV mal formée)"
                        rejected_rows[path.name] += 1
                        rejected_reasons[path.name][reason] += 1
                        rejected_records.append({
                            "input_file": path.name,
                            "record_index": record_index,
                            "reason": reason,
                            "raw_row_json": _canonical(row),
                        })
                        continue
                    ident = str(row.get("Identifiant") or "").strip()
                    key = ident or _hash(_canonical(row))
                    if key in local_seen or key in portal_seen:
                        portal_duplicates[path.name] += 1
                        continue
                    local_seen.add(key)
                    portal_seen.add(key)
                    source_catalog_rows.append(_portal_dataset(row, path.name))
                entry["duplicates"] = portal_duplicates[path.name]
                entry["new_rows"] = len(local_seen)
                entry["rejected_rows"] = rejected_rows[path.name]
                entry["rejection_details"] = "; ".join(
                    f"{reason}: {count}" for reason, count in rejected_reasons[path.name].items()
                )
                entry["status"] = "candidats catalogue"
                entries.append(entry)
                continue
            rule = RULES.get(stem_key)
            if rule is None:
                entry.update(status="non classé", transformations="Aucune règle automatique; à qualifier manuellement.")
                entries.append(entry)
                continue
            entry["table"] = rule.target
            entry["transformations"] = rule.description
            source_version = f"sha256:{entry['sha256']}"
            source = _source_record(path.name, entry["sha256"], source_version, len(rows))
            seen_rows: set[str] = set()
            local_duplicates = 0
            produced = 0
            dataset_code = rule.code
            rejected_reasons[path.name] = Counter()
            for record_index, row in enumerate(rows, start=1):
                row_hash = _hash(_canonical(row))
                if row_hash in seen_rows:
                    local_duplicates += 1
                    continue
                seen_rows.add(row_hash)
                try:
                    records = _observations(rule, row)
                except ValueError as exc:
                    rejected_rows[path.name] += 1
                    rejected_reasons[path.name][str(exc)] += 1
                    rejected_records.append({
                        "input_file": path.name,
                        "record_index": record_index,
                        "reason": str(exc),
                        "raw_row_json": _canonical(row),
                    })
                    continue
                for record in records:
                    if any(item["record_key"] == record["record_key"] for item in candidates):
                        local_duplicates += 1
                        continue
                    candidates.append(record)
                    produced += 1
            entry.update(
                duplicates=local_duplicates,
                new_rows=produced,
                rejected_rows=rejected_rows[path.name],
                rejection_details="; ".join(
                    f"{reason}: {count}" for reason, count in rejected_reasons[path.name].items()
                ),
                status="candidats indicateurs" if not apply else "en attente d'insertion",
            )
            source["_report_file"] = path.name
            source_catalog_rows.append(source)
            entries.append(entry)
            continue

        if suffix == ".xlsx":
            try:
                xlsx_rows = _read_xlsx_first_sheet(path)
                entry["total_rows"] = len(xlsx_rows)
                csv_name = next((name for name in csv_contents if norm_name(Path(name).stem) == stem_key), None)
                if csv_name and Counter(_canonical(_comparison_value(row)) for row in xlsx_rows) == Counter(
                    _canonical(_comparison_value(row)) for row in csv_contents[csv_name]
                ):
                    entry.update(duplicates=len(xlsx_rows), new_rows=0, table="observations_complementaires",
                                 transformations=f"Copie Excel de {csv_name}; lignes déjà représentées par le CSV, non chargée.",
                                 status="miroir du CSV")
                else:
                    entry.update(table="À qualifier", transformations="Classeur inventorié; non chargé automatiquement.")
            except (OSError, KeyError, ValueError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
                entry["status"] = f"lecture impossible: {exc}"
            entries.append(entry)
            continue

        if suffix == ".gpkg":
            try:
                count, duplicates, detail = _gpkg_summary(path)
                entry.update(total_rows=count, duplicates=duplicates,
                             table="lieux_osm (points) / zones_geographiques (ADM); aucune cible pour bâtiments et lignes",
                             transformations=f"GeoPackage OSM national; {detail}. Non chargé: filtrage Abidjan, contrôle des géométries et dédoublonnage requis.")
            except (sqlite3.Error, OSError) as exc:
                entry["status"] = f"lecture impossible: {exc}"
            entries.append(entry)
            continue

        if suffix == ".osm":
            try:
                count, duplicates, detail = _osm_xml_summary(path)
                entry.update(total_rows=count, duplicates=duplicates,
                             table="lieux_osm (points) / zones_geographiques (limites); lignes sans cible",
                             transformations=f"XML OSM; {detail}. Non chargé: faire une extraction locale par zone et appliquer osm_category().")
            except (OSError, ElementTree.ParseError) as exc:
                entry["status"] = f"lecture impossible: {exc}"
            entries.append(entry)
            continue

        if suffix == ".pbf":
            entry.update(table="lieux_osm (après extraction et normalisation)",
                         transformations="PBF binaire; comptage exact nécessite osmium/pyrosm. Source nationale, ne pas charger sans filtre spatial.")
        elif suffix == ".pdf":
            entry.update(table="source_catalog (référence à valider)",
                         transformations="Document PDF; lignes de données non dénombrables sans extraction et vérification humaine.")
        entries.append(entry)

    # Portal cross-file duplicates are computed in input order; revise each file's count to actual
    # duplicates against earlier inventories, including exact repeats within each file.
    for entry in entries:
        name = Path(entry["file"]).name
        if name in portal_duplicates:
            entry["duplicates"] = portal_duplicates[name]
            entry["new_rows"] = max(0, int(entry["total_rows"]) - portal_duplicates[name])

    if apply:
        from sql_utils import run_sql_file
        from oemi_common import db_engine

        engine = db_engine()
        run_sql_file(engine, SQL_PATH)
        inserted_sources = 0
        inserted_observations = 0
        inserted_sources_by_file = Counter()
        inserted_observations_by_dataset = Counter()
        duplicate_observations_by_dataset = Counter()
        with engine.begin() as conn:
            source_ids: dict[str, int] = {}
            for source in source_catalog_rows:
                source_row = {key: value for key, value in source.items() if not key.startswith("_")}
                source_id, added = _insert_source(conn, source_row)
                source_ids[source["source_code"]] = source_id
                inserted_sources += int(added)
                inserted_sources_by_file[source["_report_file"]] += int(added)

            source_file_by_dataset = {
                RULES[norm_name(Path(entry["file"]).stem)].code: entry["file"]
                for entry in entries
                if entry["file"].lower().endswith(".csv")
                and norm_name(Path(entry["file"]).stem) in RULES
                and entry["table"] == "observations_complementaires"
            }
            for observation in candidates:
                name = source_file_by_dataset.get(observation["dataset_code"])
                if name is None:
                    continue
                entry = next(item for item in entries if item["file"] == name)
                sid = source_ids[_source_code(Path(name).name, entry["sha256"])]
                inserted = _insert_observation(conn, sid, observation)
                inserted_observations += int(inserted)
                inserted_observations_by_dataset[observation["dataset_code"]] += int(inserted)
                duplicate_observations_by_dataset[observation["dataset_code"]] += int(not inserted)

        for entry in entries:
            filename = entry["file"]
            if entry["table"] == "observations_complementaires" and filename.lower().endswith(".csv"):
                dataset_code = RULES[norm_name(Path(filename).stem)].code
                entry["new_rows"] = inserted_observations_by_dataset[dataset_code]
                db_duplicates = duplicate_observations_by_dataset[dataset_code]
                entry["database_duplicates"] = db_duplicates
                entry["duplicates"] = int(entry["duplicates"]) + db_duplicates
            elif entry["table"] == "source_catalog" and filename.lower().endswith(".csv"):
                candidate_rows = int(entry["new_rows"])
                inserted_rows = inserted_sources_by_file[filename]
                entry["new_rows"] = inserted_rows
                entry["database_duplicates"] = max(0, candidate_rows - inserted_rows)
                entry["duplicates"] = int(entry["duplicates"]) + entry["database_duplicates"]
            if entry["status"] == "en attente d'insertion":
                entry["status"] = "chargement appliqué (ON CONFLICT DO NOTHING)"
        report = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "mode": "apply",
            "inserted_sources": inserted_sources,
            "inserted_observations": inserted_observations,
            "files": entries,
            "rejected_records": rejected_records,
        }
        _write_reports(report, actual_new_rows=True)
        engine.dispose()
        return report

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "dry-run",
        "inserted_sources": None,
        "inserted_observations": None,
        "files": entries,
        "rejected_records": rejected_records,
    }
    _write_reports(report, actual_new_rows=False)
    return report


def _write_reports(report: dict[str, Any], actual_new_rows: bool) -> None:
    PROC.mkdir(parents=True, exist_ok=True)
    rejected_path = None
    rejected_records = report.get("rejected_records", [])
    if rejected_records:
        REJECTED_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        rejected_path = REJECTED_DIR / f"merge_new_data_rejected_{stamp}.csv"
        with rejected_path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=("input_file", "record_index", "reason", "raw_row_json")
            )
            writer.writeheader()
            writer.writerows(rejected_records)
        report["rejected_file"] = str(rejected_path.relative_to(ROOT))
    entries = report["files"]
    def count_value(value: Any) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    pdf_report = json.loads(PDF_REPORT_JSON.read_text(encoding="utf-8")) if PDF_REPORT_JSON.is_file() else None
    geofabrik_report = (
        json.loads(GEOFABRIK_REPORT_JSON.read_text(encoding="utf-8"))
        if GEOFABRIK_REPORT_JSON.is_file() else None
    )
    pdf_files = {
        item["file"]: item
        for item in (pdf_report or {}).get("files", [])
        if item.get("table") == "observations_complementaires"
    }
    if pdf_report and pdf_report.get("mode") == "apply":
        for entry in entries:
            specialized = pdf_files.get(entry["file"])
            if specialized:
                entry.update(
                    total_rows=specialized["total_rows"],
                    duplicates=count_value(specialized["duplicates_in_extract"])
                    + count_value(specialized["database_duplicates"]),
                    new_rows=count_value(specialized["new_rows"]),
                    table="observations_complementaires (chargeur PDF)",
                    transformations=f"{specialized['transformations']} Voir pdf_merge_report.md.",
                    status=specialized["status"],
                )
    if geofabrik_report and geofabrik_report.get("mode") == "apply":
        source_file = str(geofabrik_report.get("source_file", "")).replace("\\", "/")
        for entry in entries:
            if entry["file"].replace("\\", "/") == source_file:
                entry.update(
                    total_rows=geofabrik_report["total_source_features"],
                    duplicates=count_value(geofabrik_report["duplicate_source_features_in_area"])
                    + count_value(geofabrik_report["duplicates_in_core_or_previous_load"]),
                    new_rows=count_value(geofabrik_report["inserted_features"]),
                    table="osm_geofabrik_features",
                    transformations=(
                        "Filtrage exact sur Abidjan, dédoublonnage contre les tables centrales, "
                        "géométries conservées dans la table dédiée. Voir geofabrik_merge_report.md."
                    ),
                    status="chargement appliqué (ON CONFLICT DO NOTHING)",
                )

    summary = {
        "root_files_reviewed": len(entries),
        "csv_source_rows": sum(count_value(item["total_rows"]) for item in entries
                               if item["file"].lower().endswith(".csv")),
        "duplicate_csv_rows_or_observations": sum(count_value(item["duplicates"]) for item in entries
                                                   if item["file"].lower().endswith(".csv")),
        "rejected_source_rows": sum(count_value(item["rejected_rows"]) for item in entries
                                    if item["file"].lower().endswith(".csv")),
        "observation_records": sum(count_value(item["new_rows"]) for item in entries
                                   if item["table"] == "observations_complementaires"
                                   and item["file"].lower().endswith(".csv")),
        "portal_catalog_records": sum(count_value(item["new_rows"]) for item in entries
                                      if item["table"] == "source_catalog"),
        "xlsx_mirror_rows": sum(count_value(item["duplicates"]) for item in entries
                                if item["file"].lower().endswith(".xlsx")),
        "pdf_observations_inserted": (
            count_value(pdf_report.get("inserted_rows"))
            if pdf_report and pdf_report.get("mode") == "apply" else None
        ),
        "geofabrik_features_inserted": (
            count_value(geofabrik_report.get("inserted_features"))
            if geofabrik_report and geofabrik_report.get("mode") == "apply" else None
        ),
    }
    report["summary"] = summary
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    summary_label = "insérées" if actual_new_rows else "nouvelles/candidates"
    mode_note = (
        "Comptages d'insertion observés dans PostgreSQL; les clés déjà présentes ont été ignorées."
        if actual_new_rows else
        "Simulation locale: « nouvelles lignes » = candidats distincts après dédoublonnage des fichiers; les conflits avec la base ne sont pas connus."
    )
    lines = [
        "# Rapport de fusion des nouveaux fichiers",
        "",
        f"- Généré le : {report['generated_at']}",
        f"- Mode : **{report['mode']}**",
        f"- Règle de sécurité : {mode_note}",
        "- Aucun `UPDATE`, `DELETE` ou remplacement de ligne n'est exécuté.",
        "",
        "## Analyse des tables existantes",
        "",
        "| Table | Clé primaire / unicité | Contraintes et usage retenus |",
        "|---|---|---|",
        "| `source_catalog` | `source_id`; `source_code` UNIQUE | Sources traçables; `access_status` limité à ACTIVE, BLOCKED ou PLANNED; pas de remplacement des métadonnées.",
        "| `zones_geographiques` | `zone_id`; `zone_code` UNIQUE | Niveaux limités à COMMUNE, SOUS_PREFECTURE, DISTRICT; pas de création automatique de régions.",
        "| `population_territoriale` | `population_id`; UNIQUE (`zone_code`,`year_ref`) | Population entière non négative, liée à une zone connue.",
        "| `lieux_osm` | (`osm_id`,`osm_type`) | Catégories existantes: commerce_alimentaire, marche, pharmacie, banque, sante, education, transport, voirie_principale, voirie_autre, commerce_autre, service_autre, autre.",
        "| `equipements_publics` | `asset_id`; UNIQUE (`external_id`,`asset_type`,`source_id`) | Équipements géolocalisés; le portail fourni est un inventaire de jeux, pas un inventaire d'équipements.",
        "| `enquetes_terrain` | `observation_id`; `observation_code` UNIQUE | Observations de terrain; aucune enquête déduite des fichiers.",
        "| `mobilite_agregee` | `mobility_id`; UNIQUE (`zone_code`,`period_start`,`period_end`,`data_status`) | Valeurs non négatives; statuts OBSERVED_AGGREGATED ou SYNTHETIC.",
        "| `population_grille` | `grid_id` | Population modélisée WorldPop, sans clé naturelle persistante par cellule.",
        "| `batiments_overture` / `lieux_overture` | `building_id` / `place_id`; `overture_id` UNIQUE | Tables spécifiques à Overture, non réutilisées pour OSM GPKG.",
        "| `lignes_transport` / `arrets_transport` | (`feed_code`,`route_id`) / UNIQUE (`feed_code`,`stop_id`) | Structures GTFS, distinctes de statistiques agrégées.",
        "| `antennes_reseau` | `antenna_pk`; UNIQUE (`source_id`,`external_id`) | Antennes par source; aucune source correspondante dans les nouveaux CSV.",
        "| `indicateurs_externes` | `indicator_pk`; UNIQUE (`source_name`,`indicator`,`commune`,`year_ref`) | URL et année obligatoires, granularité commune; insuffisant pour les séries régionales/nationales et catégories multidimensionnelles livrées.",
        "| `etl_runs` / `quality_results` | `run_id` / `quality_id` | États de run et qualité limités par CHECK; le nouveau chargement ne réécrit pas les rapports historiques.",
        "",
        "Les catégories OSM ne sont pas une classification universelle de tous les secteurs. Les nouveaux domaines sont conservés dans le canal extensible `observations_complementaires` sans modifier les catégories ou CHECK existants.",
        "Il n'existe pas de référentiel global de secteurs dans le schéma principal: `source_type` et les domaines sont textuels; les seuls domaines fermés incluent `zone_level`, `access_status` et `data_status`. `lieux_osm.category` est NOT NULL mais sans CHECK SQL; les valeurs existantes sont contrôlées par `osm_category()`.",
        "",
        "Extension additive proposée: `observations_complementaires.record_key` est la clé primaire stable; `source_id` référence `source_catalog`; `domain`, `category`, `subcategory` restent ouverts; les champs `raw_json` et `dimensions_json` conservent les valeurs source et les détails de classification.",
        "",
        "## Résultat par fichier",
        "",
        f"- Fichiers inventoriés : {summary['root_files_reviewed']}.",
        f"- Lignes CSV (incluant les vues filtrées) : {summary['csv_source_rows']:,}.",
        f"- Doublons dans le lot CSV : {summary['duplicate_csv_rows_or_observations']:,}; lignes XLSX miroir : {summary['xlsx_mirror_rows']:,}.",
        f"- Lignes source rejetées : {summary['rejected_source_rows']:,}.",
        f"- Observations tabulaires {summary_label} : {summary['observation_records']:,}; fiches catalogue {summary_label} : {summary['portal_catalog_records']:,}.",
        f"- Détail des rejets : `{report['rejected_file']}`." if rejected_path else "- Aucun rejet de ligne.",
        (
            f"- PDF : {summary['pdf_observations_inserted']:,} observations insérées selon "
            "`data/processed/pdf_merge_report.md`."
            if summary["pdf_observations_inserted"] is not None
            else "- PDF : résultats détaillés dans `data/processed/pdf_merge_report.md` s'il a été généré."
        ),
        (
            f"- GeoPackage : {summary['geofabrik_features_inserted']:,} entités insérées selon "
            "`data/processed/geofabrik_merge_report.md`."
            if summary["geofabrik_features_inserted"] is not None
            else "- GeoPackage : résultats détaillés dans `data/processed/geofabrik_merge_report.md` s'il a été généré."
        ),
        "",
        "| Fichier | Lignes / entités | Doublons | Rejets | Nouvelles lignes | Table cible | Transformation / statut |",
        "|---|---:|---:|---:|---:|---|---|",
    ]
    for entry in report["files"]:
        lines.append(
            f"| `{entry['file']}` | {entry['total_rows']} | {entry['duplicates']} | {entry['rejected_rows']} | {entry['new_rows']} | "
            f"`{entry['table']}` | {entry['transformations']}"
            f"{'; rejets: ' + entry['rejection_details'] if entry.get('rejection_details') else ''} ({entry['status']}) |"
        )
    lines.extend([
        "",
        "## Classification proposée pour les nouvelles séries",
        "",
        "| Domaine additionnel (non imposé aux tables existantes) | Sources |",
        "|---|---|",
        "| `SOCIAL_SANTE_TRAVAIL` | Accidents du travail |",
        "| `ECONOMIE_FINANCES` | Budget de l'État |",
        "| `TELECOMMUNICATIONS` | Nombre d'abonnés et PEPT |",
        "| `CULTURE_TOURISME` | Fréquentation des musées |",
        "| `DEMOGRAPHIE_TERRITOIRE` | Population, superficie et densité régionales |",
        "| `ENERGIE` | Électrification rurale |",
        "| `PROGRAMMES_PUBLICS` | Résultats PSGouv |",
        "| `DEMOGRAPHIE` | Répartition urbain/rural du RGPH 2021 |",
        "",
        "Ces valeurs sont des domaines descriptifs ouverts, pas une migration des catégories OSM. Les lignes brutes et dimensions d'origine restent en JSON pour audit.",
        "",
        "## Contrôles et limites",
        "",
        "- Les fichiers de portail sont dédoublonnés par `Identifiant` sur l'ensemble du lot; les fichiers filtrés ne rechargent pas leurs jeux déjà présents.",
        "- Le classeur budget est traité comme miroir du CSV si ses lignes correspondent; le CSV est la source canonique.",
        "- `metadata_regions_*.csv` ne contient pas d'année de référence: `year_ref` reste NULL; la date dans le nom du fichier n'est pas assimilée à une année statistique.",
        "- La période PSGouv est conservée comme dimension (2023–juin 2024); les données ne sont pas injectées dans RGPH ni dans la population communale.",
        "- La population « ABIDJAN » de la table régionale ressemble au total RGPH déjà calculé pour le district; elle reste une mesure externe séparée, sans remplacement, et sa méthode/période doit être vérifiée.",
        "- Les identifiants/classes des sources, leur licence et les valeurs budgétaires/devise doivent être confirmés avant usage analytique ou commercial.",
        "- Les PDF retenus sont extraits par `src/load_pdf_supplements.py`; le GeoPackage est filtré par `src/load_geofabrik_abidjan.py` et chargé dans `osm_geofabrik_features`. Le PBF national et le XML OSM ne sont pas chargés; leurs traitements spécifiques restent à définir.",
        "- Les anciens rapports `quality_report.md` et `quality_report_extra.md` décrivent le contenu chargé avant cette fusion; ils ne sont pas réécrits par cette commande.",
        "",
        "## Rejouabilité",
        "",
        "1. Exécuter `python src\\merge_new_data.py` pour recalculer l'analyse sans toucher à PostgreSQL.",
        "2. Vérifier les lignes de ce rapport et les réserves de licence/période.",
        "3. Exécuter `python src\\merge_new_data.py --apply` pour appliquer le schéma additif et insérer les nouvelles clés.",
        "4. Rejouer `--apply` est sûr: `source_code` et `record_key` sont uniques et tous les conflits utilisent `DO NOTHING`.",
        "",
    ])
    REPORT_MD.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="insérer dans PostgreSQL les clés absentes (aucune mise à jour)")
    args = parser.parse_args()
    report = analyze(apply=args.apply)
    print(f"Rapport : {REPORT_MD}")
    if args.apply:
        print(f"Sources insérées : {report['inserted_sources']} ; observations insérées : {report['inserted_observations']}")
    else:
        print("Simulation terminée : aucune écriture PostgreSQL. Vérifier le rapport puis passer --apply.")


if __name__ == "__main__":
    main()
