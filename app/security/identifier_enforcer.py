import re

from app.search.schemas import (
    FieldReference,
    FilterCondition,
    ResultTablePlan,
    SearchPlan,
)
from app.security.identifier_registry import get_identifier_route
from app.security.input_guard import SensitiveIdentifier

_TOKEN_PATTERN = re.compile(r"__(?:PHONE|CNIC|ADVOCATE_ENROLLMENT)_\d+__")
_DEFAULT_COLUMNS = {
    "advocate": ["name", "enrollment_number", "contact"],
}


def _condition_contains_identifier_token(condition: FilterCondition) -> bool:
    values = condition.value if isinstance(condition.value, list) else [condition.value]
    return any(
        isinstance(value, str) and _TOKEN_PATTERN.search(value)
        for value in values
    )


def _identifier_label(kind: str) -> str:
    return {
        "PHONE": "Contact Number",
        "CNIC": "CNIC",
        "ADVOCATE_ENROLLMENT": "Enrollment Number",
    }.get(kind, "Identifier")


def enforce_identifier_routes(
    plan: SearchPlan,
    replacements: dict[str, SensitiveIdentifier],
) -> SearchPlan:
    """Route identifiers deterministically and consolidate same-entity matches.

    Identifier conditions are placed in one OR group per entity. Ordinary
    filters remain AND conditions, so identifiers are independently matched
    without broadening unrelated parts of the search plan.
    """
    if not replacements:
        return plan

    routes = {
        token: get_identifier_route(identifier.kind)
        for token, identifier in replacements.items()
    }
    routed_entities = {route.entity for route in routes.values()}

    templates: dict[str, ResultTablePlan] = {}
    for table in plan.result_tables:
        if table.base_entity in routed_entities and table.base_entity not in templates:
            templates[table.base_entity] = table

    retained_tables: list[ResultTablePlan] = []
    for table in plan.result_tables:
        if table.base_entity in routed_entities:
            continue

        # Keep unrelated tables, but never allow identifier placeholders to
        # leak into a retained table's filters.
        table.filters = [
            condition for condition in table.filters
            if not _condition_contains_identifier_token(condition)
        ]
        table.any_of = [
            condition for condition in table.any_of
            if not _condition_contains_identifier_token(condition)
        ]
        retained_tables.append(table)

    identifier_tables: list[ResultTablePlan] = []
    for entity in sorted(routed_entities):
        entity_items = [
            (token, identifier, routes[token])
            for token, identifier in replacements.items()
            if routes[token].entity == entity
        ]
        template = templates.get(entity)

        if template is not None:
            columns = [
                column.model_copy(deep=True)
                for column in template.columns
            ]
            sort_by = [
                condition.model_copy(deep=True)
                for condition in template.sort_by
            ]
            limit = template.limit
            ordinary_filters = [
                condition.model_copy(deep=True)
                for condition in template.filters
                if not _condition_contains_identifier_token(condition)
            ]
        else:
            default_fields = _DEFAULT_COLUMNS.get(entity)
            if not default_fields:
                raise ValueError(
                    f"No safe default columns are configured for {entity}."
                )
            columns = [
                FieldReference(entity=entity, field=field)
                for field in default_fields
            ]
            sort_by = []
            limit = 100
            ordinary_filters = []

        identifier_conditions = [
            FilterCondition(
                entity=entity,
                field=route.field,
                operator="equals",
                value=identifier.value,
            )
            for _, identifier, route in entity_items
        ]

        identifier_labels = {
            _identifier_label(identifier.kind)
            for _, identifier, _ in entity_items
        }
        title_suffix = (
            next(iter(identifier_labels))
            if len(identifier_labels) == 1
            else "Multiple Identifiers"
        )

        identifier_tables.append(
            ResultTablePlan(
                title=f"{entity.title()} Details — {title_suffix}",
                base_entity=entity,
                columns=columns,
                filters=ordinary_filters,
                any_of=identifier_conditions if len(identifier_conditions) > 1 else [],
                # A single identifier remains a normal exact-match filter.
                sort_by=sort_by,
                limit=limit,
            )
        )

        if len(identifier_conditions) == 1:
            identifier_tables[-1].filters.append(identifier_conditions[0])

    if len(retained_tables) + len(identifier_tables) > 5:
        raise ValueError(
            "Too many result tables after consolidating identifier searches. "
            "Please split the request into smaller searches."
        )

    plan.result_tables = retained_tables + identifier_tables
    plan.explanation = (
        "Identifier matches are combined into one result table per record type."
    )

    for table in plan.result_tables:
        if _TOKEN_PATTERN.search(table.title):
            table.title = f"{table.base_entity.title()} Details"

    return plan
