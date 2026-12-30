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
MAX_RECONCILE_IN_VALUES = 100
MAX_RECONCILE_TEXT_LENGTH = 500

RECONCILE_CASES_SQL = text("""
WITH md_lookup AS (
    SELECT MDCO_AUTHORITYTYPE, MDCO_AUTHORITYSUBTYPE, MAX(MDCO_NAME) AS MDCO_NAME
    FROM MIS.TBL_MD_DEPTCOURTORDER
    GROUP BY MDCO_AUTHORITYTYPE, MDCO_AUTHORITYSUBTYPE
    HAVING COUNT(*) = 1
),
user_lookup AS (
    SELECT USER_ID, MAX(NAME) AS NAME
    FROM LMS.TBL_CIBS_USERS
    GROUP BY USER_ID
    HAVING COUNT(*) = 1
),
subdivision_lookup AS (
    SELECT SUBDIV_CODE, MAX(CIR_NAME) AS CIR_NAME,
           MAX(DIV_NAME) AS DIV_NAME, MAX(SUBDIV_NAME) AS SUBDIV_NAME
    FROM LMS.TBL_SUBDIV_HIERARCHY
    GROUP BY SUBDIV_CODE
    HAVING COUNT(*) = 1
),
customer_lookup AS (
    SELECT CUST_ID, MAX(CUST_NAME) AS CUST_NAME,
           MAX(CUST_ADDRESS1) AS CUST_ADDRESS1,
           MAX(CUST_ADDRESS2) AS CUST_ADDRESS2
    FROM LESCOPROD.TBL_CUSTOMERPROFILE
    GROUP BY CUST_ID
    HAVING COUNT(*) = 1
),
grouped AS (
    SELECT d.CUST_ID,
           MAX(d.REFERENCE_NO) KEEP (DENSE_RANK LAST ORDER BY d.DOC_ID) AS REFERENCE_NO,
           MAX(d.SUBDIV_CODE) KEEP (DENSE_RANK LAST ORDER BY d.DOC_ID) AS SUBDIV_CODE,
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
LEFT JOIN md_lookup md
       ON md.MDCO_AUTHORITYTYPE = l.AUTHORITY_TYPE
      AND md.MDCO_AUTHORITYSUBTYPE = l.AUTHORITY_SUBTYPE
LEFT JOIN user_lookup u ON u.USER_ID = l.RO_USER_ID
LEFT JOIN subdivision_lookup h ON h.SUBDIV_CODE = g.SUBDIV_CODE
LEFT JOIN customer_lookup p ON p.CUST_ID = g.CUST_ID
WHERE 1 = 1
/*__RECONCILE_FILTERS__*/
ORDER BY
/*__RECONCILE_ORDER__*/
OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
""")


# Fixed SQL expressions only; every user-supplied value is passed as a bind.
_RECONCILE_FILTER_FIELDS = {
    "cibs_customer_id": ("g.CUST_ID", "numeric"),
    "cibs_reference_no": ("g.REFERENCE_NO", "text"),
    "cibs_customer_name": ("p.CUST_NAME", "text"),
    "cibs_address": ("TRIM(p.CUST_ADDRESS1 || ' ' || p.CUST_ADDRESS2)", "text"),
    "cibs_circle": ("h.CIR_NAME", "text"),
    "cibs_division": ("h.DIV_NAME", "text"),
    "cibs_sub_division": ("h.SUBDIV_NAME", "text"),
    "cibs_subdiv_code": ("g.SUBDIV_CODE", "text"),
    "cibs_orders": ("g.ORDERS", "numeric"),
    "cibs_court_orders": ("g.COURT_ORDERS", "numeric"),
    "cibs_first_deferral_date": ("g.FIRST_DATE", "date"),
    "cibs_last_deferral_date": ("g.LAST_DATE", "date"),
    "cibs_deferred_amount": ("g.DEFERRED", "numeric"),
    "cibs_released_amount": ("g.RELEASED", "numeric"),
    "cibs_released_consumer": ("g.RELEASED_CONSUMER", "numeric"),
    "cibs_outstanding_deferred": ("g.OUTSTANDING", "numeric"),
    "cibs_last_authority_type": ("l.AUTHORITY_TYPE", "numeric"),
    "cibs_last_authority_subtype": ("l.AUTHORITY_SUBTYPE", "numeric"),
    "cibs_last_authority": ("NVL(md.MDCO_NAME, l.AUTHORITY_NAME)", "text"),
    "cibs_last_authority_name": ("l.AUTHORITY_NAME", "text"),
    "cibs_last_ro_name": ("u.NAME", "text"),
    "cibs_last_authority_type_name": (
        (
            "CASE l.AUTHORITY_TYPE WHEN 1 THEN 'Court' WHEN 2 THEN 'Department' "
            "ELSE TO_CHAR(l.AUTHORITY_TYPE) END"
        ),
        "text",
    ),
}
_RECONCILE_FILTER_ALIASES = {
    ("case", "reference_number"): "cibs_reference_no",
    ("case", "consumer_name"): "cibs_customer_name",
    ("case", "last_deferred_by"): "cibs_last_authority",
    ("case", "reconcile_ro"): "cibs_last_ro_name",
    ("case", "reconcile_orders"): "cibs_orders",
    ("case", "first_deferred_date"): "cibs_first_deferral_date",
    ("case", "last_deferred_date"): "cibs_last_deferral_date",
    ("case", "reconcile_deferred_amount"): "cibs_deferred_amount",
    ("case", "withdrawn_amount"): "cibs_released_amount",
    ("case", "still_deferred_amount"): "cibs_outstanding_deferred",
    ("subdivision_hierarchy", "circle_name"): "cibs_circle",
    ("subdivision_hierarchy", "division_name"): "cibs_division",
    ("subdivision_hierarchy", "subdivision_name"): "cibs_sub_division",
}


def build_reconcile_query_parts(filters=(), any_of=(), sort_by=()):
    """Build allowlisted CIBS filter/order fragments with bound values."""
    params = {}
    bind_index = 0

    def predicate(item):
        nonlocal bind_index
        entity = getattr(item, "entity", None) or "case"
        field_name = getattr(item, "field", "")
        logical_name = _RECONCILE_FILTER_ALIASES.get((entity, field_name), field_name)
        definition = _RECONCILE_FILTER_FIELDS.get(logical_name)
        if definition is None:
            raise ValueError(f"Field {entity}.{field_name} is not available in Reconcile Cases.")
        expression, data_type = definition
        operator = item.operator
        if operator in {"is_null", "is_not_null"}:
            return f"{expression} IS {'NOT ' if operator == 'is_not_null' else ''}NULL"
        if operator in {"is_empty", "is_not_empty"}:
            if data_type != "text":
                raise ValueError(f"{operator} is supported only for text fields.")
            return (
                f"({expression} IS NOT NULL AND TRIM({expression}) IS NOT NULL)"
                if operator == "is_not_empty"
                else f"({expression} IS NULL OR TRIM({expression}) IS NULL)"
            )
        if operator == "in":
            values = item.value
            if not isinstance(values, (list, tuple)) or not values:
                raise ValueError("'in' requires a non-empty list.")
            if len(values) > MAX_RECONCILE_IN_VALUES:
                raise ValueError(
                    f"'in' supports at most {MAX_RECONCILE_IN_VALUES} values."
                )
            names = []
            for value in values:
                if data_type == "date":
                    from datetime import date

                    if not isinstance(value, str):
                        raise ValueError("'in' date values must use YYYY-MM-DD strings.")
                    try:
                        parsed_value = date.fromisoformat(value)
                    except ValueError:
                        raise ValueError("'in' date values must use YYYY-MM-DD strings.") from None
                    if parsed_value.isoformat() != value:
                        raise ValueError("'in' date values must use YYYY-MM-DD strings.")
                    value = parsed_value
                elif data_type == "numeric":
                    try:
                        value = Decimal(str(value))
                    except (InvalidOperation, ValueError):
                        raise ValueError("'in' numeric values must be valid numbers.") from None
                    if not value.is_finite():
                        raise ValueError("'in' numeric values must be finite.")
                elif not isinstance(value, str):
                    raise ValueError("'in' text values must be strings.")
                elif len(value) > MAX_RECONCILE_TEXT_LENGTH:
                    raise ValueError(
                        "'in' text values cannot exceed "
                        f"{MAX_RECONCILE_TEXT_LENGTH} characters."
                    )
                bind_index += 1
                name = f"reconcile_filter_{bind_index}"
                params[name] = value
                names.append(f":{name}")
            return f"{expression} IN ({', '.join(names)})"
        if operator in {"contains", "starts_with"}:
            if data_type != "text" or not isinstance(item.value, str):
                raise ValueError(f"{operator} requires a text field and string value.")
            if len(item.value) > MAX_RECONCILE_TEXT_LENGTH:
                raise ValueError(
                    f"Text filter values cannot exceed {MAX_RECONCILE_TEXT_LENGTH} characters."
                )
            value = item.value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
            bind_index += 1
            name = f"reconcile_filter_{bind_index}"
            params[name] = f"%{value}%" if operator == "contains" else f"{value}%"
            return f"UPPER({expression}) LIKE UPPER(:{name}) ESCAPE '!'"
        sql_operator = {
            "equals": "=", "not_equals": "<>", "greater_than": ">",
            "less_than": "<", "greater_or_equal": ">=", "less_or_equal": "<=",
        }.get(operator)
        if sql_operator is None or item.value is None:
            raise ValueError(f"Unsupported Reconcile Cases filter operator: {operator}.")
        value = item.value
        if data_type == "date":
            from datetime import date

            if not isinstance(value, str):
                raise ValueError("Date filters must use YYYY-MM-DD strings.")
            try:
                parsed_value = date.fromisoformat(value)
            except ValueError:
                raise ValueError("Date filters must use YYYY-MM-DD strings.") from None
            if parsed_value.isoformat() != value:
                raise ValueError("Date filters must use YYYY-MM-DD strings.")
            value = parsed_value
        elif data_type == "numeric":
            try:
                value = Decimal(str(value))
            except (InvalidOperation, ValueError):
                raise ValueError("Numeric filters must be valid numbers.") from None
            if not value.is_finite():
                raise ValueError("Numeric filters must be finite.")
        elif not isinstance(value, str):
            raise ValueError("Text filters must use string values.")
        elif len(value) > MAX_RECONCILE_TEXT_LENGTH:
            raise ValueError(
                f"Text filter values cannot exceed {MAX_RECONCILE_TEXT_LENGTH} characters."
            )
        bind_index += 1
        name = f"reconcile_filter_{bind_index}"
        params[name] = value
        return f"{expression} {sql_operator} :{name}"

    and_conditions = [predicate(item) for item in filters]
    or_conditions = [predicate(item) for item in any_of]
    clauses = []
    if and_conditions:
        clauses.append("(" + " AND ".join(and_conditions) + ")")
    if or_conditions:
        clauses.append("(" + " OR ".join(or_conditions) + ")")
    where_sql = " AND " + " AND ".join(clauses) if clauses else ""

    order_parts = []
    for item in sort_by:
        entity = getattr(item, "entity", None) or "case"
        field_name = getattr(item, "field", "")
        logical_name = _RECONCILE_FILTER_ALIASES.get((entity, field_name), field_name)
        definition = _RECONCILE_FILTER_FIELDS.get(logical_name)
        if definition is None:
            raise ValueError(f"Field {entity}.{field_name} is not sortable in Reconcile Cases.")
        direction = str(item.direction).lower()
        if direction not in {"asc", "desc"}:
            raise ValueError("Sort direction must be asc or desc.")
        order_parts.append(f"{definition[0]} {direction.upper()}")
    if not order_parts:
        order_parts = ["g.OUTSTANDING DESC"]
    order_parts.append("g.CUST_ID ASC")
    return where_sql, params, ", ".join(order_parts)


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
    if len(data) > expected_per_page:
        raise ValueError("CIBS Reconcile Cases returned more rows than the requested page size.")
    required = {
        "customer_id", "reference_no", "customer_name", "address", "circle", "division", "sub_division",
        "orders", "court_orders", "first_deferral_date", "last_deferral_date",
        "deferred_amount", "released_amount", "released_in_consumer_favour",
        "outstanding_deferred", "last_authority_type", "last_authority",
        "last_authority_name", "last_ro_name", "last_authority_type_name",
    }
    seen_customer_ids: set[str] = set()
    for index, row in enumerate(data):
        if not isinstance(row, dict) or not required.issubset(row):
            raise ValueError(
                f"CIBS Reconcile Cases row {index} is missing required source fields."
            )
        customer_id = row["customer_id"]
        if customer_id is None or str(customer_id).strip() == "":
            raise ValueError(
                f"CIBS Reconcile Cases row {index} has no customer source identity."
            )
        normalized_customer_id = str(customer_id).strip()
        if normalized_customer_id in seen_customer_ids:
            raise ValueError(
                "CIBS Reconcile Cases page contains duplicate customer source identities."
            )
        seen_customer_ids.add(normalized_customer_id)
        normalize_reconcile_amounts(row)
    return data


def build_reconcile_aggregate_sql():
    """Build an unpaged aggregate using the exact report joins and row filters."""
    sql = str(RECONCILE_CASES_SQL).replace(
        "/*__RECONCILE_FILTERS__*/", ""
    ).replace(
        "/*__RECONCILE_ORDER__*/", "g.CUST_ID ASC"
    )
    select_marker = "SELECT g.CUST_ID AS customer_id,"
    from_marker = "\nFROM grouped g"
    select_start = sql.find(select_marker)
    from_start = sql.find(from_marker, select_start)
    if select_start < 0 or from_start < 0:
        raise RuntimeError("Reconcile Cases aggregate query markers were not found.")
    aggregate_select = (
        "SELECT COUNT(*) AS consumer_count, "
        "SUM(g.DEFERRED) AS deferred_total, "
        "SUM(g.OUTSTANDING) AS outstanding_total"
    )
    sql = sql[:select_start] + aggregate_select + sql[from_start:]
    pagination_marker = (
        "\nORDER BY\ng.CUST_ID ASC\nOFFSET :offset ROWS "
        "FETCH NEXT :limit ROWS ONLY"
    )
    if pagination_marker not in sql:
        raise RuntimeError("Reconcile Cases SQL pagination marker was not found.")
    return text(sql.replace(pagination_marker, "", 1).strip())
