import re
from dataclasses import dataclass
from time import perf_counter

from app.core.config import settings
from app.data_access.interfaces import DataAccess
from app.llm.ollama_client import ask_ollama
from app.llm.prompt import build_prompt
from app.search.entity_intent import mentioned_entity_types
from app.search.schemas import (
    FieldReference,
    FilterCondition,
    IntentResponse,
    ResultTablePlan,
    SearchPlan,
)
from app.search.validator import (
    DISPLAYABLE_FIELDS,
    FILTERABLE_FIELDS,
    validate_search_plan,
)
from app.search.value_normalizer import normalize_search_plan
from app.security.identifier_enforcer import enforce_identifier_routes
from app.security.input_guard import (
    mask_sensitive_identifiers,
    validate_user_query,
)


@dataclass(slots=True)
class SearchExecution:
    """Outcome from one conversational LMS search turn."""

    action: str
    plan: SearchPlan | None
    results: list[dict]
    elapsed_seconds: float
    clarification_question: str | None = None


def _query_language(user_query: str) -> str:
    """Determine the response language from script and meaningful Urdu tokens."""
    if re.search(r"[\u0600-\u06ff]", user_query):
        return "urdu"
    roman_urdu_tokens = {
        "aap", "ap", "mujhe", "mujhy", "mujhay", "dikhao", "dekhao",
        "batao", "chahiye", "hain", "hai", "kya", "ka", "ki", "ke",
        "wala", "wali", "walay", "saary", "sab", "teeno", "kro", "karain",
    }
    words = set(re.findall(r"\b[\w]+\b", user_query.casefold()))
    return "roman_urdu" if words.intersection(roman_urdu_tokens) else "english"


def _clarification_subject(user_query: str) -> str:
    """Extract a short subject after common natural-language reference phrases."""
    match = re.search(
        r"\b(?:for|about|named)\s+(.+?)\s*[?.!]*$",
        user_query.strip(),
        re.IGNORECASE,
    )
    if match:
        subject = match.group(1).strip(" \"'.,?!")
        if subject and len(subject) <= 100:
            return subject
    return "this person"


def _fallback_clarification(user_query: str) -> str:
    """Create a clarification in the language used by the original request."""
    language = _query_language(user_query)
    subject = _clarification_subject(user_query)
    if language == "urdu":
        return (
            f"آپ {subject} کے بارے میں کس قسم کا LMS ریکارڈ چاہتے ہیں؟ "
            "کیا یہ کسی وکیل، صارف، یا کسی کیس سے متعلق ہے؟"
        )
    if language == "roman_urdu":
        return (
            f"Aap {subject} ke hawale se kis LMS record ki baat kar rahe hain? "
            "Kya yeh advocate, consumer, ya kisi case se related record hai?"
        )
    return (
        f"Are you asking about {subject} as an advocate, a consumer, "
        "or someone associated with a case?"
    )


def _clarification_in_query_language(
    user_query: str,
    candidate: str | None,
) -> str:
    """Keep model-generated clarification only when it matches the query language."""
    language = _query_language(user_query)
    if candidate and _query_language(candidate) == language:
        return candidate
    return _fallback_clarification(user_query)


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


def is_missing_value_request(user_query: str) -> bool:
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


def _build_civil_cases_with_advocates_plan() -> SearchPlan:
    """Build a deterministic joined search for Civil cases and their advocates."""
    columns = [
        *[
            FieldReference(entity="case", field=field)
            for field in sorted(DISPLAYABLE_FIELDS["case"])
        ],
        *[
            FieldReference(entity="advocate", field=field)
            for field in sorted(DISPLAYABLE_FIELDS["advocate"])
        ],
    ]
    return SearchPlan(
        operation="search",
        result_tables=[
            ResultTablePlan(
                title="Civil Cases and Allocated Advocates",
                base_entity="case",
                columns=columns,
                filters=[
                    FilterCondition(
                        entity="case",
                        field="category",
                        operator="equals",
                        value="Civil",
                    )
                ],
                any_of=[],
                sort_by=[],
                limit=settings.query_default_limit,
            )
        ],
        explanation=(
            "Showing all Civil cases with the details of their allocated advocates."
        ),
    )


def _is_civil_cases_with_advocates_request(user_query: str) -> bool:
    """Recognize an explicit Civil-case request that also asks for advocates."""
    civil_category = re.search(\n        r"\b(?:civil|diwani)\b|دیوانی", user_query, re.IGNORECASE\n    )
    case_entity = re.search(
        r"\b(?:cases?|muqadmay|muqadma)\b|کیس(?:ز|وں)?",
        user_query,
        re.IGNORECASE,
    )
    advocate_entity = bool(\n        mentioned_entity_types(user_query).intersection({"advocate"})\n    )
    advocate_entity = advocate_entity or bool(
        re.search(r"وکیل|وکلاء", user_query)
    )
    return bool(civil_category and case_entity and advocate_entity)


def _build_missing_value_plan(entities: set[str]) -> SearchPlan:
    """Build a bounded OR search across every allowed field of each entity."""
    result_tables = []

    for entity in sorted(entities):
        fields = sorted(FILTERABLE_FIELDS[entity])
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
                limit=settings.query_default_limit,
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
    *,
    data_access: DataAccess,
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
    # the allowlisted fields, and the injected data-access adapter executes it.
    if (
        is_missing_value_request(cleaned_query)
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

        supported_entities = {"advocate", "consumer", "case"}
        if not entities.issubset(supported_entities):
            raise ValueError("Unsupported LMS entity selection.")

        plan = _build_missing_value_plan(entities)
        validate_search_plan(plan)
        results = data_access.execute_search(plan)

        return SearchExecution(
            action="search",
            plan=plan,
            results=results,
            elapsed_seconds=perf_counter() - started_at,
        )

    # This request is fully specified by the user: Civil cases plus their
    # allocated advocates. Build the supported case-advocate join in Python
    # instead of allowing an unnecessary LLM clarification to block it.
    if (
        clarified_entity is None
        and not _looks_like_prompt_injection(cleaned_query)
        and _is_civil_cases_with_advocates_request(cleaned_query)
    ):
        plan = _build_civil_cases_with_advocates_plan()
        validate_search_plan(plan)
        results = data_access.execute_search(plan)
        return SearchExecution(
            action="search",
            plan=plan,
            results=results,
            elapsed_seconds=perf_counter() - started_at,
        )

    # Sensitive identifiers are masked before any prompt reaches Ollama.
    masked_query = mask_sensitive_identifiers(cleaned_query)
    prompt_entity = clarified_entity
    if isinstance(prompt_entity, set):
        if len(prompt_entity) != 1:
            raise ValueError("Select exactly one LMS entity for this search.")
        prompt_entity = next(iter(prompt_entity))
    prompt = build_prompt(
        masked_query.text,
        clarified_entity=prompt_entity,
        response_language=_query_language(cleaned_query),
    )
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
                clarification_question=_clarification_in_query_language(
                    cleaned_query,
                    outcome.clarification_question,
                ),
            )

    if outcome.action == "clarify":
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=_clarification_in_query_language(
                cleaned_query,
                outcome.clarification_question,
            ),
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

    # A clarification answer is an explicit user constraint. Do not let the
    # model silently switch to another entity or add unrelated result tables.
    if clarified_entity is not None:
        selected_entities = (
            {clarified_entity}
            if isinstance(clarified_entity, str)
            else set(clarified_entity)
        )
        if len(selected_entities) != 1:
            raise ValueError("Select exactly one LMS entity for this search.")
        selected_entity = next(iter(selected_entities))
        if selected_entity not in {"advocate", "consumer", "case"}:
            raise ValueError("Unsupported clarified LMS entity.")
        if any(
            table.base_entity != selected_entity
            for table in plan.result_tables
        ):
            raise ValueError(
                "The search plan did not follow your selected LMS record type. "
                "Please try the clarification again."
            )

    # Python owns identifier routing and all final plan validation.
    plan = enforce_identifier_routes(plan, masked_query.replacements)
    plan = normalize_search_plan(plan)
    validate_search_plan(plan)

    results = data_access.execute_search(plan)

    return SearchExecution(
        action="search",
        plan=plan,
        results=results,
        elapsed_seconds=perf_counter() - started_at,
    )


__all__ = ["SearchExecution", "run_search"]
