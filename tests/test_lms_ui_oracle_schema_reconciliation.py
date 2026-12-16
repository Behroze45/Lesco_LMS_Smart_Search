import pytest

from scripts.reconcile_lms_ui_oracle_schema import (
    _load_schema_catalog,
    _reconcile_mapping_rows,
    _unreferenced_columns,
)


def _payload():
    return {
        "schema_owner": "LMS",
        "business_rows_selected": False,
        "schema_modified": False,
        "table_count": 1,
        "column_count": 2,
        "tables": [
            {
                "table_name": "Cases",
                "columns": [
                    {
                        "column_name": "CaseNo",
                        "data_type": "VARCHAR2",
                        "nullable": "Y",
                    },
                    {
                        "column_name": "CaseId",
                        "data_type": "NUMBER",
                        "nullable": "N",
                    },
                ],
            }
        ],
    }


def test_load_schema_catalog_requires_metadata_only_safety_flags():
    catalog = _load_schema_catalog(_payload())
    assert catalog["Cases"]["CaseNo"]["data_type"] == "VARCHAR2"

    payload = _payload()
    payload["business_rows_selected"] = True
    with pytest.raises(ValueError, match="business_rows_selected=false"):
        _load_schema_catalog(payload)


def test_reconcile_mapping_rows_checks_exact_case_table_and_column_names():
    catalog = _load_schema_catalog(_payload())
    rows = [
        {"oracle_table_candidate": "Cases", "oracle_column_candidate": "CaseNo"},
        {"oracle_table_candidate": "cases", "oracle_column_candidate": "CaseNo"},
        {"oracle_table_candidate": "Cases", "oracle_column_candidate": "CASE_NO"},
        {"oracle_table_candidate": "Cases", "oracle_column_candidate": ""},
        {"oracle_table_candidate": "", "oracle_column_candidate": ""},
    ]

    result = _reconcile_mapping_rows(rows, catalog)
    assert result[0]["schema_candidate_validation"] == (
        "column_exists_metadata_only_semantics_not_approved"
    )
    assert result[0]["schema_actual_data_type"] == "VARCHAR2"
    assert result[1]["schema_candidate_validation"] == "table_not_found_exact_case"
    assert result[2]["schema_candidate_validation"] == "column_not_found_exact_case"
    assert result[3]["schema_candidate_validation"] == (
        "incomplete_table_or_column_candidate"
    )
    assert result[4]["schema_candidate_validation"] == (
        "no_physical_candidate_supplied"
    )


def test_unreferenced_columns_are_reported_without_claiming_they_are_unused():
    catalog = _load_schema_catalog(_payload())
    rows = [
        {"oracle_table_candidate": "Cases", "oracle_column_candidate": "CaseNo"}
    ]

    result = _unreferenced_columns(catalog, rows)
    assert result == [
        {
            "table_name": "Cases",
            "column_name": "CaseId",
            "data_type": "NUMBER",
            "nullable": "N",
            "review_status": "not_referenced_by_current_ui_candidate_map",
        }
    ]


def test_catalog_rejects_declared_count_mismatch():
    payload = _payload()
    payload["column_count"] = 3
    with pytest.raises(ValueError, match="column_count does not match"):
        _load_schema_catalog(payload)
