"""Mask sensitive identifiers and reject malformed search input before LLM use."""

import re
from dataclasses import dataclass
from typing import Literal

from app.search.schemas import SearchPlan

IdentifierKind = Literal["PHONE", "CNIC", "NTN", "EMAIL", "ADVOCATE_ENROLLMENT", "BANK_ACCOUNT", "IP_ADDRESS", "CONSUMER_REFERENCE", "CONSUMER_PHONE", "CIBS_REFERENCE", "CONSUMER_ID", "CIBS_CUSTOMER_ID", "CONSUMER_ADDRESS", "FIR_CUSTOMER_ID"]

# Convert Urdu/Arabic-Indic digits to ASCII before detection and DB matching.
_DIGIT_TRANSLATION = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)

_IDENTIFIER_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    r"(?P<IP_ADDRESS>(?<![0-9.])(?:\d{1,3}\.){3}\d{1,3}(?![0-9.]))"
    r"|(?P<BANK_ACCOUNT>PK\d{2}[A-Z0-9]{4}\d{16})"
    r"|(?P<CNIC>\d{5}[- ]?\d{7}[- ]?\d|\d{13})"
    r"|(?P<PHONE>03\d{2}[- ]?\d{7}"
    r"|\+?92[- ]?3\d{2}[- ]?\d{7})"
    r"|(?P<ADVOCATE_ENROLLMENT>ADV-\d+)"
    r"|(?P<EMAIL>[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,})"
    r")(?![A-Za-z0-9])",
    re.IGNORECASE,
)

_NTN_CONTEXT_PATTERN = re.compile(
    r"\bNTN\s*(?:number|no\.?|#)?\s*[:#-]?\s*"
    r"(?P<value>\d{7}(?:-\d{1,2})?)(?![A-Za-z0-9])",
    re.IGNORECASE,
)

# Bank-account values are masked only when labelled, unless they use the
# unambiguous Pakistani IBAN format above.
_BANK_ACCOUNT_CONTEXT_PATTERN = re.compile(
    r"\b(?:bank\s+account|account\s+number|account\s+no\.?|iban)\s*"
    r"(?:number|no\.?|#)?\s*[:#-]?\s*"
    r"(?P<value>(?:PK\d{2}[A-Z0-9]{4}\d{16}|\d{10,24}))(?![A-Za-z0-9])",
    re.IGNORECASE,
)

# A plain numeric value is treated as an enrollment identifier only when the
# user explicitly labels it. Unlabelled numbers remain untouched/ambiguous.
_ENROLLMENT_CONTEXT_PATTERN = re.compile(
    r"\b(?:enrollment|enrolment)\s*(?:number|no\.?|#)\s*[:#-]?\s*"
    r"(?P<value>\d+)(?![A-Za-z0-9])",
    re.IGNORECASE,
)

_FIR_CUSTOMER_ID_CONTEXT_PATTERN = re.compile(
    r"\\b(?:FIR|theft)\\s+customer\\s+(?:ID|number|no\\.?|#)\\s*[:#-]?\\s*(?P<value>\\d{1,20})(?![A-Za-z0-9])",
    re.IGNORECASE,
)

_CIBS_CUSTOMER_ID_CONTEXT_PATTERN = re.compile(
    r"\bCIBS\s+customer\s+(?:ID|number|no\.?|#)\s*[:#-]?\s*(?P<value>\d{1,20})(?![A-Za-z0-9])",
    re.IGNORECASE,
)

_CONSUMER_ID_CONTEXT_PATTERN = re.compile(
    r"\b(?:consumer|customer)\s+(?:ID|number|no\.?|#)\s*[:#-]?\s*(?P<value>\d{1,20})(?![A-Za-z0-9])",
    re.IGNORECASE,
)

_CIBS_REFERENCE_CONTEXT_PATTERN = re.compile(
    r"\b(?:CIBS(?:\s+deferment)?|deferment)\s+(?:consumer\s+)?(?:reference|ref)\s*(?:number|no\.?|#)?\s*[:#-]?\s*"
    r"(?P<value>\d{10,20})(?![A-Za-z0-9])",
    re.IGNORECASE,
)

_CONSUMER_ADDRESS_CONTEXT_PATTERN = re.compile(
    r"\b(?:consumer|customer)\s+(?:with\s+)?address\s*(?:is\s+)?[:#-]?\s*"
    r"(?P<value>.+?)(?=\s+(?:and|with|where|for|whose|having)\b|[;?]|$)",
    re.IGNORECASE,
)

_CONSUMER_REFERENCE_CONTEXT_PATTERN = re.compile(
    r"\b(?:consumer|customer)\s+(?:with\s+)?(?:reference|ref)\s*(?:number|no\.?|#)?\s*[:#-]?\s*"
    r"(?P<value>\d{10,20})(?![A-Za-z0-9])",
    re.IGNORECASE,
)

_CONSUMER_PHONE_CONTEXT_PATTERN = re.compile(
    r"\b(?:consumer|customer)\s+(?:with\s+)?(?:contact|phone|mobile)\s*(?:number|no\.?|#)?\s*[:#-]?\s*"
    r"(?P<value>\+?\d[\d\s()\-]{6,18}\d)(?![A-Za-z0-9])",
    re.IGNORECASE,
)

# This product accepts natural-language search, not SQL fragments. Detect
# common tautology, UNION, statement-stacking and SQL-comment payloads before
# the query reaches the LLM. A plain apostrophe is deliberately not rejected.
_SQL_INJECTION_PATTERNS = (
    re.compile(
        r"""['"]\s*OR\s+['"]?\s*\d+['"]?\s*=\s*['"]?\s*\d+""",
        re.IGNORECASE,
    ),
    re.compile(r"\bOR\s+\d+\s*=\s*\d+", re.IGNORECASE),
    re.compile(r"\bUNION\s+(?:ALL\s+)?SELECT\b", re.IGNORECASE),
    re.compile(
        r";\s*(?:DROP|DELETE|UPDATE|INSERT|ALTER|TRUNCATE|CREATE)\b",
        re.IGNORECASE,
    ),
    re.compile(r"--|/\*|\*/", re.IGNORECASE),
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
    """Reject oversized, malformed, or SQL-injection-like input before LLM use."""
    if not isinstance(query, str):
        raise TypeError("Search query must be text.")
    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError(
            f"Search query is too long. Maximum length is {MAX_QUERY_LENGTH} characters."
        )
    if any(ord(char) < 32 and char not in "\n\r\t" for char in query):
        raise ValueError("Search query contains unsupported control characters.")

    if any(pattern.search(query) for pattern in _SQL_INJECTION_PATTERNS):
        raise ValueError(
            "Search request contains SQL syntax or an injection pattern and was rejected. "
            "Please describe the records you want to find in natural language."
        )


def mask_sensitive_identifiers(query: str) -> MaskedQuery:
    """Replace recognized contact, CNIC and advocate-enrollment identifiers with typed tokens."""
    normalized_query = query.translate(_DIGIT_TRANSLATION)
    replacements: dict[str, SensitiveIdentifier] = {}

    def add_replacement(kind: IdentifierKind, original_value: str) -> str:
        token = f"__{kind}_{sum(item.kind == kind for item in replacements.values()) + 1}__"
        # Enrollment identifiers are stored canonically in uppercase.
        db_value = (
            original_value.upper()
            if kind == "ADVOCATE_ENROLLMENT"
            else original_value
        )
        replacements[token] = SensitiveIdentifier(kind=kind, value=db_value)
        return token

    def replace_contextual(match: re.Match[str], kind: IdentifierKind) -> str:
        return match.group(0).replace(
            match.group("value"),
            add_replacement(kind, match.group("value")),
        )

    def replace_match(match: re.Match[str]) -> str:
        for kind in ("IP_ADDRESS", "BANK_ACCOUNT", "CNIC", "PHONE", "ADVOCATE_ENROLLMENT", "EMAIL"):
            if match.group(kind) is not None:
                return add_replacement(kind, match.group(kind))
        raise ValueError("Unsupported sensitive identifier pattern.")

    # Contextual labels disambiguate consumer references, contact numbers,
    # bank accounts, NTN and enrollment values. Unlabelled numeric values remain
    # untouched unless they match a globally unambiguous identifier pattern.
    contextual_text = _FIR_CUSTOMER_ID_CONTEXT_PATTERN.sub(
        lambda match: replace_contextual(match, "FIR_CUSTOMER_ID"),
        normalized_query,
    )
    contextual_text = _CIBS_CUSTOMER_ID_CONTEXT_PATTERN.sub(
        lambda match: replace_contextual(match, "CIBS_CUSTOMER_ID"),
        contextual_text,
    )
    contextual_text = _CONSUMER_ID_CONTEXT_PATTERN.sub(
        lambda match: replace_contextual(match, "CONSUMER_ID"),
        contextual_text,
    )
    contextual_text = _CIBS_REFERENCE_CONTEXT_PATTERN.sub(
        lambda match: replace_contextual(match, "CIBS_REFERENCE"),
        contextual_text,
    )
    contextual_text = _CONSUMER_ADDRESS_CONTEXT_PATTERN.sub(
        lambda match: replace_contextual(match, "CONSUMER_ADDRESS"),
        contextual_text,
    )
    contextual_text = _CONSUMER_REFERENCE_CONTEXT_PATTERN.sub(
        lambda match: replace_contextual(match, "CONSUMER_REFERENCE"),
        contextual_text,
    )
    contextual_text = _CONSUMER_PHONE_CONTEXT_PATTERN.sub(
        lambda match: replace_contextual(match, "CONSUMER_PHONE"),
        contextual_text,
    )
    contextual_text = _BANK_ACCOUNT_CONTEXT_PATTERN.sub(
        lambda match: replace_contextual(match, "BANK_ACCOUNT"),
        contextual_text,
    )
    contextual_text = _ENROLLMENT_CONTEXT_PATTERN.sub(
        lambda match: replace_contextual(match, "ADVOCATE_ENROLLMENT"),
        contextual_text,
    )
    contextual_text = _NTN_CONTEXT_PATTERN.sub(
        lambda match: replace_contextual(match, "NTN"),
        contextual_text,
    )
    masked_text = _IDENTIFIER_PATTERN.sub(replace_match, contextual_text)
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
    "restore_sensitive_identifiers",
    "validate_user_query",
]
