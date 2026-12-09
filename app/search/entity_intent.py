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

    for entity, terms in entity_terms.items():
        for term in terms:
            if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", normalized):
                found.add(entity)
                break

    return found


__all__ = ["mentioned_entity_types"]
