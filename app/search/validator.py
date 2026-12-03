
from datetime import date

from app.search.schemas import (
    FilterCondition,
    ResultTablePlan,
    SearchPlan,
)

ALLOWED_FIELDS = {
    "case": {
        "case_number",
        "title",
        "category",
        "status",
        "court_name",
        "filing_date",
        "next_hearing",
    },
    "advocate": {
        "name",
        "enrollment_number",
        "contact",
    },
    "consumer": {
        "reference_number",
        "consumer_name",
        "billing_status",
        "outstanding_amount",
        "meter_reading",
    },
}

IDENTIFIER_FIELDS = {
    ("case", "case_number"),
    ("advocate", "enrollment_number"),
    ("advocate", "contact"),
    ("consumer", "reference_number"),
}

MAX_IDENTIFIER_IN_VALUES = 20

FILTERABLE_FIELDS = {
    "case": ALLOWED_FIELDS["case"],
    "advocate": {
        "name",
        "enrollment_number",
        "contact",
    },
    "consumer": ALLOWED_FIELDS["consumer"],
}

SORTABLE_FIELDS = {
    "case": ALLOWED_FIELDS["case"],
    "advocate": {
        "name",
        "enrollment_number",
    },
    "consumer": ALLOWED_FIELDS["consumer"],
}

SUPPORTED_RELATIONSHIPS = {
    frozenset({"case", "advocate"}),
}

NUMERIC_FIELDS = {
    ("consumer", "outstanding_amount"),
    ("consumer", "meter_reading"),
}

DATE_FIELDS = {
    ("case", "filing_date"),
    ("case", "next_hearing"),
}

TEXT_OPERATORS = {
    "equals",
    "not_equals",
    "contains",
    "starts_with",
    "in",
    "is_empty",
    "is_not_empty",
}

NUMERIC_OPERATORS = {
    "equals",
    "not_equals",
    "greater_than",
    "less_than",
    "greater_or_equal",
    "less_or_equal",
    "in",
}

MAX_FILTERS_PER_PLAN = 50
MAX_IN_VALUES = 100
MAX_TEXT_VALUE_LENGTH = 500


DATE_OPERATORS = {
    "equals",
    "not_equals",
    "greater_than",
    "less_than",
    "greater_or_equal",
    "less_or_equal",
    "in",
    "is_empty",
    "is_not_empty",
}


def entities_are_related(entity_a: str, entity_b: str) -> bool:
    if entity_a == entity_b:
        return True

    return frozenset({entity_a, entity_b}) in SUPPORTED_RELATIONSHIPS


def validate_field(entity: str, field: str, purpose: str) -> None:
    if purpose == "display":
        allowed = ALLOWED_FIELDS
    elif purpose == "filter":
        allowed = FILTERABLE_FIELDS
    elif purpose == "sort":
        allowed = SORTABLE_FIELDS
    else:
        raise ValueError("Invalid field validation purpose")

    if field not in allowed.get(entity, set()):
        raise ValueError(
            f"Field '{field}' is not allowed for {purpose} "
            f"on entity '{entity}'"
        )


def validate_date_value(value: str) -> None:
    try:
        parsed = date.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError(
            f"Invalid date '{value}'. Use YYYY-MM-DD format."
        ) from None

    if parsed.isoformat() != value:
        raise ValueError(
            f"Invalid date '{value}'. Use YYYY-MM-DD format."
        )


def validate_numeric_value(value) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("Numeric filters require a numeric value")


def validate_filter_value(
    entity: str,
    field: str,
    operator: str,
    value,
) -> None:
    field_key = (entity, field)

    if operator in {"is_empty", "is_not_empty"}:
        if value is not None:
            raise ValueError(
                f"{operator} requires a null value"
            )
        return

    if value is None:
        raise ValueError(
            f"Operator '{operator}' requires a value"
        )

    if operator == "in":
        if not isinstance(value, list) or not value:
            raise ValueError(
                "The 'in' operator requires a non-empty list"
            )

        values = value
        if field_key in IDENTIFIER_FIELDS and len(values) > MAX_IDENTIFIER_IN_VALUES:
            raise ValueError(
                f"Identifier lookups support at most {MAX_IDENTIFIER_IN_VALUES} values."
            )
        if len(values) > MAX_IN_VALUES:
            raise ValueError(
                f"The 'in' operator supports at most {MAX_IN_VALUES} values."
            )
    else:
        if isinstance(value, list):
            raise ValueError(
                f"Operator '{operator}' requires a single value"
            )

        values = [value]

    if field_key in NUMERIC_FIELDS:
        for item in values:
            validate_numeric_value(item)

    elif field_key in DATE_FIELDS:
        for item in values:
            if not isinstance(item, str):
                raise TypeError(
                    "Date filters require YYYY-MM-DD strings"
                )
            validate_date_value(item)

    else:
        for item in values:
            if not isinstance(item, str):
                raise TypeError(
                    "Text filters require string values"
                )
            if len(item) > MAX_TEXT_VALUE_LENGTH:
                raise ValueError(
                    f"Text filter values cannot exceed {MAX_TEXT_VALUE_LENGTH} characters."
                )


def validate_filter_condition(
    condition: FilterCondition,
) -> None:
    validate_field(
        condition.entity,
        condition.field,
        "filter",
    )

    field_key = (condition.entity, condition.field)

    if field_key in IDENTIFIER_FIELDS:
        supported_operators = {"equals", "in"}
    elif field_key in NUMERIC_FIELDS:
        supported_operators = NUMERIC_OPERATORS
    elif field_key in DATE_FIELDS:
        supported_operators = DATE_OPERATORS
    else:
        supported_operators = TEXT_OPERATORS

    if condition.operator not in supported_operators:
        raise ValueError(
            f"Operator '{condition.operator}' is not supported "
            f"for {condition.entity}.{condition.field}"
        )

    validate_filter_value(
        condition.entity,
        condition.field,
        condition.operator,
        condition.value,
    )


def validate_result_table(table: ResultTablePlan) -> None:
    base_entity = table.base_entity

    # The initial product scope is filtered retrieval, not unrestricted
    # browsing. Every table must carry at least one validated condition.
    if not table.filters and not table.any_of:
        raise ValueError(
            "Unfiltered searches are not supported. "
            "Add a specific search condition."
        )

    if not 1 <= table.limit <= 500:
        raise ValueError("Result limit must be between 1 and 500")

    for column in table.columns:
        validate_field(
            column.entity,
            column.field,
            "display",
        )

        if not entities_are_related(
            base_entity,
            column.entity,
        ):
            raise ValueError(
                f"Cannot display {column.entity}.{column.field} "
                f"in a {base_entity} result table"
            )

    for condition in [*table.filters, *table.any_of]:
        if not entities_are_related(
            base_entity,
            condition.entity,
        ):
            raise ValueError(
                f"Cannot filter a {base_entity} result table "
                f"using {condition.entity}.{condition.field}"
            )

        validate_filter_condition(condition)

    if table.any_of and len(table.any_of) < 2:
        raise ValueError("The any_of group requires at least two conditions")

    for sort in table.sort_by:
        validate_field(
            sort.entity,
            sort.field,
            "sort",
        )

        if not entities_are_related(
            base_entity,
            sort.entity,
        ):
            raise ValueError(
                f"Cannot sort a {base_entity} result table "
                f"using {sort.entity}.{sort.field}"
            )


def validate_search_plan(plan: SearchPlan) -> None:
    if plan.operation != "search":
        raise ValueError("Unsupported search operation")

    if not 1 <= len(plan.result_tables) <= 5:
        raise ValueError(
            "A search must contain between 1 and 5 result tables"
        )

    total_filters = sum(
        len(table.filters) + len(table.any_of)
        for table in plan.result_tables
    )
    if total_filters > MAX_FILTERS_PER_PLAN:
        raise ValueError(
            f"A search plan cannot contain more than {MAX_FILTERS_PER_PLAN} filter conditions."
        )

    for table in plan.result_tables:
        validate_result_table(table)
