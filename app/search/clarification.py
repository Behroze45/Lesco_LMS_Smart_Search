"""Utilities for preserving multi-turn LMS clarification context."""

from typing import Any


def extend_clarification_context(
    previous_turn: dict[str, Any],
    answer: str,
) -> tuple[dict[str, Any], str]:
    """Append an answer while retaining the first query across follow-up turns."""
    cleaned_answer = answer.strip()
    if not cleaned_answer:
        raise ValueError("Clarification answer cannot be empty.")

    response = previous_turn.get("response", {})
    if response.get("action") != "clarify":
        raise ValueError("The previous turn is not awaiting clarification.")

    stored_context = response.get("clarification_context")
    if stored_context is None:
        original_query = previous_turn.get("query", "").strip()
        answers: list[str] = []
    else:
        if not isinstance(stored_context, dict):
            raise ValueError("Stored clarification context is invalid.")
        original_query = stored_context.get("original_query", "").strip()
        stored_answers = stored_context.get("answers", [])
        if not isinstance(stored_answers, list) or not all(
            isinstance(item, str) for item in stored_answers
        ):
            raise ValueError("Stored clarification answers are invalid.")
        answers = list(stored_answers)

    if not original_query:
        raise ValueError("The original search query is missing.")

    answers.append(cleaned_answer)
    combined = "\n".join(answers)
    if len(combined) > 500:
        raise ValueError("Please keep clarification answers within 500 characters.")
    context = {"original_query": original_query, "answers": answers}
    return context, combined


__all__ = ["extend_clarification_context"]
