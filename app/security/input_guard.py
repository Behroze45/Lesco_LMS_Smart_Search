"""Mask sensitive identifiers before sending user text to the LLM."""

from dataclasses import dataclass
import re
from typing import Literal

from app.search.schemas import SearchPlan

IdentifierKind = Literal["PHONE", "CNIC", "ADVOCATE_ENROLLMENT"]

# Convert Urdu/Arabic-Indic digits to ASCII before detection and DB matching.
_DIGIT_TRANSLATION = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)

_IDENTIFIER_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    r"(?P<CNIC>\d{5}[- ]?\d{7}[- ]?\d|\d{13})"
    r"|(?P<PHONE>03\d{2}[- ]?\d{7}"
    r"|\+?92[- ]?3\d{2}[- ]?\d{7})"
    r"|(?P<ADVOCATE_ENROLLMENT>ADV-\d+)"
    r")(?![A-Za-z0-9])",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class SensitiveIdentifier:
    """A detected identifier retained only in request-scoped Python memory."""

    kind: IdentifierKind
    value: str


@dataclass(frozen=True, slots=True)
class MaskedQuery:
    """LLM-safe query text and request-scoped identifier replacements."""

    text: str
    replacements: dict[str, SensitiveIdentifier]


MAX_QUERY_LENGTH = 2000


def validate_user_query(query: str) -> None:
    """Reject oversized input and non-printing control characters."""
    if not isinstance(query, str):
        raise TypeError("Search query must be text.")
    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError(
            f"Search query is too long. Maximum length is {MAX_QUERY_LENGTH} characters."
        )
    if any(ord(char) < 32 and char not in "\\n\\t" for char in query):
        raise ValueError("Search query contains unsupported control characters.")


def mask_sensitive_identifiers(query: str) -> MaskedQuery:
    """Replace recognized contact, CNIC and advocate-enrollment identifiers with typed tokens."""
    normalized_query = query.translate(_DIGIT_TRANSLATION)
    replacements: dict[str, SensitiveIdentifier] = {}

    def replace_match(match: re.Match[str]) -> str:
        if match.group("CNIC") is not None:
            kind = "CNIC"
        elif match.group("PHONE") is not None:
            kind = "PHONE"
        else:
            kind = "ADVOCATE_ENROLLMENT"

        token = f"__{kind}_{sum(item.kind == kind for item in replacements.values()) + 1}__"
        original_value = match.group(0)
        # Enrollment identifiers are stored canonically in uppercase.
        db_value = (
            original_value.upper()
            if kind == "ADVOCATE_ENROLLMENT"
            else original_value
        )
        replacements[token] = SensitiveIdentifier(
            kind=kind,
            value=db_value,
        )
        return token

    masked_text = _IDENTIFIER_PATTERN.sub(replace_match, normalized_query)
    return MaskedQuery(text=masked_text, replacements=replacements)


def restore_sensitive_identifiers(
    plan: SearchPlan,
    replacements: dict[str, SensitiveIdentifier],
) -> SearchPlan:
    """Restore original values only after plan_guard validates their routing."""
    if not replacements:
        return plan

    def restore_value(value):
        if isinstance(value, str):
            # Only exact token values are restored; embedded or altered tokens
            # are rejected by validate_sensitive_identifier_usage first.
            return replacements[value].value if value in replacements else value

        if isinstance(value, list):
            return [restore_value(item) for item in value]

        return value

    for table in plan.result_tables:
        for condition in table.filters:
            condition.value = restore_value(condition.value)

    return plan


__all__ = [
    "MaskedQuery",
    "SensitiveIdentifier",
    "mask_sensitive_identifiers",
    "validate_user_query",
    "restore_sensitive_identifiers",
]
