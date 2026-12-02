from dataclasses import dataclass
from time import perf_counter

import httpx
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.database.connection import SessionLocal
from app.llm.ollama_client import ask_ollama
from app.llm.prompt import build_prompt
from app.search.query_builder import execute_search_plan
from app.search.schemas import SearchPlan
from app.search.validator import validate_search_plan
from app.search.value_normalizer import normalize_search_plan


@dataclass(slots=True)
class SearchExecution:
    """Output from one complete natural-language search."""

    plan: SearchPlan
    results: list[dict]
    elapsed_seconds: float


def run_search(user_query: str) -> SearchExecution:
    """Interpret, validate and execute a user query.

    Both the CLI and Streamlit interface call this function so that
    search behaviour and safety checks remain identical.
    """
    cleaned_query = user_query.strip()

    if not cleaned_query:
        raise ValueError("Please enter a search query.")

    started_at = perf_counter()

    # The LLM only creates a structured plan; it never receives database rows.
    prompt = build_prompt(cleaned_query)
    llm_response = ask_ollama(prompt, show_metrics=False)

    # Parse, normalize and validate before opening a database session.
    plan = SearchPlan.model_validate_json(llm_response)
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
