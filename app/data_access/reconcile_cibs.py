"""CIBS source primitives for the LMS Reconcile Cases report.

This module deliberately separates source-row aggregation from report population
eligibility. The exact LMS population predicate is not yet established; callers
must supply it explicitly rather than silently assuming a DOC_TYPE/AUTHORITY_TYPE.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any


CIBS_DEFERMENTS_TABLE = "TBL_CIBS_DEFERMENTS"
CIBS_WITHDRAWALS_TABLE = "TBL_CIBS_DEFER_WITHDRAWALS"
CIBS_USERS_TABLE = "TBL_CIBS_USERS"
CIBS_CUSTOMERS_TABLE = "TBL_CUSTOMERS"


@dataclass(frozen=True, slots=True)
class ReconcileAmounts:
    """Nullable monetary values as returned by the CIBS report source."""

    deferred: Decimal | None
    released: Decimal | None
    released_in_consumer_favour: Decimal | None
    outstanding: Decimal | None


def _decimal_or_none(value: Any, field: str) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field} must be a decimal value or NULL.") from exc
    if not result.is_finite():
        raise ValueError(f"{field} must be finite.")
    return result


def normalize_reconcile_amounts(row: dict[str, Any]) -> ReconcileAmounts:
    """Normalize source amounts without converting missing values to zero.

    In particular, this does not calculate outstanding from released totals:
    CIBS release-direction semantics must be supplied by the verified source.
    """
    return ReconcileAmounts(
        deferred=_decimal_or_none(row.get("deferred_amount"), "deferred_amount"),
        released=_decimal_or_none(row.get("released_amount"), "released_amount"),
        released_in_consumer_favour=_decimal_or_none(
            row.get("released_in_consumer_favour"),
            "released_in_consumer_favour",
        ),
        outstanding=_decimal_or_none(
            row.get("outstanding_deferred"), "outstanding_deferred"
        ),
    )


def validate_reconcile_page(
    payload: dict[str, Any], *, expected_page: int, expected_per_page: int
) -> list[dict[str, Any]]:
    """Validate the stable shape of a paginated Reconcile Cases response."""
    if payload.get("success") is not True:
        raise ValueError("CIBS Reconcile Cases source did not return success=true.")
    data = payload.get("data")
    pagination = payload.get("pagination")
    if not isinstance(data, list) or not isinstance(pagination, dict):
        raise ValueError("CIBS Reconcile Cases response has an invalid page shape.")
    if pagination.get("current_page") != expected_page:
        raise ValueError("CIBS Reconcile Cases returned an unexpected page number.")
    if pagination.get("per_page") != expected_per_page:
        raise ValueError("CIBS Reconcile Cases returned an unexpected page size.")
    required = {
        "reference_no",
        "customer_name",
        "circle",
        "division",
        "sub_division",
        "orders",
        "court_orders",
        "first_deferral_date",
        "last_deferral_date",
        "deferred_amount",
        "released_amount",
        "released_in_consumer_favour",
        "outstanding_deferred",
        "last_authority_type",
        "last_authority",
        "last_authority_name",
        "last_ro_name",
        "last_authority_type_name",
    }
    for index, row in enumerate(data):
        if not isinstance(row, dict) or not required.issubset(row):
            raise ValueError(
                f"CIBS Reconcile Cases row {index} is missing required source fields."
            )
        normalize_reconcile_amounts(row)
    return data
