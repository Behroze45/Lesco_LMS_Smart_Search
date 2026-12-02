"""Explicit routing from detected identifier types to searchable LMS fields.

Only fields confirmed in the current application schema belong here.
Add a route only after verifying the real LMS schema and access policy.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class IdentifierRoute:
    entity: str
    field: str
    allowed_operators: frozenset[str] = frozenset({"equals", "in"})


IDENTIFIER_ROUTES: dict[str, IdentifierRoute] = {
    # The current development schema has advocate.contact.
    "PHONE": IdentifierRoute(entity="advocate", field="contact"),
    # Confirmed by the current development schema/seed; verify against Oracle later.
    "ADVOCATE_ENROLLMENT": IdentifierRoute(
        entity="advocate",
        field="enrollment_number",
    ),
    # CNIC is detected and masked, but the current schema has no confirmed
    # CNIC field. Do not guess a field or map it to an unrelated identifier.
}


def get_identifier_route(kind: str) -> IdentifierRoute:
    try:
        return IDENTIFIER_ROUTES[kind]
    except KeyError:
        raise ValueError(
            f"Searching by {kind} is not configured for the current LMS schema. "
            "The identifier was protected, but no verified database field is available."
        ) from None
