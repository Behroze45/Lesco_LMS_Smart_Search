"""Explicit routing from detected identifier types to searchable LMS fields.

Only fields confirmed in the current application schema belong here.
Add a route only after verifying the real LMS schema and access policy.
"""

from dataclasses import dataclass

from app.core.config import settings


@dataclass(frozen=True, slots=True)
class IdentifierRoute:
    entity: str
    field: str
    allowed_operators: frozenset[str] = frozenset({"equals", "in"})


SQLITE_IDENTIFIER_ROUTES: dict[str, IdentifierRoute] = {
    "PHONE": IdentifierRoute(entity="advocate", field="contact"),
    "ADVOCATE_ENROLLMENT": IdentifierRoute(
        entity="advocate", field="enrollment_number"
    ),
}

# Oracle PII columns are deliberately excluded from the searchable manifest
# pending explicit data-owner approval. Values are still masked before LLM use.
ORACLE_IDENTIFIER_ROUTES: dict[str, IdentifierRoute] = {}


def get_identifier_route(kind: str) -> IdentifierRoute:
    routes = (
        ORACLE_IDENTIFIER_ROUTES
        if settings.database_type == "oracle"
        else SQLITE_IDENTIFIER_ROUTES
    )
    try:
        return routes[kind]
    except KeyError:
        raise ValueError(
            f"Searching by {kind} is not configured for the current LMS schema. "
            "The identifier was protected, but no verified database field is available."
        ) from None
