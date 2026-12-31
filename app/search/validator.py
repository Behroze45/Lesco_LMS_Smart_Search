"""Validate planner output against the centrally registered LMS schema."""

from datetime import date
from decimal import Decimal
import math

from app.core.config import settings
from app.schema_registry.oracle_registry import (
    ORACLE_SCHEMA_REGISTRY,
    ORACLE_SEARCHABLE_ENTITIES,
    is_oracle_search_result_base,
)
from app.schema_registry.registry import SCHEMA_REGISTRY as SQLITE_SCHEMA_REGISTRY
from app.search.schemas import FilterCondition, ResultTablePlan, SearchPlan

SCHEMA_REGISTRY = (
    ORACLE_SCHEMA_REGISTRY
    if settings.database_type == "oracle"
    else SQLITE_SCHEMA_REGISTRY
)

ALLOWED_FIELDS = {
    entity: set(definition.fields)
    for entity, definition in SCHEMA_REGISTRY.entities.items()
}
DISPLAYABLE_FIELDS = {
    entity: {
        name for name, field in definition.fields.items() if field.displayable
    }
    for entity, definition in SCHEMA_REGISTRY.entities.items()
}
FILTERABLE_FIELDS = {
    entity: {
        name for name, field in definition.fields.items() if field.filterable
    }
    for entity, definition in SCHEMA_REGISTRY.entities.items()
}
MISSING_VALUE_FIELDS = {
    entity: {
        name
        for name, field in definition.fields.items()
        if field.filterable and field.displayable and not field.virtual
    }
    for entity, definition in SCHEMA_REGISTRY.entities.items()
}
SEARCHABLE_ENTITIES = (
    set(ORACLE_SEARCHABLE_ENTITIES)
    if settings.database_type == "oracle"
    else set(SCHEMA_REGISTRY.entities)
)
SORTABLE_FIELDS = {
    entity: {
        name for name, field in definition.fields.items() if field.sortable
    }
    for entity, definition in SCHEMA_REGISTRY.entities.items()
}
SUPPORTED_RELATIONSHIPS = SCHEMA_REGISTRY.relationships
NUMERIC_FIELDS = {
    (entity, name)
    for entity, definition in SCHEMA_REGISTRY.entities.items()
    for name, field in definition.fields.items()
    if field.data_type == "numeric"
}
DATE_FIELDS = {
    (entity, name)
    for entity, definition in SCHEMA_REGISTRY.entities.items()
    for name, field in definition.fields.items()
    if field.data_type == "date"
}

TEXT_OPERATORS = {
    "equals", "not_equals", "contains", "starts_with", "in",
    "is_empty", "is_not_empty", "is_null", "is_not_null",
}
NUMERIC_OPERATORS = {
    "equals", "not_equals", "greater_than", "less_than",
    "greater_or_equal", "less_or_equal", "in", "is_null", "is_not_null",
}
DATE_OPERATORS = {
    "equals", "not_equals", "greater_than", "less_than",
    "greater_or_equal", "less_or_equal", "in", "is_null", "is_not_null",
}
if settings.database_type != "oracle":
    DATE_OPERATORS.update({"is_empty", "is_not_empty"})

MAX_FILTERS_PER_PLAN = 50
MAX_MISSING_VALUE_FIELDS_PER_ENTITY = 120
MAX_IN_VALUES = 100
MAX_TEXT_VALUE_LENGTH = 500


def entities_are_related(entity_a: str, entity_b: str) -> bool:
    return SCHEMA_REGISTRY.are_related(entity_a, entity_b)


def validate_field(entity: str, field: str, purpose: str) -> None:
    definition = SCHEMA_REGISTRY.get_field(entity, field)
    if purpose == "display" and definition.displayable:
        return
    if purpose == "filter" and definition.filterable:
        return
    if purpose == "sort" and definition.sortable:
        return
    if purpose not in {"filter", "sort", "display"}:
        raise ValueError("Invalid field validation purpose")
    raise ValueError(
        f"Field '{field}' is not allowed for {purpose} on entity '{entity}'"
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
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise TypeError("Numeric filters require a numeric value")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Numeric filter values must be finite")
    if isinstance(value, Decimal) and not value.is_finite():
        raise ValueError("Numeric filter values must be finite")


def validate_filter_value(entity: str, field: str, operator: str, value) -> None:
    field_type = SCHEMA_REGISTRY.get_field(entity, field).data_type

    if operator in {"is_empty", "is_not_empty", "is_null", "is_not_null"}:
        if value is not None:
            raise ValueError(f"{operator} requires a null value")
        return
    if value is None:
        raise ValueError(f"Operator '{operator}' requires a value")

    if operator == "in":
        if not isinstance(value, list) or not value:
            raise ValueError("The 'in' operator requires a non-empty list")
        values = value
        if len(values) > MAX_IN_VALUES:
            raise ValueError(
                f"The 'in' operator supports at most {MAX_IN_VALUES} values."
            )
    else:
        if isinstance(value, list):
            raise ValueError(f"Operator '{operator}' requires a single value")
        values = [value]

    if field_type == "numeric":
        for item in values:
            validate_numeric_value(item)
    elif field_type == "date":
        for item in values:
            if not isinstance(item, str):
                raise TypeError("Date filters require YYYY-MM-DD strings")
            validate_date_value(item)
    elif field_type == "text":
        for item in values:
            if not isinstance(item, str):
                raise TypeError("Text filters require string values")
            if len(item) > MAX_TEXT_VALUE_LENGTH:
                raise ValueError(
                    f"Text filter values cannot exceed {MAX_TEXT_VALUE_LENGTH} characters."
                )
    else:
        raise ValueError(f"Filtering is not configured for {entity}.{field}.")


def validate_filter_condition(condition: FilterCondition) -> None:
    validate_field(condition.entity, condition.field, "filter")
    field_type = SCHEMA_REGISTRY.get_field(
        condition.entity, condition.field
    ).data_type

    if field_type == "numeric":
        supported_operators = NUMERIC_OPERATORS
    elif field_type == "date":
        supported_operators = DATE_OPERATORS
    elif field_type == "text":
        supported_operators = TEXT_OPERATORS
    else:
        raise ValueError(
            f"Filtering is not configured for {condition.entity}.{condition.field}."
        )

    if condition.operator not in supported_operators:
        raise ValueError(
            f"Operator '{condition.operator}' is not supported "
            f"for {condition.entity}.{condition.field}"
        )
    validate_filter_value(
        condition.entity, condition.field, condition.operator, condition.value
    )


def validate_result_table(table: ResultTablePlan) -> None:
    base_entity = table.base_entity
    approved_oracle_report_base = (
        getattr(settings, "database_type", "sqlite") == "oracle"
        and is_oracle_search_result_base(base_entity, table.title)
    )
    if base_entity not in SEARCHABLE_ENTITIES and not approved_oracle_report_base:
        raise ValueError(
            f"'{base_entity}' is supporting data, not an original LMS search screen or report."
        )
    if not 1 <= table.limit <= settings.query_max_limit:
        raise ValueError(
            f"Result limit must be between 1 and {settings.query_max_limit}"
        )

    cibs_conditions = [
        item
        for item in (*table.filters, *table.any_of)
        if item.entity == "case" and item.field.startswith("cibs_")
    ]
    cibs_sorts = [
        item
        for item in table.sort_by
        if item.entity == "case" and item.field.startswith("cibs_")
    ]
    if (cibs_conditions or cibs_sorts) and not (
        base_entity == "case" and table.title.casefold() == "reconcile cases"
    ):
        raise ValueError(
            "CIBS aggregate fields are available only in the Reconcile Cases report."
        )

    for column in table.columns:
        validate_field(column.entity, column.field, "display")
        if not entities_are_related(base_entity, column.entity):
            raise ValueError(
                f"Cannot display {column.entity}.{column.field} "
                f"in a {base_entity} result table"
            )

    for condition in [*table.filters, *table.any_of]:
        if not entities_are_related(base_entity, condition.entity):
            raise ValueError(
                f"Cannot filter a {base_entity} result table "
                f"using {condition.entity}.{condition.field}"
            )
        validate_filter_condition(condition)

    if table.any_of and len(table.any_of) < 2:
        raise ValueError("The any_of group requires at least two conditions")

    for sort in table.sort_by:
        validate_field(sort.entity, sort.field, "sort")
        if not entities_are_related(base_entity, sort.entity):
            raise ValueError(
                f"Cannot sort a {base_entity} result table "
                f"using {sort.entity}.{sort.field}"
            )


def validate_search_plan(
    plan: SearchPlan, *, allow_missing_value_scan: bool = False
) -> None:
    if plan.operation != "search":
        raise ValueError("Unsupported search operation")
    if not 1 <= len(plan.result_tables) <= settings.query_max_tables:
        raise ValueError(
            "A search must contain between 1 and "
            f"{settings.query_max_tables} result tables"
        )

    total_filters = sum(
        len(table.filters) + len(table.any_of)
        for table in plan.result_tables
    )
    if allow_missing_value_scan:
        if total_filters > MAX_MISSING_VALUE_FIELDS_PER_ENTITY * len(plan.result_tables):
            raise ValueError("Missing-value search exceeds its bounded field limit.")
        for table in plan.result_tables:
            expected = {
                (table.base_entity, field)
                for field in MISSING_VALUE_FIELDS[table.base_entity]
            }
            actual = {(item.entity, item.field) for item in table.any_of}
            if (
                table.filters
                or table.sort_by
                or len(table.any_of) > MAX_MISSING_VALUE_FIELDS_PER_ENTITY
                or actual != expected
                or any(
                    item.operator != "is_null" or item.value is not None
                    for item in table.any_of
                )
            ):
                raise ValueError("Invalid deterministic missing-value search plan.")
    else:
        if total_filters > MAX_FILTERS_PER_PLAN:
            raise ValueError(
                f"A search plan cannot contain more than {MAX_FILTERS_PER_PLAN} filter conditions."
            )
        if any(
            len(table.filters) + len(table.any_of) > 20
            for table in plan.result_tables
        ):
            raise ValueError("A result table cannot contain more than 20 filter conditions.")

    for table in plan.result_tables:
        validate_result_table(table)
