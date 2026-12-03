"""Deterministic detection of explicitly named LMS record types."""

import re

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
    "consumer": (
        "consumer",
        "consumers",
        "customer",
        "customers",
    ),
    "case": (
        "case",
        "cases",
        "muqadma",
        "muqadmay",
        "muqadme",
    ),
}


def mentioned_entity_types(query: str) -> set[str]:
    """Return LMS entity types explicitly named by the user.

    This does not infer an entity from a person's name or from the LLM's
    proposed plan. It only recognizes explicit record-type terminology.
    """
    normalized = query.casefold()
    found = set()

    for entity, terms in _ENTITY_TERMS.items():
        for term in terms:
            if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", normalized):
                found.add(entity)
                break

    return found


__all__ = ["mentioned_entity_types"]
