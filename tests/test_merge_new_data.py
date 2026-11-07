"""Tests unitaires des transformations du lot de fusion (sans accès PostgreSQL)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import merge_new_data as merge  # noqa: E402


def test_number_parses_french_decimal_and_thousands():
    assert merge._number("9 093,6") == 9093.6
    assert merge._number("11,694.4") == 11694.4
    assert merge._number("33,2 %") == 33.2
    assert merge._number("") is None


def test_budget_uses_year_and_keeps_currency_uncertain():
    rule = merge.RULES[merge.norm_name(
        "Evolution du Budget de l'Etat de Côte d'Ivoire entre 2000 et 2023 (milliard)"
    )]
    rows = merge._observations(rule, {"INDICATEUR": "2023", "Budget de l'Etat milliards": "11694.4"})
    assert len(rows) == 1
    assert rows[0]["year_ref"] == 2023
    assert rows[0]["value"] == 11694.4
    assert rows[0]["unit"] == "milliards (devise à confirmer)"


def test_region_metadata_does_not_infer_reference_year():
    rule = merge.RULES[merge.norm_name("metadata_regions_20261104203030")]
    rows = merge._observations(rule, {
        "NOM": "ABIDJAN",
        "POPULATION (Hbt)": "6321017.1",
        "SUPERFICIE (Km²)": "2152.7",
        "DENSITE (Hbt/Km²)": "2936.32",
    })
    assert len(rows) == 3
    assert {row["year_ref"] for row in rows} == {None}
    assert {row["geography_level"] for row in rows} == {"REGION"}
    assert {row["geography_name"] for row in rows} == {"ABIDJAN"}


def test_blank_optional_subscriber_series_is_not_invented():
    rule = merge.RULES[merge.norm_name("Evolution_Nombre_Abonnes_1960_2023")]
    rows = merge._observations(rule, {
        "Année": "1960",
        "Nombre d'abonnés total": "13592",
        "Nombre d'abonnés PEPT": None,
    })
    assert len(rows) == 1
    assert rows[0]["indicator"] == "abonnés total"
    assert rows[0]["category"] == "total"


def test_identical_source_observation_has_stable_record_key():
    rule = merge.RULES[merge.norm_name("Accidents-du-travail")]
    row = {
        "Année": "2002",
        "Catégorie": "Secteur d'activité",
        "Sous-catégorie": "Activités maritimes",
        "Nombre d'accidents au travail": "159",
    }
    first = merge._observations(rule, row)[0]
    second = merge._observations(rule, dict(row))[0]
    assert first["record_key"] == second["record_key"]


def test_portal_catalog_rejects_malformed_csv_rows():
    try:
        merge._portal_dataset(
            {"Identifiant": "broken-row", "__malformed_extra_fields__": ["extra"]},
            "portal.csv",
        )
    except ValueError as exc:
        assert "colonnes excédentaires" in str(exc)
    else:
        raise AssertionError("Une ligne CSV mal formée ne doit pas devenir une fiche source.")
