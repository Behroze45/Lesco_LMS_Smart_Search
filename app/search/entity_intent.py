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
    "consumer": ("consumer", "consumers", "customer", "customers", "customer id", "consumer id"),
    "case_proceeding": (
        "proceeding", "proceedings", "hearing", "hearings", "karwai", "karwaiyan",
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
    "court": ("court records", "court list", "courts"),
    "office_address": (
        "office address", "office addresses", "party office address",
        "party office addresses",
    ),
    "office": ("office records", "office list", "offices"),
    "area_of_practice": (
        "area of practice", "areas of practice", "practice area",
        "practice areas",
    ),
    "party_office": ("party office", "party offices", "party office records"),
    "party_office_instruction": (
        "party office instructions", "office instructions", "instruction records",
    ),
    "multi_office_case": (
        "multi office case", "multi office cases", "multiple office cases",
    ),
    "cibs_deferment": (
        "cibs deferment", "cibs deferments", "cibs reference", "cibs customer id", "deferment", "deferments",
    ),
    "cibs_deferment_withdrawal": (
        "cibs withdrawal", "cibs withdrawals", "deferment withdrawal",
        "deferment withdrawals", "withdrawal records",
    ),
    "cibs_user": ("cibs user", "cibs users"),
    "counsel_engagement": (
        "counsel engagement", "counsel engagements", "engagement records",
    ),
    "case_approval": ("case approval", "case approvals", "approval records"),
    "fir_detection": (
        "FIR detection", "FIR detections", "theft detection", "theft detections",
    ),
    "subdivision_hierarchy": (
        "subdivision hierarchy", "circle division subdivision", "subdivision lookup",
        "circle lookup", "division lookup",
    ),



}


def mentioned_entity_types(query: str) -> set[str]:
    """Return LMS record types explicitly named by the user.

    This does not infer an entity from a person's name or from the LLM's
    proposed plan. It only recognizes explicit record-type terminology.
    """
    normalized = query.casefold()
    found = set()
    entity_terms = dict(_ENTITY_TERMS)
    if settings.database_type == "oracle":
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
