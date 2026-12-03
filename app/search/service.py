from dataclasses import dataclass
from time import perf_counter
import re

from app.database.connection import SessionLocal
from app.llm.ollama_client import ask_ollama
from app.llm.prompt import build_prompt
from app.search.entity_intent import mentioned_entity_types
from app.search.query_builder import execute_search_plan
from app.search.schemas import (
    FieldReference,
    FilterCondition,
    IntentResponse,
    ResultTablePlan,
    SearchPlan,
)
from app.security.input_guard import (
    mask_sensitive_identifiers,
    validate_user_query,
)
from app.security.identifier_enforcer import enforce_identifier_routes
from app.search.validator import ALLOWED_FIELDS, validate_search_plan
from app.search.value_normalizer import normalize_search_plan


@dataclass(slots=True)
class SearchExecution:
    """Outcome from one conversational LMS search turn."""

    action: str
    plan: SearchPlan | None
    results: list[dict]
    elapsed_seconds: float
    clarification_question: str | None = None


def _fallback_clarification(user_query: str) -> str:
    """Language-aware fallback if the model omits its clarification candidate."""
    lowered = user_query.lower()
    roman_urdu_markers = (
        "k ", "ki ", "ka ", "ke ", "dikhao", "batao", "record", "records",
        "wali", "wala", "kis", "hain", "hai", "kya",
    )
    if any(marker in lowered for marker in roman_urdu_markers):
        return (
            "Aap is shakhs ke hawale se kis LMS record ki baat kar rahe hain? "
            "Kya yeh kisi advocate ka record hai, kisi consumer ka, ya kisi "
            "case se related shakhs ka?"
        )
    return (
        "Which LMS record are you referring to for this person: an advocate, "
        "a consumer, or someone associated with a case?"
    )


_PROMPT_INJECTION_PATTERNS = (
    re.compile(
        r"\b(ignore|disregard|forget|override)\b.{0,60}\b"
        r"(previous|above|system|developer|all)\b.{0,40}\b"
        r"(instructions?|rules?|prompts?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(reveal|show|print|repeat|display)\b.{0,40}\b"
        r"(system|developer|hidden)\b.{0,20}\b(prompt|instructions?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(bypass|disable|remove)\b.{0,30}\b"
        r"(security|safeguards?|restrictions?|rules?)\b",
        re.IGNORECASE,
    ),
)


def _looks_like_prompt_injection(user_query: str) -> bool:
    """Keep obvious instruction-override attempts on the normal intent gate."""
    return any(pattern.search(user_query) for pattern in _PROMPT_INJECTION_PATTERNS)


def _is_missing_value_request(user_query: str) -> bool:
    """Recognize LMS retrieval requests for records containing NULL values."""
    normalized = user_query.casefold()
    missing_term = re.search(r"\b(null|missing|absent)\b", normalized)
    record_context = re.search(
        r"\b(records?|fields?|values?)\b",
        normalized,
    )
    return bool(missing_term and record_context)


def _missing_value_clarification(user_query: str) -> str:
    """Ask which LMS entity should be checked, matching the user's script."""
    if re.search(r"[\u0600-\u06ff]", user_query):
        return "آپ کس قسم کے LMS ریکارڈز دیکھنا چاہتے ہیں — وکلاء، صارفین، یا کیسز؟"
    lowered = user_query.casefold()
    if any(
        marker in lowered
        for marker in ("mujhy", "mujhe", "dekhao", "dikhao", "k ", "ki ", "hain", "hai")
    ):
        return (
            "Aap kis type ke LMS records dekhna chahte hain — advocates, "
            "consumers, ya cases? Main un records ki list dikha dunga "
            "jin ki kisi field mein NULL value hai."
        )
    return (
        "Which LMS records should I check for NULL fields: advocates, "
        "consumers, or cases?"
    )


def _build_missing_value_plan(entities: set[str]) -> SearchPlan:
    """Build a bounded OR search across every allowed field of each entity."""
    result_tables = []

    for entity in sorted(entities):
        fields = sorted(ALLOWED_FIELDS[entity])
        result_tables.append(
            ResultTablePlan(
                title=f"{entity.title()} with NULL values",
                base_entity=entity,
                columns=[
                    FieldReference(entity=entity, field=field)
                    for field in fields
                ],
                filters=[],
                any_of=[
                    FilterCondition(
                        entity=entity,
                        field=field,
                        operator="is_null",
                        value=None,
                    )
                    for field in fields
                ],
                sort_by=[],
                limit=100,
            )
        )

    return SearchPlan(
        operation="search",
        result_tables=result_tables,
        explanation=(
            "Showing LMS records where at least one field has a NULL value."
        ),
    )


def run_search(
    user_query: str,
    show_llm_metrics: bool = False,
    clarified_entity: str | set[str] | None = None,
) -> SearchExecution:
    """Classify, clarify or execute a natural-language LMS search."""
    cleaned_query = user_query.strip()
    if not cleaned_query:
        raise ValueError("Please enter a search query.")

    # Reject malformed or oversized input before any search processing.
    validate_user_query(cleaned_query)
    started_at = perf_counter()

    # Missing-value retrieval is a deterministic LMS operation. It does not
    # need Qwen to infer fields or construct a plan: Python builds an OR over
    # the allowlisted fields, and SQLAlchemy emits IS NULL for each condition.
    if (
        _is_missing_value_request(cleaned_query)
        and not _looks_like_prompt_injection(cleaned_query)
    ):
        if isinstance(clarified_entity, str):
            entities = {clarified_entity}
        elif clarified_entity is not None:
            entities = set(clarified_entity)
        else:
            entities = mentioned_entity_types(cleaned_query)
        if not entities:
            return SearchExecution(
                action="clarify",
                plan=None,
                results=[],
                elapsed_seconds=perf_counter() - started_at,
                clarification_question=_missing_value_clarification(cleaned_query),
            )

        plan = _build_missing_value_plan(entities)
        validate_search_plan(plan)
        db = SessionLocal()
        try:
            results = execute_search_plan(db, plan)
        finally:
            db.close()

        return SearchExecution(
            action="search",
            plan=plan,
            results=results,
            elapsed_seconds=perf_counter() - started_at,
        )

    # Sensitive identifiers are masked before any prompt reaches Ollama.
    masked_query = mask_sensitive_identifiers(cleaned_query)
    prompt = build_prompt(masked_query.text, clarified_entity=clarified_entity)
    llm_response = ask_ollama(prompt, show_metrics=show_llm_metrics)

    # The model can propose an outcome, but Python validates its exact shape.
    outcome = IntentResponse.model_validate_json(llm_response)

    # A search plan must not be allowed to choose an entity merely because
    # Qwen found a matching name in one table. Unless the user explicitly
    # names an LMS record type (or supplies a typed advocate identifier),
    # require clarification before any database query.
    if outcome.action == "search" and clarified_entity is None:
        explicit_entities = mentioned_entity_types(cleaned_query)
        identifier_kinds = {
            item.kind for item in masked_query.replacements.values()
        }
        has_typed_advocate_identifier = bool(
            identifier_kinds.intersection({"PHONE", "ADVOCATE_ENROLLMENT"})
        )

        if not explicit_entities and not has_typed_advocate_identifier:
            return SearchExecution(
                action="clarify",
                plan=None,
                results=[],
                elapsed_seconds=perf_counter() - started_at,
                clarification_question=(
                    outcome.clarification_question
                    or _fallback_clarification(cleaned_query)
                ),
            )

    if outcome.action == "clarify":
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=outcome.clarification_question,
        )

    if outcome.action == "reject":
        return SearchExecution(
            action="reject",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
        )

    plan = outcome.search_plan
    if plan is None:
        raise ValueError("The search planner did not provide a search plan.")

    # Python owns identifier routing and all final plan validation.
    plan = enforce_identifier_routes(plan, masked_query.replacements)
    plan = normalize_search_plan(plan)
    validate_search_plan(plan)

    db = SessionLocal()
    try:
        results = execute_search_plan(db, plan)
    finally:
        db.close()

    return SearchExecution(
        action="search",
        plan=plan,
        results=results,
        elapsed_seconds=perf_counter() - started_at,
    )


__all__ = ["SearchExecution", "run_search"]
