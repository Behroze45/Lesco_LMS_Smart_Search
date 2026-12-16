from types import SimpleNamespace

import pytest

from scripts.audit_oracle_field_coverage import (
    build_audit_rows,
    load_catalog,
)


def _payload():
    return {
        "schema_owner": "LMS",
        "business_rows_selected": False,
        "schema_modified": False,
        "table_count": 2,
        "column_count": 5,
        "tables": [
            {
                "table_name": "Cases",
                "columns": [
                    {"column_name": "CaseNo", "data_type": "VARCHAR2", "nullable": "Y"},
                    {"column_name": "CaseId", "data_type": "NUMBER", "nullable": "N"},
                    {"column_name": "SecretNote", "data_type": "VARCHAR2", "nullable": "Y"},
                ],
            },
            {
                "table_name": "USERS",
                "columns": [
                    {"column_name": "ID", "data_type": "NUMBER", "nullable": "N"},
                    {"column_name": "PASSWORD", "data_type": "VARCHAR2", "nullable": "Y"},
                ],
            },
        ],
    }


def test_audit_classifies_every_physical_column_without_auto_exposure():
    catalog = load_catalog(_payload())
    entity = SimpleNamespace(
        table="Cases",
        key_columns=("CaseId",),
        fields={
            "case_number": SimpleNamespace(
                column="CaseNo", displayable=True, filterable=True
            ),
        },
    )
    rows = build_audit_rows(
        catalog,
        entities={"case": entity},
        schema_owner="LMS",
    )
    by_column = {(row["table_name"], row["column_name"]): row for row in rows}

    assert len(rows) == 5
    assert by_column[("Cases", "CaseNo")]["coverage_status"] == "mapped_allowlisted"
    assert by_column[("Cases", "CaseId")]["coverage_status"] == "internal_key_only"
    assert (
        by_column[("Cases", "SecretNote")]["coverage_status"]
        == "unmapped_column_review_required"
    )
    assert by_column[("USERS", "PASSWORD")]["coverage_status"] == "table_not_in_registry"
    assert by_column[("USERS", "PASSWORD")]["exposure"] == "not_exposed"


def test_catalog_rejects_unsafe_or_inconsistent_exports():
    payload = _payload()
    payload["business_rows_selected"] = True
    with pytest.raises(ValueError, match="business_rows_selected=false"):
        load_catalog(payload)

    payload = _payload()
    payload["column_count"] = 99
    with pytest.raises(ValueError, match="column_count"):
        load_catalog(payload)


def test_audit_marks_non_displayable_filter_fields_as_filter_only():
    catalog = load_catalog(_payload())
    entity = SimpleNamespace(
        table="Cases",
        key_columns=(),
        fields={
            "case_id": SimpleNamespace(
                column="CaseId", displayable=False, filterable=True
            ),
        },
    )
    rows = build_audit_rows(catalog, entities={"case": entity})
    row = next(item for item in rows if item["column_name"] == "CaseId")
    assert row["coverage_status"] == "mapped_restricted_projection"
    assert row["exposure"] == "filter_only"
