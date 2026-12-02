"""Validate that masked identifiers are routed to their verified fields."""

import re

from app.search.schemas import SearchPlan
from app.security.identifier_registry import get_identifier_route
from app.security.input_guard import SensitiveIdentifier

_TOKEN_PATTERN = re.compile(r"__(PHONE|CNIC)_\d+__")


def _tokens_in_value(value) -> list[str]:
    if isinstance(value, str):
        return _TOKEN_PATTERN.findall(value) and [
            match.group(0) for match in _TOKEN_PATTERN.finditer(value)
        ] or []
    if isinstance(value, list):
        return [
            token
            for item in value
            for token in _tokens_in_value(item)
        ]
    return []


def validate_sensitive_identifier_usage(
    plan: SearchPlan,
    replacements: dict[str, SensitiveIdentifier],
) -> None:
    """Fail closed unless every token is an exact filter value on its mapped field."""
    if not replacements:
        return

    occurrences: dict[str, list[tuple[str, str, str, object]]] = {
        token: [] for token in replacements
    }

    for table in plan.result_tables:
        for condition in table.filters:
            values = condition.value if isinstance(condition.value, list) else [condition.value]
            for value in values:
                if isinstance(value, str) and value in replacements:
                    occurrences[value].append((
                        condition.entity,
                        condition.field,
                        condition.operator,
                        value,
                    ))
                elif isinstance(value, str) and _TOKEN_PATTERN.search(value):
                    raise ValueError(
                        "A sensitive identifier was altered or combined with other text. "
                        "Please rephrase the search."
                    )

    for token, identifier in replacements.items():
        route = get_identifier_route(identifier.kind)
        matches = occurrences[token]

        if len(matches) != 1:
            raise ValueError(
                "I could not safely map every sensitive identifier to one search condition. "
                "Please rephrase your search."
            )

        entity, field, operator, _ = matches[0]
        if (entity, field) != (route.entity, route.field):
            raise ValueError(
                f"{identifier.kind} searches must use the verified field "
                f"{route.entity}.{route.field}; the generated plan selected "
                f"{entity}.{field}."
            )

        if operator not in route.allowed_operators:
            raise ValueError(
                f"{identifier.kind} searches require exact matching "
                "using equals or in."
            )

    # No token may leak into explanatory text or any other plan property.
    if _TOKEN_PATTERN.search(plan.explanation):
        raise ValueError("Sensitive identifier placeholders cannot appear in the explanation.")
