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
        "non-panel advances",
        "non panel advances",
        "advocate fees and advances",
    ),
    "case": (
        "case", "cases", "muqadma", "muqadmay", "muqadme",
    ),
    "consumer": ("consumer", "consumers", "customer", "customers"),
    "case_proceeding": (
        "proceeding", "proceedings", "hearing", "hearings", "daily diary",
        "karwai", "karwaiyan",
    ),
    "direction_case": (
        "direction case", "direction cases", "court direction", "court directions",
        "writ petition", "writ petitions",
    ),
}

_ORACLE_ENTITY_TERMS = {
    "tariff": ("tariff", "tariffs", "tariff code", "tariff reference"),
    "advocate_payment": (
        "advocate payment", "advocate payments", "fee payment",
        "fee payments", "monthly payments due",
    ),
    "direction_case_action": (
        "direction case action", "direction case actions",
        "compliance action", "compliance actions",
    ),
    "court_clerk": ("court clerk", "court clerks", "clerk", "clerks"),
    "court": ("court records", "court list", "courts", "add court", "court details"),
    "office_address": (
        "office address", "office addresses", "party office address",
        "party office addresses",
    ),
    "office": ("office records", "office list", "offices"),
    "area_of_practice": (
        "area of practice", "areas of practice", "practice area",
        "practice areas",
    ),
    "party_office": (
        "party office", "party offices",
    ),
    "party_office_instruction": (
        "party office instruction", "party office instructions",
    ),
    "multi_office_case": (
        "multi office case", "multi office cases",
    ),
    "counsel_engagement": (
        "counsel engagement", "counsel engagements",
    ),
    "case_approval": (
        "case approval", "case approvals", "case approval records",
    ),
    "decision": (
        "decision records", "case decision records",
    ),
    "case_status": (
        "case status lookup", "case status list", "case statuses",
    ),
    "nature_of_case": (
        "nature of case", "nature of cases",
    ),
    "nature_of_dispute": (
        "nature of dispute", "nature of disputes",
    ),
}


def mentioned_entity_types(
    query: str, database_type: str | None = None
) -> set[str]:
    """Return LMS record types explicitly named by the user.

    This does not infer an entity from a person's name or from the LLM's
    proposed plan. It only recognizes explicit record-type terminology.
    """
    normalized = query.casefold()
    found = set()
    entity_terms = dict(_ENTITY_TERMS)
    if (database_type or settings.database_type) == "oracle":
        entity_terms.update(_ORACLE_ENTITY_TERMS)

    matches = {}
    for entity, terms in entity_terms.items():
        spans = []
        for term in terms:
            spans.extend(
                match.span()
                for match in re.finditer(
                    rf"(?<!\w){re.escape(term)}(?!\w)",
                    normalized,
                )
            )
        if spans:
            matches[entity] = spans

    for entity, spans in matches.items():
        if entity == "case":
            spans = [
                (start, end)
                for start, end in spans
                if not any(
                    phrase_start <= start and end <= phrase_end
                    for phrase in ("case attachment", "case attachments")
                    for phrase_start, phrase_end in (
                        match.span()
                        for match in re.finditer(
                            rf"(?<!\\w){re.escape(phrase)}(?!\\w)",
                            normalized,
                        )
                    )
                )
            ]
        if any(
            not any(
                other_entity != entity
                and other_start <= start
                and end <= other_end
                and (other_start, other_end) != (start, end)
                for other_entity, other_spans in matches.items()
                for other_start, other_end in other_spans
            )
            for start, end in spans
        ):
            found.add(entity)

    return found


__all__ = ["mentioned_entity_types"]
