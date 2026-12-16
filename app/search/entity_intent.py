"""Deterministic detection of explicitly named LMS record types."""

import re

from app.core.config import settings

_ENTITY_TERMS = {
    "advocate": (
        "advocate",
        "advocates",
        "lawyer",
        "lawyers",
        "wakeel",
        "wakil",
        "vakeel",
    ),
    "case": (
        "case", "cases", "muqadma", "muqadmay", "muqadme",
    ),
    "consumer": ("consumer", "consumers", "customer", "customers"),
    "case_proceeding": (
        "proceeding", "proceedings", "hearing", "hearings", "karwai", "karwaiyan",
    ),
    "direction_case": (
        "direction case", "direction cases", "court direction", "court directions",
        "writ petition", "writ petitions",
    ),
}

_ORACLE_ENTITY_TERMS = {
    "tariff": ("tariff", "tariffs"),
    "advocate_payment": (
        "advocate payment", "advocate payments", "advocate fee", "advocate fees",
        "non-panel advance", "non-panel advances", "monthly payment due",
        "monthly payments due",
    ),
    "direction_case_action": (
        "direction case action", "direction case actions",
        "compliance action", "compliance actions",
    ),
    "court_clerk": (
        "court clerk", "court clerks", "clerk info", "clerk compliance",
        "clerk report", "court clerk report",
    ),
    "court_clerk_designation": (
        "court clerk designation", "court clerk designations",
        "clerk designation", "clerk designations",
    ),
    "court": ("courts", "court list", "court details", "add court"),
    "office": (
        "office", "offices", "party office", "party offices",
        "office-wise", "office wise",
    ),
    "office_address": ("office address", "office addresses"),
    "area_of_practice": ("area of practice", "areas of practice"),
}


def mentioned_entity_types(query: str) -> set[str]:
    """Return LMS entity types explicitly named by the user.

    This does not infer an entity from a person's name or from the LLM's
    proposed plan. It only recognizes explicit record-type terminology.
    """
    normalized = query.casefold()
    found = set()
    entity_terms = dict(_ENTITY_TERMS)
    if settings.database_type == "oracle":
        entity_terms.pop("consumer", None)
        entity_terms.update(_ORACLE_ENTITY_TERMS)

    for entity, terms in entity_terms.items():
        for term in terms:
            if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", normalized):
                found.add(entity)
                break

    return found


__all__ = ["mentioned_entity_types"]
