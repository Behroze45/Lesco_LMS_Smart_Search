"""Explicit routing from detected identifier types to searchable LMS fields.

Routes are selected by Python after the LLM returns a plan. The original
identifier values are masked before the LLM call and restored only into the
exact approved field condition after route validation.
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

ORACLE_IDENTIFIER_ROUTES: dict[str, IdentifierRoute] = {
    "PHONE": IdentifierRoute(entity="advocate", field="contact_no"),
    "CNIC": IdentifierRoute(entity="advocate", field="cnic"),
    "NTN": IdentifierRoute(entity="advocate", field="ntn"),
    "EMAIL": IdentifierRoute(entity="advocate", field="email"),
    "BANK_ACCOUNT": IdentifierRoute(entity="advocate", field="bank_account_no"),
    "IP_ADDRESS": IdentifierRoute(entity="case", field="ip_address"),
    "CONSUMER_REFERENCE": IdentifierRoute(entity="consumer", field="reference_number"),
    "CONSUMER_PHONE": IdentifierRoute(entity="consumer", field="contact_no"),
    "CIBS_REFERENCE": IdentifierRoute(entity="cibs_deferment", field="reference_number"),
    "CONSUMER_ID": IdentifierRoute(entity="consumer", field="customer_id"),
    "CONSUMER_ADDRESS": IdentifierRoute(entity="consumer", field="address"),
    "CIBS_CUSTOMER_ID": IdentifierRoute(entity="cibs_deferment", field="customer_id"),
    "FIR_CUSTOMER_ID": IdentifierRoute(entity="fir_detection", field="customer_id"),
}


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
