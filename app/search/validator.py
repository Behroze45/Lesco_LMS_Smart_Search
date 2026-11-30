
from datetime import date

from app.search.schemas import SearchPlan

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

FILTERABLE_FIELDS = {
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
    },
    "consumer": {
        "reference_number",
        "consumer_name",
        "billing_status",
        "outstanding_amount",
        "meter_reading",
    },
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
    """Check whether two entities have a supported relationship."""

    if entity_a == entity_b:
        return True

    return frozenset({entity_a, entity_b}) in SUPPORTED_RELATIONSHIPS


def validate_field(entity: str, field: str, purpose: str):
    """Validate a field against the allowed database schema."""

    if purpose == "display":
        allowed = ALLOWED_FIELDS
    elif purpose == "filter":
        allowed = FILTERABLE_FIELDS
    else:
        raise ValueError(f"Unknown validation purpose: {purpose}")

    if entity not in allowed:
        raise ValueError(f"Unsupported entity: {entity}")

    if field not in allowed[entity]:
        raise ValueError(
            f"Unsupported {purpose} field '{field}' "
            f"for entity '{entity}'"
        )


def validate_date_value(value):
    """Accept only YYYY-MM-DD date strings."""

    if not isinstance(value, str):
        raise TypeError("Date filter values must be strings")

    try:
        parsed_date = date.fromisoformat(value)
    except ValueError:
        raise ValueError(
            f"Invalid date '{value}'. Expected YYYY-MM-DD."
        )

    if parsed_date.isoformat() != value:
        raise ValueError(
            f"Invalid date format '{value}'. Expected YYYY-MM-DD."
        )


def validate_numeric_value(value, field):
    """Validate a numeric value without accepting booleans."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(
            f"Filter value for {field} must be numeric"
        )


def validate_filter_value(condition):
    """Validate the value according to the field's data type."""

    field_key = (condition.entity, condition.field)
    value = condition.value
    operator = condition.operator

    # Empty checks do not accept values.
    if operator in {"is_empty", "is_not_empty"}:
        if value is not None:
            raise ValueError(
                f"Operator '{operator}' does not accept a value"
            )
        return

    if value is None:
        raise ValueError(
            f"Filter value is required for operator '{operator}'"
        )

    # IN operator
    if operator == "in":

        if not isinstance(value, list) or not value:
            raise ValueError(
                "'in' operator requires a non-empty list"
            )

        if field_key in NUMERIC_FIELDS:
            for item in value:
                validate_numeric_value(item, condition.field)

        elif field_key in DATE_FIELDS:
            for item in value:
                validate_date_value(item)

        else:
            if not all(isinstance(item, str) for item in value):
                raise ValueError(
                    f"Values for {condition.field} must all be text"
                )

        return

    # Numeric fields
    if field_key in NUMERIC_FIELDS:
        validate_numeric_value(value, condition.field)
        return

    # Date fields
    if field_key in DATE_FIELDS:
        validate_date_value(value)
        return

    # Text fields
    if not isinstance(value, str):
        raise TypeError(
            f"Filter value for {condition.field} must be text"
        )


def validate_filter_condition(condition):
    """Validate one complete filter condition."""

    validate_field(
        condition.entity,
        condition.field,
        "filter"
    )

    field_key = (condition.entity, condition.field)

    if field_key in NUMERIC_FIELDS:
        allowed_operators = NUMERIC_OPERATORS

    elif field_key in DATE_FIELDS:
        allowed_operators = DATE_OPERATORS

    else:
        allowed_operators = TEXT_OPERATORS

    if condition.operator not in allowed_operators:
        raise ValueError(
            f"Operator '{condition.operator}' is not supported "
            f"for {condition.entity}.{condition.field}"
        )

    validate_filter_value(condition)


def validate_search_plan(plan: SearchPlan) -> bool:
    """Validate the complete LLM-generated search plan."""

    primary_entity = plan.primary_entity

    # Validate result tables.
    for table in plan.result_tables:

        if not entities_are_related(
            primary_entity,
            table.base_entity
        ):
            raise ValueError(
                f"Unsupported relationship between "
                f"{primary_entity} and {table.base_entity}"
            )

        for column in table.columns:

            validate_field(
                column.entity,
                column.field,
                "display"
            )

            if not entities_are_related(
                table.base_entity,
                column.entity
            ):
                raise ValueError(
                    f"Unsupported relationship between "
                    f"{table.base_entity} and {column.entity}"
                )

    # Validate filters.
    for condition in plan.filters:

        if not entities_are_related(
            primary_entity,
            condition.entity
        ):
            raise ValueError(
                f"Cannot filter {primary_entity} using "
                f"unrelated entity {condition.entity}"
            )

        validate_filter_condition(condition)

    # Validate sorting.
    for sort in plan.sort_by:

        validate_field(
            sort.entity,
            sort.field,
            "display"
        )

        if not entities_are_related(
            primary_entity,
            sort.entity
        ):
            raise ValueError(
                f"Cannot sort {primary_entity} using "
                f"unrelated entity {sort.entity}"
            )

    return True
