import re

from app.search.schemas import FilterCondition, SearchPlan
from app.security.identifier_registry import get_identifier_route
from app.security.input_guard import SensitiveIdentifier

_TOKEN_PATTERN = re.compile(r"__(?:PHONE|CNIC|NTN|EMAIL|ADVOCATE_ENROLLMENT|BANK_ACCOUNT|IP_ADDRESS|CONSUMER_REFERENCE|CONSUMER_PHONE|CIBS_REFERENCE|CONSUMER_ID|CIBS_CUSTOMER_ID|CONSUMER_ADDRESS|FIR_CUSTOMER_ID)_\d+__")


def _tokens_in_condition(condition: FilterCondition) -> list[str]:
    values = condition.value if isinstance(condition.value, list) else [condition.value]
    tokens: list[str] = []

    for value in values:
        if not isinstance(value, str):
            continue
        found = _TOKEN_PATTERN.findall(value)
        if found and value not in found:
            raise ValueError(
                "An identifier placeholder was altered or combined with other text."
            )
        tokens.extend(found)

    return tokens


def _route_condition(
    condition: FilterCondition,
    replacements: dict[str, SensitiveIdentifier],
) -> FilterCondition:
    values = condition.value if isinstance(condition.value, list) else [condition.value]
    tokens = _tokens_in_condition(condition)

    if not tokens:
        return condition

    if len(tokens) != len(values):
        raise ValueError(
            "Identifier placeholders must be complete filter values."
        )

    routes = [get_identifier_route(replacements[token].kind) for token in tokens]
    route_keys = {(route.entity, route.field) for route in routes}

    if len(route_keys) != 1:
        raise ValueError(
            "A single filter cannot combine different identifier types."
        )

    route = routes[0]
    if condition.operator not in route.allowed_operators:
        raise ValueError(
            f"Identifier searches only support: {', '.join(sorted(route.allowed_operators))}."
        )

    restored_values = [replacements[token].value for token in tokens]
    value = restored_values if condition.operator == "in" else restored_values[0]

    return FilterCondition(
        entity=route.entity,
        field=route.field,
        operator=condition.operator,
        value=value,
    )


def enforce_identifier_routes(
    plan: SearchPlan,
    replacements: dict[str, SensitiveIdentifier],
) -> SearchPlan:
    """Replace masked values with trusted exact-match fields in-place.

    Result-table boundaries and the model's AND/OR intent are preserved.
    Python controls the identifier field and value; it does not merge
    independent user-requested searches or reinterpret their boolean logic.
    """
    if not replacements:
        return plan

    token_counts = {token: 0 for token in replacements}

    for table in plan.result_tables:
        for condition in [*table.filters, *table.any_of]:
            for token in _tokens_in_condition(condition):
                if token not in token_counts:
                    raise ValueError("The query plan contains an unknown identifier placeholder.")
                token_counts[token] += 1

    missing = [token for token, count in token_counts.items() if count == 0]
    duplicated = [token for token, count in token_counts.items() if count > 1]

    if missing:
        raise ValueError(
            "The requested identifier could not be safely mapped to a search condition."
        )
    if duplicated:
        raise ValueError(
            "The query plan reused an identifier placeholder more than once."
        )

    for table in plan.result_tables:
        table.filters = [
            _route_condition(condition, replacements)
            for condition in table.filters
        ]
        table.any_of = [
            _route_condition(condition, replacements)
            for condition in table.any_of
        ]

        if _TOKEN_PATTERN.search(table.title):
            table.title = _TOKEN_PATTERN.sub("Identifier", table.title)

    return plan
