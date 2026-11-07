"""Vérifie les observations PDF retenues et les utilitaires d'extraction spatiale."""
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import load_geofabrik_abidjan as geofabrik  # noqa: E402
import load_pdf_supplements as pdf  # noqa: E402


def test_curated_pdf_rows_have_unique_keys_and_explicit_provenance():
    records, sources, duplicates = pdf._read_candidates()

    assert len(records) == 54
    assert not duplicates
    assert len({record["record_key"] for record in records}) == 54
    assert set(sources) == {
        "les_transports_en_chiffres_2023_1.pdf",
        "les_transports_en_chiffres_1er_semestre_2024_version_finale.pdf",
        "Chiffres_Cles_CIV_2025.pdf",
        "Analyses_Thematiques_Tome2_Migration.pdf",
    }
    assert all(record["dimensions_json"] for record in records)


def test_geofabrik_boundary_bounds_are_read_from_wkt():
    assert geofabrik._wkt_bounds(
        "MULTIPOLYGON (((-4.2 5.2, -3.7 5.2, -3.7 5.6, -4.2 5.2)))"
    ) == (-4.2, 5.2, -3.7, 5.6)


def test_applied_pdf_report_keeps_reference_document_counts_as_na():
    with tempfile.TemporaryDirectory() as temporary_directory:
        report_json = Path(temporary_directory) / "report.json"
        report_md = Path(temporary_directory) / "report.md"
        with patch.object(pdf, "REPORT_JSON", report_json), patch.object(pdf, "REPORT_MD", report_md):
            pdf._write_report([], Counter(), True, Counter(), Counter())

        report = json.loads(report_json.read_text(encoding="utf-8"))
        references = [item for item in report["files"] if item["table"] == "Aucun chargement"]
        assert references
        assert all(item["duplicates_in_extract"] == "N/A" for item in references)
