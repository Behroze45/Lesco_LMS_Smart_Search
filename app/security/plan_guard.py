"""Validate that masked identifiers are routed to their verified fields."""

import re

from app.search.schemas import SearchPlan
from app.security.identifier_registry import get_identifier_route
from app.security.input_guard import SensitiveIdentifier

_TOKEN_PATTERN = re.compile(
    r"__(?:PHONE|CNIC|NTN|EMAIL|ADVOCATE_ENROLLMENT|BANK_ACCOUNT|IP_ADDRESS|CONSUMER_REFERENCE|CONSUMER_PHONE|CIBS_REFERENCE|CONSUMER_ID|CIBS_CUSTOMER_ID|CONSUMER_ADDRESS|FIR_CUSTOMER_ID)_\d+__"
)


def validate_sensitive_identifier_usage(
    plan: SearchPlan,
    replacements: dict[str, SensitiveIdentifier],
) -> None:
    """Fail closed unless every token is used once as a mapped filter value."""
    if not replacements:
        return

    expected_tokens = set(replacements)
    serialized_plan = plan.model_dump_json()
    all_tokens = _TOKEN_PATTERN.findall(serialized_plan)

    # Reject invented, duplicated, missing, or misplaced placeholder tokens.
    if set(all_tokens) - expected_tokens or len(all_tokens) != len(set(all_tokens)):
        raise ValueError(
            "The search plan contains an invented or duplicated sensitive identifier. "
            "Please rephrase your search."
        )

    if expected_tokens - set(all_tokens):
        raise ValueError(
            "I could not safely map every sensitive identifier to one search condition. "
            "Please rephrase your search."
        )

    occurrences: dict[str, list[tuple[str, str, str]]] = {
        token: [] for token in replacements
    }

    for table in plan.result_tables:
        for condition in table.filters:
            values = condition.value if isinstance(condition.value, list) else [condition.value]
            for value in values:
                if isinstance(value, str) and value in expected_tokens:
                    occurrences[value].append((
                        condition.entity,
                        condition.field,
                        condition.operator,
                    ))
                elif isinstance(value, str) and _TOKEN_PATTERN.search(value):
                    raise ValueError(
                        "A sensitive identifier was altered or combined with other text. "
                        "Please rephrase your search."
                    )

    for token, identifier in replacements.items():
        route = get_identifier_route(identifier.kind)
        matches = occurrences[token]

        if len(matches) != 1:
            raise ValueError(
                "I could not safely map every sensitive identifier to one search condition. "
                "Please rephrase your search."
            )

        entity, field, operator = matches[0]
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
