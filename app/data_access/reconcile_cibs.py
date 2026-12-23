"""Verified Oracle query primitives for the LMS Reconcile Cases report."""

# isort: skip_file
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import text


CIBS_DEFERMENTS_TABLE = "TBL_CIBS_DEFERMENTS"
CIBS_WITHDRAWALS_TABLE = "TBL_CIBS_DEFER_WITHDRAWALS"
CIBS_USERS_TABLE = "TBL_CIBS_USERS"
CIBS_CUSTOMERS_TABLE = "TBL_CUSTOMERS"

RECONCILE_CASES_SQL = text("""
WITH grouped AS (
    SELECT d.CUST_ID,
           MAX(d.REFERENCE_NO) AS REFERENCE_NO,
           MAX(d.SUBDIV_CODE) AS SUBDIV_CODE,
           COUNT(*) AS ORDERS,
           SUM(CASE WHEN d.AUTHORITY_TYPE = 1 THEN 1 ELSE 0 END) AS COURT_ORDERS,
           MIN(d.DEFERRAL_DATE) AS FIRST_DATE,
           MAX(d.DEFERRAL_DATE) AS LAST_DATE,
           SUM(d.DEFERRED_AMOUNT) AS DEFERRED,
           SUM(NVL(d.RELEASED_AMOUNT, 0)) AS RELEASED,
           SUM(NVL(d.RELEASED_CONSUMER, 0)) AS RELEASED_CONSUMER,
           SUM(d.DEFERRED_AMOUNT - NVL(d.RELEASED_AMOUNT, 0)
               - NVL(d.RELEASED_CONSUMER, 0)) AS OUTSTANDING,
           MAX(d.DOC_ID) AS LAST_DOC_ID
    FROM LMS.TBL_CIBS_DEFERMENTS d
    WHERE (:authority_type IS NULL OR d.AUTHORITY_TYPE = :authority_type)
      AND (:circle IS NULL OR d.CIR_CODE = :circle)
      AND (:division IS NULL OR d.DIV_CODE = :division)
      AND (:sub_division IS NULL OR d.SUBDIV_CODE = :sub_division)
      AND (:authority_subtype IS NULL OR d.AUTHORITY_SUBTYPE = :authority_subtype)
      AND (:reference_no IS NULL OR TRIM(d.REFERENCE_NO) = TRIM(:reference_no))
      AND (:date_from IS NULL OR d.DEFERRAL_DATE >= :date_from)
      AND (:date_to IS NULL OR d.DEFERRAL_DATE < :date_to_exclusive)
      AND NOT EXISTS (
          SELECT 1 FROM LMS."Cases" c WHERE c."CustomerId" = d.CUST_ID
      )
      AND NOT EXISTS (
          SELECT 1 FROM LMS."Cases" c
          WHERE TRIM(c."ReferenceNo") = TRIM(d.REFERENCE_NO)
      )
    GROUP BY d.CUST_ID
    HAVING SUM(d.DEFERRED_AMOUNT - NVL(d.RELEASED_AMOUNT, 0)
               - NVL(d.RELEASED_CONSUMER, 0)) > 0
       AND (:minimum_deferred IS NULL OR SUM(d.DEFERRED_AMOUNT) >= :minimum_deferred)
)
SELECT g.CUST_ID AS customer_id,
       g.REFERENCE_NO AS reference_no,
       p.CUST_NAME AS customer_name,
       TRIM(p.CUST_ADDRESS1 || ' ' || p.CUST_ADDRESS2) AS address,
       h.CIR_NAME AS circle,
       h.DIV_NAME AS division,
       h.SUBDIV_NAME AS sub_division,
       g.ORDERS AS orders,
       g.COURT_ORDERS AS court_orders,
       g.FIRST_DATE AS first_deferral_date,
       g.LAST_DATE AS last_deferral_date,
       g.DEFERRED AS deferred_amount,
       g.RELEASED AS released_amount,
       g.RELEASED_CONSUMER AS released_in_consumer_favour,
       g.OUTSTANDING AS outstanding_deferred,
       l.AUTHORITY_TYPE AS last_authority_type,
       NVL(md.MDCO_NAME, l.AUTHORITY_NAME) AS last_authority,
       l.AUTHORITY_NAME AS last_authority_name,
       u.NAME AS last_ro_name,
       CASE l.AUTHORITY_TYPE WHEN 1 THEN 'Court'
            WHEN 2 THEN 'Department' ELSE TO_CHAR(l.AUTHORITY_TYPE) END
            AS last_authority_type_name
FROM grouped g
JOIN LMS.TBL_CIBS_DEFERMENTS l ON l.DOC_ID = g.LAST_DOC_ID
LEFT JOIN MIS.TBL_MD_DEPTCOURTORDER md
       ON md.MDCO_AUTHORITYTYPE = l.AUTHORITY_TYPE
      AND md.MDCO_AUTHORITYSUBTYPE = l.AUTHORITY_SUBTYPE
LEFT JOIN LMS.TBL_CIBS_USERS u ON u.USER_ID = l.RO_USER_ID
LEFT JOIN LMS.TBL_SUBDIV_HIERARCHY h ON h.SUBDIV_CODE = g.SUBDIV_CODE
LEFT JOIN LESCOPROD.TBL_CUSTOMERPROFILE p ON p.CUST_ID = g.CUST_ID
ORDER BY
    CASE WHEN :sort_by = 'outstanding' THEN g.OUTSTANDING END DESC,
    CASE WHEN :sort_by = 'deferred' THEN g.DEFERRED END DESC,
    CASE WHEN :sort_by = 'latest' THEN g.LAST_DATE END DESC,
    CASE WHEN :sort_by = 'oldest' THEN g.FIRST_DATE END ASC,
    CASE WHEN :sort_by = 'reference' THEN g.REFERENCE_NO END ASC,
    g.OUTSTANDING DESC, g.CUST_ID
OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
""")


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
    """Normalize source amounts without converting missing values to zero."""
    return ReconcileAmounts(
        deferred=_decimal_or_none(row.get("deferred_amount"), "deferred_amount"),
        released=_decimal_or_none(row.get("released_amount"), "released_amount"),
        released_in_consumer_favour=_decimal_or_none(
            row.get("released_in_consumer_favour"), "released_in_consumer_favour"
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
        raise TypeError("CIBS Reconcile Cases response has an invalid page shape.")
    if pagination.get("current_page") != expected_page:
        raise ValueError("CIBS Reconcile Cases returned an unexpected page number.")
    if pagination.get("per_page") != expected_per_page:
        raise ValueError("CIBS Reconcile Cases returned an unexpected page size.")
    required = {
        "reference_no", "customer_name", "circle", "division", "sub_division",
        "orders", "court_orders", "first_deferral_date", "last_deferral_date",
        "deferred_amount", "released_amount", "released_in_consumer_favour",
        "outstanding_deferred", "last_authority_type", "last_authority",
        "last_authority_name", "last_ro_name", "last_authority_type_name",
    }
    for index, row in enumerate(data):
        if not isinstance(row, dict) or not required.issubset(row):
            raise ValueError(
                f"CIBS Reconcile Cases row {index} is missing required source fields."
            )
        normalize_reconcile_amounts(row)
    return data
