from dataclasses import dataclass
from time import perf_counter

from app.database.connection import SessionLocal
from app.llm.ollama_client import ask_ollama
from app.llm.prompt import build_prompt
from app.search.entity_intent import mentioned_entity_types
from app.search.query_builder import execute_search_plan
from app.search.schemas import IntentResponse, SearchPlan
from app.security.input_guard import (
    mask_sensitive_identifiers,
    validate_user_query,
)
from app.security.identifier_enforcer import enforce_identifier_routes
from app.search.validator import validate_search_plan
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


def run_search(
    user_query: str,
    show_llm_metrics: bool = False,
    clarified_entity: str | None = None,
) -> SearchExecution:
    """Classify, clarify or execute a natural-language LMS search."""
    cleaned_query = user_query.strip()
    if not cleaned_query:
        raise ValueError("Please enter a search query.")

    # Reject malformed or oversized input before an LLM call.
    validate_user_query(cleaned_query)
    started_at = perf_counter()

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
