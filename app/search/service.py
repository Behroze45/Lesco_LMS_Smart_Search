from dataclasses import dataclass
from time import perf_counter

from app.database.connection import SessionLocal
from app.llm.ollama_client import ask_ollama
from app.llm.prompt import build_prompt
from app.search.query_builder import execute_search_plan
from app.search.schemas import SearchPlan
from app.security.input_guard import (
    mask_sensitive_identifiers,
    restore_sensitive_identifiers,
)
from app.security.plan_guard import validate_sensitive_identifier_usage
from app.search.validator import validate_search_plan
from app.search.value_normalizer import normalize_search_plan


@dataclass(slots=True)
class SearchExecution:
    """Output from one complete natural-language search."""

    plan: SearchPlan
    results: list[dict]
    elapsed_seconds: float


def run_search(
    user_query: str,
    show_llm_metrics: bool = False,
) -> SearchExecution:
    """Interpret, validate and execute a user query.

    Both the CLI and Streamlit interface call this function so that
    search behaviour and safety checks remain identical.
    """
    cleaned_query = user_query.strip()

    if not cleaned_query:
        raise ValueError("Please enter a search query.")

    started_at = perf_counter()

    # Sensitive identifiers are removed before prompt construction.
    # Original values stay in request-scoped Python memory only.
    masked_query = mask_sensitive_identifiers(cleaned_query)
    prompt = build_prompt(masked_query.text)
    llm_response = ask_ollama(
        prompt,
        show_metrics=show_llm_metrics,
    )

    # Parse the model output, validate identifier routing while values are
    # still opaque, then restore values for deterministic DB execution.
    plan = SearchPlan.model_validate_json(llm_response)
    validate_sensitive_identifier_usage(plan, masked_query.replacements)
    plan = restore_sensitive_identifiers(plan, masked_query.replacements)
    plan = normalize_search_plan(plan)
    validate_search_plan(plan)

    db = SessionLocal()
    try:
        results = execute_search_plan(db, plan)
    finally:
        db.close()

    return SearchExecution(
        plan=plan,
        results=results,
        elapsed_seconds=perf_counter() - started_at,
    )


__all__ = ["SearchExecution", "run_search"]
