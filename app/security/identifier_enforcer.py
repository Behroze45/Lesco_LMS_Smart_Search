from collections import defaultdict
import re

from app.search.schemas import FilterCondition, FieldReference, ResultTablePlan, SearchPlan
from app.security.identifier_registry import get_identifier_route
from app.security.input_guard import SensitiveIdentifier

_TOKEN_PATTERN = re.compile(r"__(?:PHONE|CNIC|ADVOCATE_ENROLLMENT)_\d+__")
_DEFAULT_COLUMNS = {"advocate": ["name", "enrollment_number", "contact"]}


def enforce_identifier_routes(plan: SearchPlan, replacements: dict[str, SensitiveIdentifier]) -> SearchPlan:
    if not replacements:
        return plan

    routes = {token: get_identifier_route(item.kind) for token, item in replacements.items()}

    for table in plan.result_tables:
        table.filters = [
            condition for condition in table.filters
            if not any(
                isinstance(value, str) and _TOKEN_PATTERN.search(value)
                for value in (condition.value if isinstance(condition.value, list) else [condition.value])
            )
        ]

    for entity in {route.entity for route in routes.values()}:
        if not any(table.base_entity == entity for table in plan.result_tables):
            if len(plan.result_tables) >= 5:
                raise ValueError("Too many result tables for identifier search.")
            plan.result_tables.append(ResultTablePlan(
                title=f"{entity.title()} Details",
                base_entity=entity,
                columns=[FieldReference(entity=entity, field=name) for name in _DEFAULT_COLUMNS[entity]],
            ))

    grouped = defaultdict(list)
    for token, item in replacements.items():
        route = routes[token]
        grouped[(route.entity, route.field)].append(item.value)

    for (entity, field), values in grouped.items():
        table = next(item for item in plan.result_tables if item.base_entity == entity)
        table.filters.append(FilterCondition(
            entity=entity,
            field=field,
            operator="equals" if len(values) == 1 else "in",
            value=values[0] if len(values) == 1 else values,
        ))

    plan.explanation = "Showing records matching the supplied identifier."
    for table in plan.result_tables:
        if _TOKEN_PATTERN.search(table.title):
            table.title = f"{table.base_entity.title()} Details"
    return plan
