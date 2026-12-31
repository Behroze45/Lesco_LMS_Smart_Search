from decimal import Decimal

import pytest

from app.data_access.reconcile_cibs import (
    normalize_reconcile_amounts,
    validate_reconcile_page,
)


def test_reconcile_amounts_preserve_nulls_and_decimal_precision():
    result = normalize_reconcile_amounts(
        {
            "deferred_amount": "970177028.03",
            "released_amount": "702886433.81",
            "released_in_consumer_favour": "0",
            "outstanding_deferred": "267290594.22",
        }
    )
    assert result.deferred == Decimal("970177028.03")
    assert result.released == Decimal("702886433.81")
    assert result.released_in_consumer_favour == Decimal(0)
    assert result.outstanding == Decimal("267290594.22")


def test_reconcile_amounts_do_not_coerce_null_to_zero():
    result = normalize_reconcile_amounts(
        {
            "deferred_amount": None,
            "released_amount": "0",
            "released_in_consumer_favour": None,
            "outstanding_deferred": None,
        }
    )
    assert result.deferred is None
    assert result.released == Decimal(0)
    assert result.released_in_consumer_favour is None
    assert result.outstanding is None


def test_reconcile_amounts_reject_invalid_or_non_finite_values():
    with pytest.raises(ValueError, match="deferred_amount"):
        normalize_reconcile_amounts({"deferred_amount": "not-money"})
    with pytest.raises(ValueError, match="finite"):
        normalize_reconcile_amounts({"outstanding_deferred": "NaN"})


def _valid_row():
    return {
        "customer_id": 1067683,
        "reference_no": "03113410199600",
        "customer_name": "KHURSHID BEGUM",
        "address": None,
        "circle": None,
        "division": None,
        "sub_division": None,
        "orders": 1,
        "court_orders": 1,
        "first_deferral_date": None,
        "last_deferral_date": None,
        "deferred_amount": None,
        "released_amount": "0",
        "released_in_consumer_favour": None,
        "outstanding_deferred": None,
        "last_authority_type": "1",
        "last_authority": None,
        "last_authority_name": None,
        "last_ro_name": None,
        "last_authority_type_name": "Court",
    }


def test_reconcile_page_validates_pagination_and_keeps_null_financial_row():
    payload = {
        "success": True,
        "data": [_valid_row()],
        "pagination": {"current_page": 1, "per_page": 25},
    }
    rows = validate_reconcile_page(
        payload, expected_page=1, expected_per_page=25
    )
    assert len(rows) == 1
    assert rows[0]["deferred_amount"] is None


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"success": False}, "success=true"),
        (
            {
                "success": True,
                "data": [],
                "pagination": {"current_page": 2, "per_page": 25},
            },
            "unexpected page number",
        ),
        (
            {
                "success": True,
                "data": [],
                "pagination": {"current_page": 1, "per_page": 50},
            },
            "unexpected page size",
        ),
    ],
)
def test_reconcile_page_rejects_invalid_response_contract(payload, message):
    with pytest.raises(ValueError, match=message):
        validate_reconcile_page(
            payload, expected_page=1, expected_per_page=25
        )


def test_reconcile_page_requires_customer_id_returned_by_source_query():
    row = _valid_row()
    row.pop("customer_id")
    payload = {
        "success": True,
        "data": [row],
        "pagination": {"current_page": 1, "per_page": 25},
    }
    with pytest.raises(ValueError, match="missing required source fields"):
        validate_reconcile_page(
            payload, expected_page=1, expected_per_page=25
        )


def test_reconcile_page_rejects_missing_source_columns():
    payload = {
        "success": True,
        "data": [{"reference_no": "03113410199600"}],
        "pagination": {"current_page": 1, "per_page": 25},
    }
    with pytest.raises(ValueError, match="missing required source fields"):
        validate_reconcile_page(
            payload, expected_page=1, expected_per_page=25
        )


def test_reconcile_sql_uses_verified_lms_exclusion_and_cibs_aggregation():
    from app.data_access.reconcile_cibs import RECONCILE_CASES_SQL

    sql = str(RECONCILE_CASES_SQL)
    assert 'c."CustomerId" = d.CUST_ID' in sql
    assert 'TRIM(c."ReferenceNo") = TRIM(d.REFERENCE_NO)' in sql
    assert "GROUP BY d.CUST_ID" in sql
    assert "MAX(d.DOC_ID) AS LAST_DOC_ID" in sql
    assert "SUM(NVL(d.RELEASED_CONSUMER, 0))" in sql
    assert "OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY" in sql
    assert "MIS.TBL_MD_DEPTCOURTORDER" in sql
    assert "LESCOPROD.TBL_CUSTOMERPROFILE" in sql



def test_reconcile_query_parts_parameterize_text_numeric_and_date_filters():
    from types import SimpleNamespace

    from app.data_access.reconcile_cibs import build_reconcile_query_parts

    filters = [
        SimpleNamespace(entity="case", field="cibs_customer_id", operator="equals", value=1067683),
        SimpleNamespace(entity="case", field="cibs_customer_name", operator="contains", value="KHURSHID"),
        SimpleNamespace(entity="case", field="cibs_outstanding_deferred", operator="greater_than", value=1000),
        SimpleNamespace(entity="case", field="cibs_last_deferral_date", operator="greater_or_equal", value="2025-01-01"),
    ]
    where_sql, params, order_sql = build_reconcile_query_parts(
        filters, (), [SimpleNamespace(entity="case", field="cibs_deferred_amount", direction="desc")]
    )
    assert "g.CUST_ID = :reconcile_filter_1" in where_sql
    assert "UPPER(p.CUST_NAME) LIKE UPPER(:reconcile_filter_2)" in where_sql
    assert "g.OUTSTANDING > :reconcile_filter_3" in where_sql
    assert "g.LAST_DATE >= :reconcile_filter_4" in where_sql
    assert params["reconcile_filter_1"] == 1067683
    assert params["reconcile_filter_2"] == "%KHURSHID%"
    assert str(params["reconcile_filter_4"]) == "2025-01-01"
    assert order_sql.startswith("g.DEFERRED DESC")


def test_reconcile_query_parts_support_or_null_and_in_filters():
    from types import SimpleNamespace

    from app.data_access.reconcile_cibs import build_reconcile_query_parts

    any_of = [
        SimpleNamespace(entity="case", field="cibs_circle", operator="equals", value="Lahore"),
        SimpleNamespace(entity="case", field="cibs_division", operator="equals", value="Central"),
    ]
    filters = [
        SimpleNamespace(entity="case", field="cibs_last_ro_name", operator="is_not_empty", value=None),
        SimpleNamespace(entity="case", field="cibs_customer_id", operator="in", value=[10, 20]),
    ]
    where_sql, params, _ = build_reconcile_query_parts(filters, any_of)
    assert "TRIM(u.NAME) IS NOT NULL" in where_sql
    assert "g.CUST_ID IN (:reconcile_filter_1, :reconcile_filter_2)" in where_sql
    assert "(h.CIR_NAME = :reconcile_filter_3 OR h.DIV_NAME = :reconcile_filter_4)" in where_sql
    assert len(params) == 4


def test_oracle_registry_exposes_cibs_fields_as_filter_only():
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    entity = ORACLE_SCHEMA_REGISTRY.get_entity("case")
    assert entity.fields["cibs_customer_id"].filterable
    assert entity.fields["cibs_customer_id"].sortable
    assert not entity.fields["cibs_customer_id"].displayable


def test_reconcile_in_filters_bind_dates_and_numbers_as_typed_values():
    from datetime import date
    from types import SimpleNamespace

    from app.data_access.reconcile_cibs import build_reconcile_query_parts

    filters = [
        SimpleNamespace(
            entity="case", field="cibs_first_deferral_date",
            operator="in", value=["2025-01-01", "2025-02-01"],
        ),
        SimpleNamespace(
            entity="case", field="cibs_outstanding_deferred",
            operator="in", value=[1000, "2500.50"],
        ),
    ]
    where_sql, params, _ = build_reconcile_query_parts(filters)

    assert "g.FIRST_DATE IN" in where_sql
    assert "g.OUTSTANDING IN" in where_sql
    assert params["reconcile_filter_1"] == date(2025, 1, 1)
    assert params["reconcile_filter_2"] == date(2025, 2, 1)
    assert params["reconcile_filter_3"] == Decimal(1000)
    assert params["reconcile_filter_4"] == Decimal("2500.50")


@pytest.mark.parametrize(
    ("field", "values", "message"),
    [
        ("cibs_first_deferral_date", ["01/01/2025"], "YYYY-MM-DD"),
        ("cibs_outstanding_deferred", ["NaN"], "finite"),
        ("cibs_customer_name", [123], "text values must be strings"),
    ],
)
def test_reconcile_in_filters_reject_invalid_typed_values(field, values, message):
    from types import SimpleNamespace

    from app.data_access.reconcile_cibs import build_reconcile_query_parts

    condition = SimpleNamespace(
        entity="case", field=field, operator="in", value=values
    )
    with pytest.raises(ValueError, match=message):
        build_reconcile_query_parts([condition])


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("cibs_first_deferral_date", "31/12/2025", "YYYY-MM-DD"),
        ("cibs_outstanding_deferred", "Infinity", "finite"),
        ("cibs_customer_name", 123, "string values"),
    ],
)
def test_reconcile_scalar_filters_reject_invalid_typed_values(
    field, value, message
):
    from types import SimpleNamespace

    from app.data_access.reconcile_cibs import build_reconcile_query_parts

    condition = SimpleNamespace(
        entity="case", field=field, operator="equals", value=value
    )
    with pytest.raises(ValueError, match=message):
        build_reconcile_query_parts([condition])


def test_reconcile_scalar_filters_bind_dates_and_numbers_with_explicit_types():
    from datetime import date
    from types import SimpleNamespace

    from app.data_access.reconcile_cibs import build_reconcile_query_parts

    filters = [
        SimpleNamespace(
            entity="case", field="cibs_first_deferral_date",
            operator="greater_or_equal", value="2025-01-01",
        ),
        SimpleNamespace(
            entity="case", field="cibs_outstanding_deferred",
            operator="greater_than", value="1000.25",
        ),
    ]
    where_sql, params, _ = build_reconcile_query_parts(filters)

    assert "g.FIRST_DATE >= " in where_sql
    assert "g.OUTSTANDING > " in where_sql
    assert params["reconcile_filter_1"] == date(2025, 1, 1)
    assert params["reconcile_filter_2"] == Decimal("1000.25")


@pytest.mark.parametrize(
    ("field", "operator", "value", "message"),
    [
        ("cibs_customer_id", "in", list(range(101)), "at most 100 values"),
        ("cibs_customer_name", "contains", "x" * 501, "500 characters"),
        ("cibs_customer_name", "equals", "x" * 501, "500 characters"),
    ],
)
def test_reconcile_query_parts_reject_oversized_filter_values(
    field, operator, value, message
):
    from types import SimpleNamespace

    from app.data_access.reconcile_cibs import build_reconcile_query_parts

    condition = SimpleNamespace(
        entity="case", field=field, operator=operator, value=value
    )
    with pytest.raises(ValueError, match=message):
        build_reconcile_query_parts([condition])


def test_reconcile_aggregate_query_reuses_unpaged_report_row_selection():
    from app.data_access.reconcile_cibs import build_reconcile_aggregate_sql

    sql = str(build_reconcile_aggregate_sql())
    assert "MAX(d.REFERENCE_NO) KEEP (DENSE_RANK LAST ORDER BY d.DOC_ID)" in sql
    assert "MAX(d.SUBDIV_CODE) KEEP (DENSE_RANK LAST ORDER BY d.DOC_ID)" in sql
    assert "COUNT(*) AS consumer_count" in sql
    assert "SUM(g.DEFERRED) AS deferred_total" in sql
    assert "SUM(g.OUTSTANDING) AS outstanding_total" in sql
    assert 'c."CustomerId" = d.CUST_ID' in sql
    assert 'TRIM(c."ReferenceNo") = TRIM(d.REFERENCE_NO)' in sql
    assert "HAVING SUM(d.DEFERRED_AMOUNT" in sql
    assert "OFFSET :offset" not in sql
    assert "FROM grouped g" in sql
    assert "/*__RECONCILE_FILTERS__*/" not in sql


def test_reconcile_in_text_filters_enforce_text_length_limit():
    from types import SimpleNamespace

    from app.data_access.reconcile_cibs import build_reconcile_query_parts

    condition = SimpleNamespace(
        entity="case",
        field="cibs_customer_name",
        operator="in",
        value=["valid", "x" * 501],
    )
    with pytest.raises(ValueError, match="500 characters"):
        build_reconcile_query_parts([condition])


def test_reconcile_aggregate_query_uses_cardinality_safe_lookup_ctes():
    from app.data_access.reconcile_cibs import build_reconcile_aggregate_sql

    sql = str(build_reconcile_aggregate_sql())
    for lookup in (
        "md_lookup AS",
        "user_lookup AS",
        "subdivision_lookup AS",
        "customer_lookup AS",
    ):
        assert lookup in sql
    assert sql.count("HAVING COUNT(*) = 1") == 4
    for join in (
        "JOIN LMS.TBL_CIBS_DEFERMENTS l",
        "LEFT JOIN md_lookup md",
        "LEFT JOIN user_lookup u",
        "LEFT JOIN subdivision_lookup h",
        "LEFT JOIN customer_lookup p",
    ):
        assert join in sql
    assert "LEFT JOIN MIS.TBL_MD_DEPTCOURTORDER" not in sql
    assert "LEFT JOIN LMS.TBL_CIBS_USERS" not in sql
    assert "LEFT JOIN LMS.TBL_SUBDIV_HIERARCHY" not in sql
    assert "LEFT JOIN LESCOPROD.TBL_CUSTOMERPROFILE" not in sql
    assert "OFFSET :offset" not in sql
    assert "FETCH NEXT :limit" not in sql


def test_every_reconcile_sql_field_is_registered_for_filtering_and_sorting():
    from app.data_access.reconcile_cibs import _RECONCILE_FILTER_FIELDS
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    case = ORACLE_SCHEMA_REGISTRY.get_entity("case")
    for field_name in _RECONCILE_FILTER_FIELDS:
        assert field_name in case.fields
        assert case.fields[field_name].filterable
        assert case.fields[field_name].sortable


def test_reconcile_page_rejects_duplicate_customer_source_identity():
    payload = {
        "success": True,
        "data": [_valid_row(), _valid_row()],
        "pagination": {"current_page": 1, "per_page": 25},
    }
    with pytest.raises(ValueError, match="duplicate customer source identities"):
        validate_reconcile_page(payload, expected_page=1, expected_per_page=25)


@pytest.mark.parametrize("customer_id", [None, ""])
def test_reconcile_page_rejects_missing_customer_source_identity(customer_id):
    row = _valid_row()
    row["customer_id"] = customer_id
    payload = {
        "success": True,
        "data": [row],
        "pagination": {"current_page": 1, "per_page": 25},
    }
    with pytest.raises(ValueError, match="no customer source identity"):
        validate_reconcile_page(payload, expected_page=1, expected_per_page=25)


def test_reconcile_page_rejects_more_rows_than_requested_page_size():
    payload = {
        "success": True,
        "data": [_valid_row(), _valid_row()],
        "pagination": {"current_page": 1, "per_page": 1},
    }
    payload["data"][1]["customer_id"] = 1067684
    with pytest.raises(ValueError, match="more rows than the requested page size"):
        validate_reconcile_page(payload, expected_page=1, expected_per_page=1)


def test_reconcile_page_rejects_row_missing_captured_address_field():
    row = _valid_row()
    del row["address"]
    payload = {
        "success": True,
        "data": [row],
        "pagination": {"current_page": 1, "per_page": 25},
    }
    with pytest.raises(ValueError, match="missing required source fields"):
        validate_reconcile_page(
            payload, expected_page=1, expected_per_page=25
        )



def test_every_reconcile_virtual_field_builds_bound_filter_and_sort_sql():
    from datetime import date
    from types import SimpleNamespace

    from app.data_access.reconcile_cibs import (
        _RECONCILE_FILTER_FIELDS,
        build_reconcile_query_parts,
    )

    for field_name, (expression, data_type) in _RECONCILE_FILTER_FIELDS.items():
        if data_type == "numeric":
            value = 123
            expected = Decimal("123")
        elif data_type == "date":
            value = "2025-12-31"
            expected = date(2025, 12, 31)
        else:
            value = "SAFE_BOUND_VALUE"
            expected = value

        condition = SimpleNamespace(
            entity="case", field=field_name, operator="equals", value=value
        )
        where_sql, params, _ = build_reconcile_query_parts([condition])
        assert expression in where_sql
        assert len(params) == 1
        assert next(iter(params.values())) == expected
        if isinstance(value, str):
            assert value not in where_sql

        sort = SimpleNamespace(
            entity="case", field=field_name, direction="asc"
        )
        _, _, order_sql = build_reconcile_query_parts(sort_by=[sort])
        assert f"{expression} ASC" in order_sql
