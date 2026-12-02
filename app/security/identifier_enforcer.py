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
    """Create one independent, exact-match result table per detected identifier.

    Identifier routing is deterministic: the LLM cannot combine separate
    identifiers into one AND query or omit a filter and accidentally return
    every record for that entity.
    """
    if not replacements:
        return plan

    routes = {
        token: get_identifier_route(identifier.kind)
        for token, identifier in replacements.items()
    }
    routed_entities = {route.entity for route in routes.values()}

    # Keep a copy of the model's entity-specific presentation choices before
    # removing any identifier-dependent or ambiguous unfiltered tables.
    templates: dict[str, ResultTablePlan] = {}
    for table in plan.result_tables:
        if table.base_entity in routed_entities and table.base_entity not in templates:
            templates[table.base_entity] = table

    retained_tables: list[ResultTablePlan] = []
    for table in plan.result_tables:
        had_identifier_filter = any(
            _condition_contains_identifier_token(condition)
            for condition in table.filters
        )
        table.filters = [
            condition
            for condition in table.filters
            if not _condition_contains_identifier_token(condition)
        ]

        # A table that relied on a masked identifier must not survive after
        # that filter is removed. Also suppress unfiltered model-generated
        # tables for entities being searched by identifier; otherwise they
        # can expose every record alongside the exact-match result.
        if table.base_entity in routed_entities and not table.filters:
            continue
        if had_identifier_filter and not table.filters:
            continue

        retained_tables.append(table)

    identifier_tables: list[ResultTablePlan] = []
    for token, identifier in replacements.items():
        route = routes[token]
        template = templates.get(route.entity)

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
        else:
            default_fields = _DEFAULT_COLUMNS.get(route.entity)
            if not default_fields:
                raise ValueError(
                    f"No safe default columns are configured for {route.entity}."
                )
            columns = [
                FieldReference(entity=route.entity, field=field)
                for field in default_fields
            ]
            sort_by = []
            limit = 100

        identifier_tables.append(
            ResultTablePlan(
                title=f"{route.entity.title()} Details — {_identifier_label(identifier.kind)}",
                base_entity=route.entity,
                columns=columns,
                filters=[
                    FilterCondition(
                        entity=route.entity,
                        field=route.field,
                        operator="equals",
                        value=identifier.value,
                    )
                ],
                sort_by=sort_by,
                limit=limit,
            )
        )

    if len(retained_tables) + len(identifier_tables) > 5:
        raise ValueError(
            "Too many result tables after separating identifier searches. "
            "Please split the request into smaller searches."
        )

    plan.result_tables = retained_tables + identifier_tables
    plan.explanation = (
        "Each supplied identifier is searched independently using its verified database field."
    )
    for table in plan.result_tables:
        if _TOKEN_PATTERN.search(table.title):
            table.title = f"{table.base_entity.title()} Details"

    return plan
