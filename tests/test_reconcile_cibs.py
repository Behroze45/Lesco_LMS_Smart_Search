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
    assert result.released_in_consumer_favour == Decimal("0")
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
    assert result.released == Decimal("0")
    assert result.released_in_consumer_favour is None
    assert result.outstanding is None


def test_reconcile_amounts_reject_invalid_or_non_finite_values():
    with pytest.raises(ValueError, match="deferred_amount"):
        normalize_reconcile_amounts({"deferred_amount": "not-money"})
    with pytest.raises(ValueError, match="finite"):
        normalize_reconcile_amounts({"outstanding_deferred": "NaN"})


def _valid_row():
    return {
        "reference_no": "03113410199600",
        "customer_name": "KHURSHID BEGUM",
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
