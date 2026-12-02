"""Mask sensitive identifiers before sending user text to the LLM."""

from dataclasses import dataclass
import re

from app.search.schemas import SearchPlan


# Scope is intentionally limited to recognizable Pakistani CNICs and
# mobile numbers. Extend only when actual LMS identifier formats are known.
_SENSITIVE_IDENTIFIER_PATTERN = re.compile(
    r"(?<!\\d)(?:"
    r"\\d{5}-\\d{7}-\\d|\\d{13}"
    r"|03\\d{2}[- ]?\\d{7}"
    r"|\\+?92[- ]?3\\d{2}[- ]?\\d{7}"
    r")(?!\\d)"
)


@dataclass(frozen=True, slots=True)
class MaskedQuery:
    """LLM-safe query text and request-scoped identifier replacements."""

    text: str
    replacements: dict[str, str]


def mask_sensitive_identifiers(query: str) -> MaskedQuery:
    """Replace recognizable CNIC/mobile values with opaque placeholders."""
    replacements: dict[str, str] = {}

    def replace_match(match: re.Match[str]) -> str:
        token = f"__SENSITIVE_{len(replacements) + 1}__"
        replacements[token] = match.group(0)
        return token

    masked_text = _SENSITIVE_IDENTIFIER_PATTERN.sub(replace_match, query)
    return MaskedQuery(text=masked_text, replacements=replacements)


def restore_sensitive_identifiers(
    plan: SearchPlan,
    replacements: dict[str, str],
) -> SearchPlan:
    """Restore original values only in validated-plan filter values.

    Every masked identifier must be represented in at least one filter value.
    If the model drops or changes a placeholder, fail closed rather than run
    a potentially incorrect search.
    """
    if not replacements:
        return plan

    used_tokens: set[str] = set()

    def restore_value(value):
        if isinstance(value, str):
            for token, original in replacements.items():
                if token in value:
                    used_tokens.add(token)
                    value = value.replace(token, original)
            return value

        if isinstance(value, list):
            return [restore_value(item) for item in value]

        return value

    for table in plan.result_tables:
        for condition in table.filters:
            condition.value = restore_value(condition.value)

    missing_tokens = set(replacements) - used_tokens
    if missing_tokens:
        raise ValueError(
            "I could not safely interpret one or more sensitive identifiers. "
            "Please rephrase your search and try again."
        )

    # The explanation is user-facing; do not expose internal placeholders.
    plan.explanation = restore_value(plan.explanation)
    return plan
