import calendar
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from time import perf_counter
from zoneinfo import ZoneInfo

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
    MISSING_VALUE_FIELDS,
    SEARCHABLE_ENTITIES,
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
    llm_elapsed_seconds: float | None = None
    database_elapsed_seconds: float | None = None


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
            "کیا یہ وکیل، کیس، عدالتی کارروائی یا ڈائریکشن کیس ہے؟"
        )
    if language == "roman_urdu":
        if settings.database_type == "oracle":
            record_types = "advocate, consumer, case, proceeding ya direction case"
        else:
            record_types = "advocate, consumer, ya case"
        return (
            f"Aap {subject} ke hawale se kis LMS record ki baat kar rahe hain? "
            f"Kya yeh {record_types} se related record hai?"
        )
    if settings.database_type == "oracle":
        return (
            f"Are you asking about {subject} as a consumer, advocate, case, "
            "case proceeding, or direction case?"
        )
    return (
        f"Are you asking about {subject} as an advocate or a case record? "
        "or a case proceeding or direction case?"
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
        return "آپ کس قسم کے LMS ریکارڈز دیکھنا چاہتے ہیں — وکلاء، صارفین، کیسز، کارروائیاں یا ڈائریکشن کیسز؟"
    lowered = user_query.casefold()
    if settings.database_type == "oracle":
        entities = "advocates, consumers, cases, proceedings, ya direction cases"
    else:
        entities = "advocates, consumers, ya cases"
    if any(
        marker in lowered
        for marker in ("mujhy", "mujhe", "dekhao", "dikhao", "k ", "ki ", "hain", "hai")
    ):
        return (
            f"Aap kis type ke LMS records dekhna chahte hain — {entities}? "
            "Main records dikha dunga jin ki kisi field mein NULL value hai."
        )
    return f"Which LMS records should I check for NULL fields: {entities}?"


def _build_missing_value_plan(entities: set[str]) -> SearchPlan:
    """Build a bounded OR search across every allowed field of each entity."""
    result_tables = []

    for entity in sorted(entities):
        display_fields = sorted(DISPLAYABLE_FIELDS[entity])
        filter_fields = sorted(MISSING_VALUE_FIELDS[entity])
        result_tables.append(
            ResultTablePlan(
                title=f"{entity.title()} with NULL values",
                base_entity=entity,
                columns=[
                    FieldReference(entity=entity, field=field)
                    for field in display_fields
                ],
                filters=[],
                any_of=[
                    FilterCondition(
                        entity=entity,
                        field=field,
                        operator="is_null",
                        value=None,
                    )
                    for field in filter_fields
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


_CONSUMER_UNSUPPORTED_MODE_PATTERNS = (
    re.compile(r"\bcnic\b", re.IGNORECASE),
    re.compile(r"\bntn\b", re.IGNORECASE),
    re.compile(r"\b(?:old|previous)\s+reference\s*(?:number|no\.?)?\b", re.IGNORECASE),
    re.compile(r"\bmeter\s*(?:number|no\.?|#)\b", re.IGNORECASE),
)


def _consumer_unsupported_mode_clarification(user_query: str) -> str | None:
    """Do not route unsupported CIBS identifiers to unrelated advocate fields."""
    if settings.database_type != "oracle":
        return None
    if "consumer" not in mentioned_entity_types(user_query):
        return None
    masked_identifiers = mask_sensitive_identifiers(user_query)
    has_unmapped_identifier = any(
        item.kind in {"PHONE", "CNIC", "NTN", "EMAIL", "BANK_ACCOUNT", "IP_ADDRESS"}
        for item in masked_identifiers.replacements.values()
    )
    if not has_unmapped_identifier and not any(
        pattern.search(user_query) for pattern in _CONSUMER_UNSUPPORTED_MODE_PATTERNS
    ):
        return None
    if _query_language(user_query) == "roman_urdu":
        return (
            "Consumer Profile Search ki current verified mapping mein CNIC, NTN, "
            "phone/contact, email, Old Reference No aur Meter Number searchable nahi hain. "
            "Filhal Reference No ya Customer ID se search kar sakta hoon. "
            "Kaunsa identifier use karna hai?"
        )
    return (
        "The current verified Consumer Profile mapping does not support CNIC, NTN, "
        "phone/contact, email, Old Reference No, or Meter Number searches. "
        "I can search by Reference No or Customer ID. Which one should I use?"
    )


def _consumer_profile_plan_clarification(plan: SearchPlan) -> str | None:
    """Require indexed exact-match identifiers for the multi-million-row customer table."""
    if settings.database_type != "oracle":
        return None
    for table in plan.result_tables:
        if table.base_entity != "consumer":
            continue
        # The identity anchor must be mandatory (AND). An identifier inside
        # any_of (OR) does not bound the customer scan because another OR branch
        # could match the entire multi-million-row table.
        indexed_conditions = [
            condition
            for condition in table.filters
            if condition.entity == "consumer"
            and condition.field in {"customer_id", "reference_number"}
        ]
        if not indexed_conditions:
            return (
                "Consumer Profile Search ke liye Reference No ya Customer ID "
                "zaroori hai. Kaunsa identifier use karna hai?"
            )
        if any(condition.operator not in {"equals", "in"} for condition in indexed_conditions):
            return (
                "Consumer Profile Search mein Reference No aur Customer ID ka "
                "exact match use hota hai. Kya aap exact identifier de sakte hain?"
            )
    return None


_FULL_DETAIL_PATTERNS = (
    re.compile(r"\b(complete|full|entire|all)\b.{0,30}\b(details?|information|record|profile)\b", re.IGNORECASE),
    re.compile(r"\b(details?|information|record|profile)\b.{0,30}\b(all|complete|full)\b", re.IGNORECASE),
    re.compile(r"\b(saary|saari|sari|saray|tamam|mukammal|poori|puri)\s+(details?|maloomat|record|info)\b", re.IGNORECASE),
    re.compile(r"\b(complete|full)\s+(detail|info)\b", re.IGNORECASE),
    re.compile(r"\b(?:case|advocate|consumer)\s+details?\b|\bdetails?\s+(?:of|for)\s+(?:the\s+)?(?:case|advocate|consumer)\b", re.IGNORECASE),
)


def _is_full_detail_request(user_query: str) -> bool:
    """Recognize explicit complete-detail requests without asking the LLM."""
    return any(pattern.search(user_query) for pattern in _FULL_DETAIL_PATTERNS)


_UP_TO_1_LAC_PATTERNS = (
    re.compile(r"\b(?:up\s*to|upto|under|below|not\s+more\s+than)\s*(?:rs\.?\s*)?(?:1\s*(?:lac|lakh)|100[,.]?000)\b", re.IGNORECASE),
    re.compile(r"\b(?:1\s*(?:lac|lakh)|100[,.]?000)\s*(?:tak|ke\s+andar|or\s+kam)\b", re.IGNORECASE),
    re.compile(r"\b(?:upto|up\s*to)[- ]?1[- ]?lac\b", re.IGNORECASE),
)


def _is_oracle_up_to_1_lac_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Cases up to 1 Lac report."""
    return (
        settings.database_type == "oracle"
        and any(pattern.search(user_query) for pattern in _UP_TO_1_LAC_PATTERNS)
        and any(table.base_entity == "case" for table in plan.result_tables)
        and bool(re.search(r"\b(cases?|case\s+records?)\b", user_query, re.IGNORECASE))
    )


def _apply_oracle_up_to_1_lac_screen(plan: SearchPlan) -> SearchPlan:
    """Apply the full captured detail grid and the current amount-boundary candidate."""
    # /upto-1lac-cases is a full Case Details-style grid. The separate
    # /upto-1lac summary route contains three aggregate tables and is not
    # represented by this single-detail-grid projection. The latest-proceeding
    # disputed-amount boundary is a candidate pending report-SQL parity review.
    projected = _apply_oracle_case_details_screen(
        plan, title="Cases up to 1 Lac"
    )
    updated_tables = []
    for table in projected.result_tables:
        if table.base_entity != "case":
            updated_tables.append(table)
            continue
        required_filters = [
            FilterCondition(
                entity="case_proceeding",
                field="disputed_amount",
                operator="greater_than",
                value=0,
            ),
            FilterCondition(
                entity="case_proceeding",
                field="disputed_amount",
                operator="less_or_equal",
                value=100000,
            ),
        ]
        updated_tables.append(
            _replace_case_report_filters(
                table,
                controlled_fields={("case_proceeding", "disputed_amount")},
                required_filters=required_filters,
            )
        )
    return projected.model_copy(update={"result_tables": updated_tables})



def _replace_case_report_filters(
    table: ResultTablePlan,
    *,
    controlled_fields: set[tuple[str, str]],
    required_filters: list[FilterCondition],
) -> ResultTablePlan:
    """Replace planner conditions on fields governed by a server-authored report rule."""
    def is_controlled(condition: FilterCondition) -> bool:
        return (condition.entity, condition.field) in controlled_fields

    return table.model_copy(
        update={
            "filters": [
                condition for condition in table.filters if not is_controlled(condition)
            ] + required_filters,
            "any_of": [
                condition for condition in table.any_of if not is_controlled(condition)
            ],
        }
    )


def _is_pending_cases_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Pending Cases report on case records."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\bpending\s+cases?\b", user_query, re.IGNORECASE))
        and any(table.base_entity == "case" for table in plan.result_tables)
    )


def _apply_oracle_pending_cases_screen(plan: SearchPlan) -> SearchPlan:
    """Apply the captured Pending status and only verified Pending Cases columns."""
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    screen_fields = (
        ("case", "case_number"),
        ("case", "fir_number"),
        ("case", "fir_date"),
        ("case", "police_station"),
        ("case", "title"),
        ("case", "plaintiff"),
        ("case", "defendant"),
        ("advocate", "name"),
        ("case", "court_name"),
        ("case", "filing_date"),
        ("case_status", "case_status_name"),
        ("subdivision_hierarchy", "subdivision_name"),
        ("subdivision_hierarchy", "division_name"),
        ("subdivision_hierarchy", "circle_name"),
        ("subdivision_hierarchy", "region_name"),
    )
    entities = {
        name: ORACLE_SCHEMA_REGISTRY.get_entity(name)
        for name, _ in screen_fields
    }
    columns = [
        FieldReference(entity=entity_name, field=field_name)
        for entity_name, field_name in screen_fields
        if (
            field_name in entities[entity_name].fields
            and entities[entity_name].fields[field_name].displayable
        )
    ]
    updated_tables = []
    for table in plan.result_tables:
        if table.base_entity != "case":
            updated_tables.append(table)
            continue
        # Live LMS count reconciliation established the report predicate as
        # Cases.CaseStatusId NOT IN (10, 11), not the lookup label "Pending".
        # Keep these as ANDed numeric exclusions; the label lookup is only for
        # displaying the row's status.
        required_filters = [
            FilterCondition(
                entity="case",
                field="case_status_id",
                operator="not_equals",
                value=status_id,
            )
            for status_id in (10, 11)
        ]
        updated = _replace_case_report_filters(
            table,
            controlled_fields={
                ("case", "status"),
                ("case", "case_status_id"),
                ("case_status", "case_status_name"),
            },
            required_filters=required_filters,
        )
        updated_tables.append(
            updated.model_copy(update={"columns": columns, "title": "Pending Cases"})
        )
    return plan.model_copy(update={"result_tables": updated_tables})


def _is_archived_cases_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Archived Cases screen, not generic case searches."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\barchived\s+cases?\b", user_query, re.IGNORECASE))
        and any(table.base_entity == "case" for table in plan.result_tables)
    )


def _three_months_before(today: date | None = None) -> date:
    """Return the calendar-date cutoff three months before LMS local today."""
    reference = today or datetime.now(ZoneInfo("Asia/Karachi")).date()
    month_index = reference.year * 12 + reference.month - 1 - 3
    year, month_offset = divmod(month_index, 12)
    month = month_offset + 1
    day = min(reference.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _apply_oracle_archived_cases_screen(plan: SearchPlan) -> SearchPlan:
    """Apply the Developer Guide's archived definition and captured case grid."""
    cutoff_exclusive = (_three_months_before() + timedelta(days=1)).isoformat()
    archived_filters = [
        FilterCondition(
            entity="case",
            field="case_status_id",
            operator="equals",
            value=12,
        ),
        FilterCondition(
            entity="case",
            field="advocate_id",
            operator="is_null",
            value=None,
        ),
        FilterCondition(
            entity="case",
            field="filing_date",
            operator="less_than",
            value=cutoff_exclusive,
        ),
        FilterCondition(
            entity="case",
            field="added_datetime",
            operator="less_than",
            value=cutoff_exclusive,
        ),
    ]
    updated_tables = [
        _replace_case_report_filters(
            table,
            controlled_fields={
                ("case", "case_status_id"),
                ("case", "advocate_id"),
                ("case", "filing_date"),
                ("case", "added_datetime"),
            },
            required_filters=archived_filters,
        )
        if table.base_entity == "case"
        else table
        for table in plan.result_tables
    ]
    projected = plan.model_copy(update={"result_tables": updated_tables})
    return _apply_oracle_case_details_screen(projected, title="Archived Cases")

def _is_cases_by_reference_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Civil & Criminal Cases by Reference screen."""
    return (
        settings.database_type == "oracle"
        and bool(
            re.search(
                r"\b(?:(?:civil\s*(?:&|and)\s*criminal\s+(?:cases?\s+)?)|cases?\s+)by\s+reference\b",
                user_query,
                re.IGNORECASE,
            )
        )
        and any(table.base_entity == "case" for table in plan.result_tables)
    )


def _apply_oracle_cases_by_reference_screen(plan: SearchPlan) -> SearchPlan:
    """Expose every data column from the captured Cases by Reference grid."""

    # S.No is generated by the result grid, not stored in Oracle.
    # Office, Court and Party Office retain their original grid headings but
    # render NULL until an approved case-to-lookup relationship is validated.
    # CaseType also renders NULL until its numeric codes have verified labels.
    # Internal lookup IDs are never selected for display.
    case_fields = (
        "case_type",
        "office_name",
        "court_name",
        "party_office_name",
        "case_number",
        "title",
        "plaintiff",
        "defendant",
        "judge_name",
        "filing_date",
        "reference_number",
        "file_number",
        "computer_number",
        "computer_date",
        "diary_number",
        "diary_date",
        "printing_date",
        "fir_number",
        "fir_date",
        "police_station",
        "offence_sections",
        "bail_status",
        "trial_status",
        "employee_involved",
        "fir_amount",
        "remarks",
    )
    related_fields = (
        ("subdivision_hierarchy", "circle_name"),
        ("subdivision_hierarchy", "division_name"),
        ("subdivision_hierarchy", "subdivision_name"),
        ("nature_of_case", "nature_of_case_name"),
        ("nature_of_dispute", "nature_of_dispute_name"),
        ("advocate", "name"),
        ("advocate", "advocate_type"),
        ("advocate", "contact_no"),
        ("advocate", "address"),
        ("case_status", "case_status_name"),
        ("lms_user", "user_name"),
        ("case_proceeding", "hearing_date"),
        ("case_proceeding", "disputed_amount"),
        ("case_proceeding", "deferred_amount"),
        ("case_proceeding", "recovered_amount"),
    )
    return _apply_oracle_case_report_screen(
        plan,
        title="Cases by Reference",
        base_entity="case",
        screen_fields=tuple(
            [("case", field_name) for field_name in case_fields]
            + list(related_fields)
        ),
    )

def _reconcile_cases_unverified_control_clarification(
    user_query: str,
) -> str | None:
    """Fail closed on captured Reconcile Cases controls without verified semantics."""
    if settings.database_type != "oracle" or not re.search(
        r"\breconcile\s+cases?\b", user_query, re.IGNORECASE
    ):
        return None

    if re.search(r"\bparty\s+office\b", user_query, re.IGNORECASE):
        return (
            "Party Office is a captured Reconcile Cases filter, but its CIBS source "
            "and office relationship are not verified. I will not substitute an "
            "unrelated user or organization-unit field. Circle, Division, "
            "Sub-Division, or Reference No filters remain available."
        )
    if re.search(
        r"\b(?:deferral|deferred)\s+date\s+range\b|"
        r"\bdeferred\s+from\s+\d{4}-\d{2}-\d{2}\s+"
        r"(?:to|through|until)\s+\d{4}-\d{2}-\d{2}\b",
        user_query,
        re.IGNORECASE,
    ):
        return (
            "The original Reconcile Cases Deferred Date range filters source "
            "deferment rows before customer aggregation. The current verified "
            "fields represent each customer's first/last aggregate dates, which "
            "are not equivalent. I will not return a potentially different "
            "customer set until that source-date rule is reconciled."
        )
    if re.search(
        r"\b(?:include|including|show)\b.{0,40}\b"
        r"(?:settled|fully\s+released|zero\s+outstanding)\b|"
        r"\b(?:disable|turn\s+off|off)\b.{0,30}\bstill\s+deferred\b|"
        r"\bwithout\s+still\s+deferred\b",
        user_query,
        re.IGNORECASE,
    ):
        return (
            "The captured Still Deferred toggle changes the report population. "
            "The current CIBS query is verified only for positive outstanding "
            "balances; inclusion of settled/zero-balance customers is not yet "
            "reconciled, so I will not silently apply the positive-only result."
        )
    if re.search(
        r"\b(?:department\s+authority|authority\s+type\s*[:#]?\s*2)\b",
        user_query,
        re.IGNORECASE,
    ):
        return (
            "The current Reconcile Cases source query applies the captured "
            "Court authority scope (authority type 1). Department authority "
            "results are not verified against the original report, so I will "
            "not return an empty or misleading result."
        )
    return None


def _is_reconcile_cases_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Reconcile Cases report on case records."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\breconcile\s+cases?\b", user_query, re.IGNORECASE))
        and any(table.base_entity == "case" for table in plan.result_tables)
    )


def _apply_oracle_reconcile_cases_screen(plan: SearchPlan) -> SearchPlan:
    """Expose every captured Reconcile Cases grid column without guessed joins."""

    # S.NO and ACTIONS are generated by the LMS grid. The dedicated CIBS
    # report query supplies the remaining 13 captured grid columns. Its aggregate
    # source semantics are still subject to the LMS-Test-DB parity audit.
    screen_fields = (
        ("case", "reference_number"),
        ("case", "consumer_name"),
        ("subdivision_hierarchy", "circle_name"),
        ("subdivision_hierarchy", "division_name"),
        ("subdivision_hierarchy", "subdivision_name"),
        ("case", "last_deferred_by"),
        ("case", "reconcile_ro"),
        ("case", "reconcile_orders"),
        ("case", "first_deferred_date"),
        ("case", "last_deferred_date"),
        ("case", "reconcile_deferred_amount"),
        ("case", "withdrawn_amount"),
        ("case", "still_deferred_amount"),
    )
    projected = _apply_oracle_case_report_screen(
        plan,
        title="Reconcile Cases",
        base_entity="case",
        screen_fields=screen_fields,
    )
    updated_tables = [
        table.model_copy(update={"limit": min(table.limit, 500)})
        if table.base_entity == "case"
        else table
        for table in projected.result_tables
    ]
    return projected.model_copy(update={"result_tables": updated_tables})


def _is_unattended_cases_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Unattended Cases screen without guessing its criteria."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\bunattended\s+cases?\b", user_query, re.IGNORECASE))
        and any(table.base_entity == "case" for table in plan.result_tables)
    )


def _apply_oracle_unattended_cases_screen(plan: SearchPlan) -> SearchPlan:
    """Select verified Unattended Cases columns; do not infer unattended status."""

    screen_fields = (
        ("case", "office_name"),
        ("subdivision_hierarchy", "circle_name"),
        ("subdivision_hierarchy", "division_name"),
        ("subdivision_hierarchy", "subdivision_name"),
        ("case", "party_office_name"),
        ("case", "plaintiff"),
        ("case", "defendant"),
        ("case", "case_type"),
        ("case", "case_number"),
        ("case", "fir_number"),
        ("case", "fir_date"),
        ("case", "police_station"),
        ("case", "title"),
        ("nature_of_case", "nature_of_case_name"),
        ("nature_of_dispute", "nature_of_dispute_name"),
        ("advocate", "name_contact"),
        ("case", "court_name"),
        ("case", "judge_name"),
        ("case_status", "case_status_name"),
        ("case", "filing_date"),
        ("case_proceeding", "hearing_date"),
        ("case_proceeding", "disputed_amount"),
        ("case_proceeding", "deferred_amount"),
        ("case_proceeding", "recovered_amount"),
        ("case", "reference_number"),
        ("case", "file_number"),
        ("case", "computer_number"),
        ("case", "computer_date"),
        ("case", "diary_number"),
        ("case", "diary_date"),
        ("case", "printing_date"),
        ("case", "remarks"),
        ("lms_user", "user_name"),
        ("case", "document_name"),
    )
    columns = _oracle_report_columns(
        plan,
        title="Unattended Cases",
        base_entity="case",
        screen_fields=screen_fields,
    )
    # Developer Guide definition: Live cases (not decided/returned) with
    # counsel assigned, whose current marked hearing is missing or >3 days old.
    # The current-proceeding date predicate is enforced in the Oracle adapter
    # using a LEFT OUTER join so cases with no marked proceeding remain eligible.
    unattended_filters = [
        FilterCondition(
            entity="case",
            field="case_status_id",
            operator="not_equals",
            value=status_id,
        )
        for status_id in (10, 11, 14, 18)
    ]
    unattended_filters.append(
        FilterCondition(
            entity="case",
            field="advocate_id",
            operator="is_not_null",
            value=None,
        )
    )
    updated_tables = [
        _replace_case_report_filters(
            table,
            controlled_fields={
                ("case", "case_status_id"),
                ("case", "advocate_id"),
            },
            required_filters=unattended_filters,
        ).model_copy(update={"columns": columns, "title": "Unattended Cases"})
        if table.base_entity == "case"
        else table
        for table in plan.result_tables
    ]
    return plan.model_copy(update={"result_tables": updated_tables})


def _is_initiated_cases_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Initiated Cases report without guessing date filters."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\binitiated\s+cases?\b", user_query, re.IGNORECASE))
        and any(table.base_entity == "case" for table in plan.result_tables)
    )


def _apply_oracle_initiated_cases_screen(plan: SearchPlan) -> SearchPlan:
    """Select only mapped Initiated Cases columns and the approved advocate relation."""

    screen_fields = (
        ("case", "file_number"),
        ("case", "case_number"),
        ("case", "fir_number"),
        ("case", "fir_date"),
        ("case", "police_station"),
        ("case", "title"),
        ("case", "plaintiff"),
        ("case", "defendant"),
        ("advocate", "name"),
        ("case", "court_name"),
        ("case", "filing_date"),
        ("case", "added_datetime"),
        ("case", "counsel_engaged_label"),
        ("case_status", "case_status_name"),
        ("subdivision_hierarchy", "subdivision_name"),
        ("subdivision_hierarchy", "division_name"),
        ("subdivision_hierarchy", "circle_name"),
        ("subdivision_hierarchy", "region_name"),
    )
    columns = _oracle_report_columns(
        plan,
        title="Initiated Cases",
        base_entity="case",
        screen_fields=screen_fields,
    )
    initiated_filters = [
        FilterCondition(
            entity="case",
            field="case_status_id",
            operator="equals",
            value=12,
        ),
        FilterCondition(
            entity="case",
            field="advocate_id",
            operator="is_null",
            value=None,
        ),
    ]
    updated_tables = [
        _replace_case_report_filters(
            table,
            controlled_fields={
                ("case", "case_status_id"),
                ("case", "advocate_id"),
            },
            required_filters=initiated_filters,
        ).model_copy(update={"columns": columns, "title": "Initiated Cases"})
        if table.base_entity == "case"
        else table
        for table in plan.result_tables
    ]
    return plan.model_copy(update={"result_tables": updated_tables})


def _is_decided_cases_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Decided Cases screen without guessing its status code."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\bdecided\s+cases?\b", user_query, re.IGNORECASE))
        and any(table.base_entity == "case" for table in plan.result_tables)
    )


def _apply_oracle_decided_cases_screen(plan: SearchPlan) -> SearchPlan:
    """Select only Decided Cases columns with direct or approved relationship mappings."""

    screen_fields = (
        ("case", "office_name"),
        ("subdivision_hierarchy", "circle_name"),
        ("subdivision_hierarchy", "division_name"),
        ("subdivision_hierarchy", "subdivision_name"),
        ("case", "party_office_name"),
        ("case", "plaintiff"),
        ("case", "defendant"),
        ("case", "case_type"),
        ("case", "case_number"),
        ("case", "title"),
        ("nature_of_case", "nature_of_case_name"),
        ("nature_of_dispute", "nature_of_dispute_name"),
        ("advocate", "name"),
        ("case", "court_name"),
        ("case", "judge_name"),
        ("case_status", "case_status_name"),
        ("case", "filing_date"),
        ("case", "decided_date_label"),
        ("case_proceeding", "hearing_date"),
        ("case", "reference_number"),
        ("case", "file_number"),
        ("case", "computer_number"),
        ("case", "computer_date"),
        ("case", "diary_number"),
        ("case", "diary_date"),
        ("case", "printing_date"),
        ("case", "remarks"),
        ("case", "advance_fee"),
        ("case", "total_fee"),
        ("case", "full_fee"),
        ("case", "remaining_fee"),
    )
    columns = _oracle_report_columns(
        plan,
        title="Decided Cases",
        base_entity="case",
        screen_fields=screen_fields,
    )
    # Developer Guide decision states: Decision In Favour, Decision Against,
    # and the third terminal decision state are IDs 10, 11, and 18. Returned
    # (14) is intentionally excluded. Keep this server-authored predicate
    # independent of LLM-proposed status text.
    decided_filters = [
        FilterCondition(
            entity="case",
            field="case_status_id",
            operator="in",
            value=[10, 11, 18],
        )
    ]
    updated_tables = [
        _replace_case_report_filters(
            table,
            controlled_fields={("case", "case_status_id")},
            required_filters=decided_filters,
        ).model_copy(update={"columns": columns, "title": "Decided Cases"})
        if table.base_entity == "case"
        else table
        for table in plan.result_tables
    ]
    return plan.model_copy(update={"result_tables": updated_tables})


def _is_daily_diary_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Daily Diary screen when proceedings are the result."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\bdaily\s+diary\b", user_query, re.IGNORECASE))
        and any(table.base_entity == "case_proceeding" for table in plan.result_tables)
    )


def _apply_oracle_daily_diary_screen(plan: SearchPlan) -> SearchPlan:
    """Add only the Daily Diary columns backed by reviewed, displayable fields."""

    screen_fields = (
        ("case_proceeding", "hearing_date"),
        ("case", "case_number"),
        ("case", "reference_number"),
        ("case", "title"),
        ("case", "court_name"),
        ("case_proceeding", "disputed_amount"),
        ("case_proceeding", "comments"),
        ("case", "next_hearing_label"),
        ("proceeding_case_status", "case_status_name"),
        ("case", "remarks"),
    )
    columns = _oracle_report_columns(
        plan,
        title="Daily Diary",
        base_entity="case_proceeding",
        screen_fields=screen_fields,
    )
    updated_tables = [
        table.model_copy(update={"columns": columns, "title": "Daily Diary"})
        if table.base_entity == "case_proceeding"
        else table
        for table in plan.result_tables
    ]
    return plan.model_copy(update={"result_tables": updated_tables})


def _is_court_directory_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Add Court list."""
    return (
        settings.database_type == "oracle"
        and bool(
            re.search(r"\b(?:add\s+court|court\s+(?:list|details|records|directory)|courts)\b", user_query, re.IGNORECASE)
        )
        and any(table.base_entity == "court" for table in plan.result_tables)
    )


def _apply_oracle_court_directory_screen(plan: SearchPlan) -> SearchPlan:
    """Project Court Name and preserve unresolved Category as a NULL column."""
    return _apply_oracle_case_report_screen(
        plan,
        title="Add Court",
        base_entity="court",
        screen_fields=(
            ("court", "category_label"),
            ("court", "court_name"),
        ),
    )


def _is_direction_cases_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Direction Cases report on direction-case records."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\bdirection\s+cases?\b", user_query, re.IGNORECASE))
        and any(table.base_entity == "direction_case" for table in plan.result_tables)
    )


def _apply_oracle_direction_cases_screen(plan: SearchPlan) -> SearchPlan:
    """Project every captured Direction Cases data column from reviewed fields."""
    return _apply_oracle_case_report_screen(
        plan,
        title="Direction Cases",
        base_entity="direction_case",
        screen_fields=tuple(
            ("direction_case", field_name)
            for field_name in (
                "file_number",
                "writ_petition_number",
                "title",
                "court_order_date",
                "time_limit",
                "received_on",
                "nature_of_case",
                "action_by",
                "forwarded_on",
                "concerned_office_remarks",
                "connected_file_number",
                "remarks",
                "compliance_status",
            )
        ),
    )


def _is_court_clerk_report_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Court Clerk Report on court-clerk records."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\bcourt\s+clerk\s+report\b", user_query, re.IGNORECASE))
        and any(table.base_entity == "court_clerk" for table in plan.result_tables)
    )


def _apply_oracle_court_clerk_report_screen(plan: SearchPlan) -> SearchPlan:
    """Select only Court Clerk Report fields backed by direct/approved mappings."""

    screen_fields = (
        ("court_clerk", "user_name"),
        ("court_clerk", "office_code"),
        ("court_clerk", "office_name"),
        ("court_clerk_designation", "designation_name"),
        ("court_clerk", "clerk_name"),
        ("court_clerk", "mobile_no"),
    )
    columns = _oracle_report_columns(
        plan,
        title="Court Clerk Report",
        base_entity="court_clerk",
        screen_fields=screen_fields,
    )
    updated_tables = [
        table.model_copy(update={"columns": columns, "title": "Court Clerk Report"})
        if table.base_entity == "court_clerk"
        else table
        for table in plan.result_tables
    ]
    return plan.model_copy(update={"result_tables": updated_tables})


def _is_color_wise_report_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Color Wise Cases report."""
    return (
        settings.database_type == "oracle"
        and bool(
            re.search(
                r"\b(?:color[ -]wise\s+cases?\s+report|colored\s+cases?\s+report|colored\s+cases?)\b",
                user_query,
                re.IGNORECASE,
            )
        )
        and any(table.base_entity == "case" for table in plan.result_tables)
    )


def _apply_oracle_color_wise_report_screen(plan: SearchPlan) -> SearchPlan:
    """Project the Color Wise Cases grid with unresolved color code retained."""

    screen_fields = (
        ("case", "case_number"),
        ("case", "title"),
        ("case", "filing_date"),
        ("case", "reference_number"),
        ("case", "plaintiff"),
        ("case", "defendant"),
        ("case", "diary_number"),
        ("case", "color_code_label"),
        ("case_proceeding", "disputed_amount"),
    )
    columns = _oracle_report_columns(
        plan,
        title="Color Wise Cases Report",
        base_entity="case",
        screen_fields=screen_fields,
    )
    updated_tables = [
        table.model_copy(
            update={"columns": columns, "title": "Color Wise Cases Report"}
        )
        if table.base_entity == "case"
        else table
        for table in plan.result_tables
    ]
    return plan.model_copy(update={"result_tables": updated_tables})


def _is_party_offices_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Party Offices directory."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\bparty\s+offices?\b", user_query, re.IGNORECASE))
        and any(table.base_entity == "party_office" for table in plan.result_tables)
    )


def _apply_oracle_party_offices_screen(plan: SearchPlan) -> SearchPlan:
    """Preserve the original Party Offices grid, including unresolved labels."""
    return _apply_oracle_case_report_screen(
        plan,
        title="Party Offices",
        base_entity="party_office",
        screen_fields=(
            ("party_office", "party_office_name"),
            ("party_office", "hierarchy_label"),
            ("party_office", "instructions_label"),
        ),
    )


def _is_court_clerk_info_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Court Clerk Info directory."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\bcourt\s+clerk\s+info\b", user_query, re.IGNORECASE))
        and any(table.base_entity == "court_clerk" for table in plan.result_tables)
    )


def _apply_oracle_court_clerk_info_screen(plan: SearchPlan) -> SearchPlan:
    """Project Court Clerk Info fields, retaining unresolved user name as NULL."""

    screen_fields = (
        ("court_clerk", "clerk_name"),
        ("court_clerk", "user_name"),
        ("court_clerk_designation", "designation_name"),
        ("court_clerk", "mobile_no"),
    )
    columns = _oracle_report_columns(
        plan,
        title="Court Clerk Info",
        base_entity="court_clerk",
        screen_fields=screen_fields,
    )
    updated_tables = [
        table.model_copy(
            update={"columns": columns, "title": "Court Clerk Info"}
        )
        if table.base_entity == "court_clerk"
        else table
        for table in plan.result_tables
    ]
    return plan.model_copy(update={"result_tables": updated_tables})



def _is_case_report_request(user_query: str, plan: SearchPlan, pattern: str) -> bool:
    """Recognize a captured Case-based report without inventing support joins."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(pattern, user_query, re.IGNORECASE))
        and any(table.base_entity == "case" for table in plan.result_tables)
    )


def _apply_oracle_case_report_screen(
    plan: SearchPlan, *, title: str, screen_fields: tuple[tuple[str, str], ...],
    base_entity: str = "case",
) -> SearchPlan:
    """Project reviewed fields from the report's owning entity and approved joins."""
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    entities = {
        name: ORACLE_SCHEMA_REGISTRY.get_entity(name)
        for name, _ in screen_fields
    }
    unavailable_fields = [
        f"{entity_name}.{field_name}"
        for entity_name, field_name in screen_fields
        if field_name not in entities[entity_name].fields
        or not entities[entity_name].fields[field_name].displayable
    ]
    if unavailable_fields:
        raise ValueError(
            "Report projection contains fields that are not approved for display: "
            + ", ".join(unavailable_fields)
        )
    if not any(table.base_entity == base_entity for table in plan.result_tables):
        raise ValueError(
            f"Report projection has no result table for base entity {base_entity!r}."
        )
    columns = [
        FieldReference(entity=entity_name, field=field_name)
        for entity_name, field_name in screen_fields
    ]
    return plan.model_copy(update={"result_tables": [
        table.model_copy(update={"columns": columns, "title": title})
        if table.base_entity == base_entity else table
        for table in plan.result_tables
    ]})


def _oracle_report_columns(
    plan: SearchPlan,
    *,
    title: str,
    base_entity: str,
    screen_fields: tuple[tuple[str, str], ...],
) -> list[FieldReference]:
    """Return a complete approved report projection or reject missing fields."""
    projected = _apply_oracle_case_report_screen(
        plan,
        title=title,
        base_entity=base_entity,
        screen_fields=screen_fields,
    )
    for table in projected.result_tables:
        if table.base_entity == base_entity:
            return table.columns
    raise ValueError(
        f"Report projection has no result table for base entity {base_entity!r}."
    )


def _assistant_work_report_clarification(user_query: str) -> str | None:
    """Fail closed until Assistant Performance source and aggregation are verified."""
    if settings.database_type != "oracle":
        return None
    if not re.search(
        r"\b(?:assistant\s+(?:work|performance)\s+report|assistant\s+performance)\b",
        user_query,
        re.IGNORECASE,
    ):
        return None
    return (
        "Assistant Work/Performance Report ke Assistant aur Date From/To "
        "filters capture huay hain, lekin assistant identity source, date "
        "basis, three output columns aur performance aggregation formula "
        "original report se verify nahi. Kisi LMS user, clerk ya case-entry "
        "field ko assume karke report execute nahi ki; verified source query "
        "aur sample totals required hain."
    )


def _up_to_1_lac_summary_clarification(user_query: str) -> str | None:
    """Fail closed until both captured Cases up to 1 Lac routes have source parity."""
    if settings.database_type != "oracle":
        return None
    if not any(pattern.search(user_query) for pattern in _UP_TO_1_LAC_PATTERNS):
        return None
    is_summary = bool(
        re.search(
            r"\b(?:summary|summaries|aggregate|breakdown|totals?|overview)\b",
            user_query,
            re.IGNORECASE,
        )
    )
    if is_summary:
        return (
            "Cases up to 1 Lac ka original summary route teen aggregate tables "
            "return karta hai. Unki source queries aur formulas abhi verify/"
            "implement nahi huay; detail-grid result ko summary ke taur par "
            "return nahi kiya. Original aggregate SQL aur sample totals reconcile "
            "hone ke baad summary report enable hogi."
        )
    return (
        "Cases up to 1 Lac ka detail grid capture ho chuka hai, lekin "
        "Rs. 100,000 boundary ke liye disputed-amount source, proceeding "
        "selection aur exact inclusion rule original LMS report se verify "
        "nahi huay. Candidate predicate se results dena unsafe hoga. "
        "Verified report SQL aur LMS-Test-DB sample parity ke baad detail "
        "report enable hogi."
    )


def _newly_initiated_report_clarification(user_query: str) -> str | None:
    """Do not conflate Newly Initiated with the separate Initiated Cases report."""
    if settings.database_type != "oracle":
        return None
    if not re.search(r"\bnewly\s+initiated\b", user_query, re.IGNORECASE):
        return None
    return (
        "Newly Initiated Report ke Institution/Entry/Next Hearing date ranges, "
        "Advocate aur Include All Stages controls capture huay hain, lekin "
        "date basis, default stage/status inclusion, counsel-engagement rule "
        "aur next-hearing selection original report se verify nahi. Isay "
        "Initiated Cases ke status-12 rule ke barabar assume nahi kiya; "
        "verified source predicates ke baghair report execute nahi hogi."
    )


def _stay_orders_report_clarification(user_query: str) -> str | None:
    """Fail closed for the captured six-month Stay Orders report until parity is proven."""
    if settings.database_type != "oracle":
        return None
    if not re.search(r"\bstay\s+orders?\b", user_query, re.IGNORECASE):
        return None
    if not re.search(
        r"\b(?:over|more\s+than|older\s+than|greater\s+than|above|"
        r"6|six|six-month|six\s+months?)\b|>",
        user_query,
        re.IGNORECASE,
    ):
        return None
    return (
        "Stay Orders > 6 Months ka original threshold control capture hua hai, "
        "lekin StayOrderDate ki exact boundary, Age of Stay/Age of Case "
        "calculation, aur recoverable/deferred amount, next-hearing aur tariff "
        "columns ki source semantics abhi original report se reconcile nahi. "
        "Is liye guessed date filter ya partial grid execute nahi ki; original "
        "report SQL/verified sample parity ke baad hi yeh report run hogi."
    )


def _is_office_wise_tracking_request(user_query: str) -> bool:
    """Recognize Office-wise Tracking without fabricating unverified aggregates."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\boffice[ -]wise\s+(?:tracking|report)\b", user_query, re.IGNORECASE))
    )


def _is_counsel_wise_report_query(user_query: str) -> bool:
    """Recognize the captured Counsel-wise report before model planning."""
    return (
        settings.database_type == "oracle"
        and bool(
            re.search(
                r"\bcounsel[ -]wise\s+(?:report|tracking)\b",
                user_query,
                re.IGNORECASE,
            )
        )
    )


def _counsel_wise_report_clarification() -> str:
    """Fail closed until Counsel, Cases and report row semantics are verified."""
    return (
        "Counsel-wise Report ke Counsel, Cases aur Instituted From/To filters "
        "captured hain, aur current reviewed Annexure-C projection mein report "
        "columns defined hain. Lekin report ki row-source/relationship semantics "
        "abhi verify nahi: CounselEngagements test database mein empty hai aur "
        "Case–CounselEngagement relationship approved nahi. Cases.AdvocateId ko "
        "Counsel samajhna ya guessed grouping/join lagana unsafe hoga. Original "
        "report SQL ya populated, verified source evidence ke baghair report "
        "execute nahi ki."
    )


def _office_wise_tracking_clarification() -> str:
    """Fail closed only for Office-wise report logic not established by evidence."""
    return (
        "Office-wise Tracking ke captured columns Office, Basis, Total, "
        "Initiated, Pending, Decided, Unattended aur Directions Awaited hain. "
        "Office Level filter semantics verified hain: All offices, Area "
        "(field offices counted by Sub-Division), aur Linked (head-office "
        "departments counted by Party Office). Area sample verify ho chuka hai: "
        "OfficeAddress.OfficeCode=11561 maps to OfficeAddressId=159 and "
        "TBL_SUBDIV_HIERARCHY.SUBDIV_CODE=11561 (AL-FALAH TOWN); "
        "Cases.SubdivisionCode=11561 returns exactly 67 cases, matching the "
        "LMS sample. Using the mixed-case CaseStatus lookup joined to "
        "Cases.CaseStatusId, status 12=Initiated (9), statuses 2 and 13 are "
        "Written Statement/Pending (1+56=57), and status 11=Decision In "
        "Favour (1), matching the sample's Initiated, Pending and Decided "
        "figures. The legacy uppercase CASE_STATUS lookup conflicts and must "
        "not be used for this mixed-case Cases source. Unattended=57 is only "
        "observed equal to Pending in this sample; its independent formula "
        "is not verified. DirectionCases and DirectionCaseActions returned "
        "zero rows in the audited test database, so Directions Awaited cannot "
        "be validated from those sources. Cases.PartyOfficeId, OfficeId and "
        "PartyOfficeIds are all unpopulated; PartyOffices.SourceOfficeId is "
        "also unpopulated, so the Linked Party Office join remains "
        "unverified. The report therefore remains fail-closed rather than "
        "inventing Linked counts, Unattended logic or Directions Awaited."
    )


_UNVERIFIED_REPORT_DATE_FILTER_PATTERN = re.compile(
    r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
    r"jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|"
    r"nov(?:ember)?|dec(?:ember)?|20\d{2}|"
    r"this\s+month|last\s+month|previous\s+month|"
    r"this\s+year|last\s+year|previous\s+year|"
    r"month\s+(?:0?[1-9]|1[0-2])|"
    r"past\s+\d+\s+days?|last\s+\d+\s+days?)\b|"
    r"\b(?:from|to|between|since|until|before|after|submitted\s+between|on)\s+"
    r"(?:date\s+)?(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})",
    re.IGNORECASE,
)




def _cases_by_reference_unverified_filter_clarification(
    user_query: str,
) -> str | None:
    """Reject only Cases by Reference filters whose report semantics are unverified."""
    if settings.database_type != "oracle":
        return None
    if not re.search(r"\bby\s+reference\b", user_query, re.IGNORECASE):
        return None
    has_civil = bool(re.search(r"\bcivil\b", user_query, re.IGNORECASE))
    has_criminal = bool(re.search(r"\bcriminal\b", user_query, re.IGNORECASE))
    explicit_single_class = has_civil != has_criminal
    explicit_type_filter = bool(
        re.search(
            r"\b(?:only\s+)?case\s+type\s+(?:is\s+)?(?:civil|criminal)\b|"
            r"\b(?:civil|criminal)\s+only\b",
            user_query,
            re.IGNORECASE,
        )
    )
    if explicit_single_class or explicit_type_filter:
        return (
            "Cases by Reference mein Civil/Criminal classification ka exact "
            "Oracle lookup/code mapping verify nahi. Is liye Civil ya Criminal "
            "filter ko guessed numeric CaseType value mein convert nahi kiya."
        )
    if re.search(r"\bentry\s+date\b", user_query, re.IGNORECASE) and (
        _UNVERIFIED_REPORT_DATE_FILTER_PATTERN.search(user_query)
    ):
        return (
            "Cases by Reference ka Entry Date filter capture hua hai, lekin "
            "original report ka source date column aur inclusive/exclusive "
            "boundary verify nahi. FilingDate ya AddedDatetime assume karke "
            "date range execute nahi ki."
        )
    if re.search(r"\b(?:next\s+hearing|hearing\s+date|peshi)\b", user_query, re.IGNORECASE) and (
        _UNVERIFIED_REPORT_DATE_FILTER_PATTERN.search(user_query)
    ):
        return (
            "Cases by Reference ka Next Hearing date filter capture hua hai, "
            "lekin report-specific proceeding selection/tie rule verify nahi. "
            "Current marked proceeding ko bina original report parity ke "
            "filter source assume nahi kiya."
        )
    return None


def _fee_bills_date_filter_clarification(user_query: str) -> str | None:
    """Do not map the Fee Bills submission-date filter to an unrelated Case date."""
    if settings.database_type != "oracle":
        return None
    if not re.search(r"\bfee\s+bills?\b", user_query, re.IGNORECASE):
        return None
    if not re.search(
        r"\b(?:bill\s+submission|submission\s+date|submitted|bill\s+date)\b",
        user_query,
        re.IGNORECASE,
    ):
        return None
    if not _UNVERIFIED_REPORT_DATE_FILTER_PATTERN.search(user_query):
        return None
    return (
        "Fee Bills ka Bill Submission Date filter original LMS screen par maujood "
        "hai, lekin uska verified Oracle source column aur date-boundary rule "
        "available nahi. Isay Case Filing Date ya AddedDatetime samajh kar filter "
        "nahi kiya; source SQL verify hone tak yeh date filter execute nahi hoga."
    )


def _fee_bills_unverified_filter_clarification(user_query: str) -> str | None:
    """Fail closed for Fee Bills filters whose source is not established."""
    if settings.database_type != "oracle":
        return None
    if not re.search(r"\bfee\s+bills?\b", user_query, re.IGNORECASE):
        return None
    if re.search(r"\bfile\s*(?:number|no\.?|#)\b", user_query, re.IGNORECASE):
        return (
            "Fee Bills ka File No filter original screen par maujood hai, lekin "
            "report source Cases.FileNo hai ya DirectionCases.FileNo, yeh verify "
            "nahi. Ghalat record set filter hone se bachane ke liye yeh filter "
            "source SQL verify hone tak execute nahi kiya."
        )
    if re.search(
        r"\b(?:fee\s+bill\s+approved|approved\s+fee\s+bills?)\b",
        user_query,
        re.IGNORECASE,
    ):
        return (
            "Fee Bills ka Fee Bill Approved filter captured hai, lekin uska "
            "verified Oracle field aur approval-state semantics available nahi. "
            "BillingVerification ya kisi aur field ko assume karke filter nahi kiya."
        )
    return None


def _is_monthly_payments_due_request(user_query: str, plan: SearchPlan) -> bool:
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\b(?:monthly\s+payments?\s+due|inhouse\s+dues?)\b", user_query, re.IGNORECASE))
        and any(table.base_entity == "advocate_payment" for table in plan.result_tables)
    )


def _apply_oracle_monthly_payments_due_screen(plan: SearchPlan) -> SearchPlan:
    # One row per AdvocatePayments.PaymentId; approved LEFT OUTER links supply
    # the case and advocate labels without multiplying or dropping payment rows.
    return _apply_oracle_case_report_screen(
        plan, title="Monthly Payments Due", base_entity="advocate_payment",
        screen_fields=(
            ("case", "case_number"), ("case", "file_number"),
            ("case", "title"), ("advocate", "name"),
            ("advocate_payment", "monthly_status"),
            ("advocate_payment", "monthly_added_on"),
            ("advocate_payment", "advance_fee"),
            ("advocate_payment", "total_fee"),
            ("advocate_payment", "remaining_fee"),
            ("advocate_payment", "advance_payment_label"),
            ("advocate_payment", "full_payment_label"),
            ("advocate_payment", "monthly_payment"),
            ("advocate_payment", "monthly_dispatch_number"),
            ("advocate_payment", "dispatch_date"),
        ),
    )


def _is_fee_bills_request(user_query: str, plan: SearchPlan) -> bool:
    return _is_case_report_request(user_query, plan, r"\bfee\s+bills?\b")


def _apply_oracle_fee_bills_screen(plan: SearchPlan) -> SearchPlan:
    # Candidate counsel, court and billing workflow joins are not inferred.
    return _apply_oracle_case_report_screen(
        plan, title="Fee Bills",
        screen_fields=(
            ("case", "diary_number"), ("case", "bill_submission_date"),
            ("case", "fee_bills_file_number"), ("case", "case_number"),
            ("advocate", "name"), ("case", "engagement_letter_number"),
            ("case", "engagement_letter_number_date"),
            ("case", "reference_number"), ("case", "title"),
            ("case", "amount_involved_if_any"), ("case", "court_name"),
            ("subdivision_hierarchy", "circle_name"),
            ("subdivision_hierarchy", "division_name"),
            ("subdivision_hierarchy", "subdivision_name"),
            ("case", "fee_amount"), ("case", "payment_type_label"),
            ("case_status", "case_status_name"),
            ("case", "total_fee"), ("case", "advance_fee"),
            ("case", "remaining_fee"), ("case", "fee_bills_label"),
            ("case", "fee_bill_approved_label"),
        ),
    )


def _is_counsel_wise_report_request(user_query: str, plan: SearchPlan) -> bool:
    return _is_case_report_request(
        user_query, plan, r"\bcounsel[ -]wise\s+(?:report|tracking)\b"
    )


def _apply_oracle_counsel_wise_report_screen(plan: SearchPlan) -> SearchPlan:
    """Project the complete captured Annexure-C grid in original LMS order.

    Unverified derived values remain explicit virtual NULL columns; no
    proceeding aggregation, court/tariff join, or status-count formula is guessed.
    """
    return _apply_oracle_case_report_screen(
        plan, title="Counsel-wise Report",
        screen_fields=(
            ("case", "file_number"),
            ("case", "computer_number"),
            ("case", "case_number"),
            ("case", "title"),
            ("case", "court_name"),
            ("case", "judge_name"),
            ("case", "filing_date"),
            ("case", "age_case_months"),
            ("case", "stay_order_date"),
            ("case", "age_stay_months"),
            ("nature_of_dispute", "nature_of_dispute_name"),
            ("nature_of_case", "nature_of_case_name"),
            ("case", "detection_bill_amount"),
            ("case", "amount_54c"),
            ("case", "total_amount_recoverable_label"),
            ("case", "amount_deferred_label"),
            ("case", "next_hearing_label"),
            ("advocate", "name"),
            ("advocate", "contact_no"),
            ("case_status", "case_status_name"),
            ("case", "reference_number"),
            ("case", "tariff_label"),
            ("case", "connection_status"),
            ("subdivision_hierarchy", "subdivision_name"),
            ("subdivision_hierarchy", "division_name"),
            ("subdivision_hierarchy", "circle_name"),
            ("case", "remarks"),
        ),
    )



def _is_non_panel_advances_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Advocate Fees & Advances report."""
    return (
        settings.database_type == "oracle"
        and bool(
            re.search(
                r"\b(?:advocate\s+fees?\s*(?:&|and)\s*advances?|non[ -]panel\s+advances?)\b",
                user_query,
                re.IGNORECASE,
            )
        )
        and any(table.base_entity == "advocate" for table in plan.result_tables)
    )


def _apply_oracle_non_panel_advances_screen(plan: SearchPlan) -> SearchPlan:
    """Project the Advocate Fees & Advances grid with its unverified count retained."""
    return _apply_oracle_case_report_screen(
        plan,
        title="Advocate Fees & Advances",
        base_entity="advocate",
        screen_fields=tuple(
            ("advocate", field_name)
            for field_name in (
                "name",
                "advocate_type",
                "total_cases_label",
                "total_fee",
                "advance_fee",
                "remaining_fee",
            )
        ),
    )


def _is_advocate_efficiency_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured Advocate Efficiency Report on advocate records."""
    return (
        settings.database_type == "oracle"
        and bool(
            re.search(
                r"\badvocate\s+efficiency\s+report\b",
                user_query,
                re.IGNORECASE,
            )
        )
        and any(table.base_entity == "advocate" for table in plan.result_tables)
    )


def _apply_oracle_advocate_efficiency_screen(plan: SearchPlan) -> SearchPlan:
    """Select only Advocate Efficiency columns with direct reviewed field mappings."""
    return _apply_oracle_case_report_screen(
        plan,
        title="Advocate Efficiency Report",
        base_entity="advocate",
        screen_fields=tuple(
            ("advocate", field_name)
            for field_name in (
                "advocate_type",
                "name",
                "father_name",
                "contact_no",
                "station_label",
                "appointment_type",
                "appointment_date",
                "expiry_date",
                "status",
                "total_cases_label",
                "win_count_label",
                "loss_count_label",
                "win_percentage_label",
                "assigned_in_year_label",
                "activity_label",
            )
        ),
    )


def _is_advocate_directory_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize a broad advocate directory request for LMS-style default columns."""
    if settings.database_type != "oracle":
        return False
    if not plan.result_tables or any(
        table.base_entity != "advocate" for table in plan.result_tables
    ):
        return False
    normalized = user_query.casefold()
    return bool(
        re.search(r"\b(advocates?|wakeel|wakeelon|lawyers?)\b", normalized)
        and re.search(
            r"\b(list|all|directory|records?|details?|dikhao|dekhao|show|display)\b",
            normalized,
        )
    )


def _apply_oracle_advocate_directory_columns(plan: SearchPlan) -> SearchPlan:
    """Use every approved display field for the original Advocate Details directory."""
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    entity = ORACLE_SCHEMA_REGISTRY.get_entity("advocate")
    columns = [
        FieldReference(entity="advocate", field=name)
        for name, definition in entity.fields.items()
        if definition.displayable
        and name not in {
            "name_contact", "station_label", "total_cases_label",
            "win_count_label", "loss_count_label", "win_percentage_label",
            "assigned_in_year_label", "activity_label",
        }
    ]
    return plan.model_copy(update={
        "result_tables": [
            table.model_copy(update={"columns": columns, "limit": 500})
            for table in plan.result_tables
        ]
    })

def _is_oracle_directory_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize broad directory requests for mapped Oracle LMS modules."""
    if settings.database_type != "oracle" or not plan.result_tables:
        return False
    entities = {table.base_entity for table in plan.result_tables}
    if len(entities) != 1:
        return False
    entity = next(iter(entities))
    subject_patterns = {
        "direction_case": r"\b(direction\s+cases?|court\s+directions?|writ\s+petitions?)\b",
        "advocate_payment": r"\b(advocate\s+payments?|fee\s+payments?|monthly\s+payments\s+due)\b",
        "court_clerk": r"\b(court\s+clerks?|clerks?)\b",
        "court": r"\b(add\s+court|court\s+records?|court\s+lists?|courts)\b",
        "party_office": r"\b(party\s+offices?)\b",
    }
    subject = subject_patterns.get(entity)
    if subject is None:
        return False
    normalized = user_query.casefold()
    request = r"\b(list|all|directory|records?|details?|dikhao|dekhao|show|display)\b"
    return bool(re.search(subject, normalized) and re.search(request, normalized))


def _apply_oracle_entity_directory_columns(plan: SearchPlan) -> SearchPlan:
    """Return reviewed display fields for a mapped Oracle module directory."""
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    updated_tables = []
    for table in plan.result_tables:
        entity = ORACLE_SCHEMA_REGISTRY.get_entity(table.base_entity)
        columns = [
            FieldReference(entity=table.base_entity, field=name)
            for name, definition in entity.fields.items()
            if definition.displayable
            and not (
                (
                    table.base_entity == "advocate"
                    and name in {
                        "name_contact", "station_label", "total_cases_label",
                        "win_count_label", "loss_count_label", "win_percentage_label",
                        "assigned_in_year_label", "activity_label",
                    }
                )
                or (
                    table.base_entity == "case"
                    and name in {
                        "bill_submission_date", "amount_involved_if_any",
                        "fee_amount", "payment_type_label", "fee_bills_label",
                        "fee_bill_approved_label",
                    }
                )
            )
        ]
        if table.base_entity == "court_clerk":
            columns.append(
                FieldReference(
                    entity="court_clerk_designation",
                    field="designation_name",
                )
            )
        if not columns:
            raise ValueError(
                f"No directory fields are configured for {table.base_entity}."
            )
        updated_tables.append(
            table.model_copy(update={"columns": columns, "limit": 500})
        )
    return plan.model_copy(update={"result_tables": updated_tables})


def _screen_primary_entity(user_query: str) -> str | None:
    """Return the record type that owns a captured single-grid LMS report."""
    query = user_query.casefold()
    if re.search(r"\b(?:monthly\s+payments?\s+due|inhouse\s+dues?)\b", query):
        return "advocate_payment"
    if re.search(
        r"\b(?:fee\s+bills?|counsel[ -]wise\s+(?:report|tracking))\b",
        query,
    ):
        return "case"
    if re.search(
        r"\b(case\s+details?|archived\s+cases?|pending\s+cases?|"
        r"unattended\s+cases?|initiated\s+cases?|decided\s+cases?|"
        r"reconcile\s+cases?|color[ -]wise\s+cases?\s+report|colored\s+cases?)\b",
        query,
    ) or re.search(
        r"\b(?:(?:civil\s*(?:&|and)\s*criminal\s+(?:cases?\s+)?)|cases?\s+)by\s+reference\b",
        query,
    ) or (
        any(pattern.search(user_query) for pattern in _UP_TO_1_LAC_PATTERNS)
        and bool(re.search(r"\b(cases?|case\s+records?)\b", query))
    ):
        return "case"
    if re.search(r"\bdaily\s+diary\b", query):
        return "case_proceeding"
    if re.search(r"\bcourt\s+clerk\s+report\b", query):
        return "court_clerk"
    if re.search(r"\badvocate\s+efficiency\s+report\b", query):
        return "advocate"
    return None


def _align_oracle_plan_base_entities(
    plan: SearchPlan,
    explicit_entities: set[str],
    user_query: str = "",
) -> SearchPlan:
    """Keep planner result datasets anchored to record types named by the user.

    Supporting lookup entities may supply related columns, but must not replace
    the requested LMS record type as the result-table base. A single explicit
    entity is authoritative; with multiple explicit entities, reject any
    unrequested helper entity as a standalone dataset.
    """
    if settings.database_type != "oracle" or not plan.result_tables:
        return plan

    screen_entity = _screen_primary_entity(user_query)
    if screen_entity is not None:
        # Captured LMS report screens are single-grid datasets. Keep one
        # result table only; lookup entities are joined for labels/filters and
        # must never leak out as standalone result tables.
        target_index = next(
            (
                index
                for index, table in enumerate(plan.result_tables)
                if table.base_entity == screen_entity
            ),
            None,
        )
        if target_index is None:
            target_index = next(
                (
                    index
                    for index, table in enumerate(plan.result_tables)
                    if any(
                        condition.entity == screen_entity
                        for condition in table.filters
                    )
                ),
                None,
            )
        if target_index is None:
            candidate_indexes = [
                index
                for index, table in enumerate(plan.result_tables)
                if table.base_entity in explicit_entities
            ]
            target_index = candidate_indexes[0] if candidate_indexes else 0
        target = plan.result_tables[target_index].model_copy(
            update={"base_entity": screen_entity}
        )
        return plan.model_copy(update={"result_tables": [target]})

    if not explicit_entities:
        return plan

    if len(explicit_entities) == 1:
        requested_entity = next(iter(explicit_entities))
        result_tables = [
            table.model_copy(update={"base_entity": requested_entity})
            if table.base_entity != requested_entity else table
            for table in plan.result_tables
        ]
        return plan.model_copy(update={"result_tables": result_tables})

    unexpected = {
        table.base_entity for table in plan.result_tables
        if table.base_entity not in explicit_entities
    }
    if unexpected:
        names = ", ".join(sorted(unexpected))
        raise ValueError(
            "The search planner selected supporting data as a standalone "
            f"dataset ({names}); use only the LMS record types named in the request."
        )
    return plan


def _is_oracle_case_details_request(user_query: str, plan: SearchPlan) -> bool:
    """Recognize the captured 38-column Case Details grid."""
    return (
        settings.database_type == "oracle"
        and bool(re.search(r"\bcase\s+details?\b", user_query, re.IGNORECASE))
        and any(table.base_entity == "case" for table in plan.result_tables)
    )


def _apply_oracle_case_details_screen(
    plan: SearchPlan, *, title: str = "Case Details"
) -> SearchPlan:
    """Project the original LMS Case Details fields in their captured order."""
    screen_fields = (
        ("case", "case_id"),
        ("case", "plaintiff"),
        ("case", "defendant"),
        ("case", "case_type"),
        ("case", "case_number"),
        ("case", "fir_number"),
        ("case", "fir_date"),
        ("case", "police_station"),
        ("nature_of_case", "nature_of_case_name"),
        ("nature_of_dispute", "nature_of_dispute_name"),
        ("advocate", "name"),
        ("case", "court_name"),
        ("case", "judge_name"),
        ("case_status", "case_status_name"),
        ("case", "category_label"),
        ("case", "title"),
        ("case", "filing_date"),
        ("case_proceeding", "hearing_date"),
        ("case_proceeding", "disputed_amount"),
        ("case", "reference_number"),
        ("case", "file_number"),
        ("case", "entry_number"),
        ("case", "diary_number"),
        ("case", "diary_date"),
        ("case", "computer_number"),
        ("case", "computer_date"),
        ("case", "printing_date"),
        ("lms_user", "user_name"),
        ("case", "remarks"),
        ("case_proceeding", "deferred_amount"),
        ("case_proceeding", "recovered_amount"),
        ("subdivision_hierarchy", "circle_name"),
        ("subdivision_hierarchy", "division_name"),
        ("subdivision_hierarchy", "subdivision_name"),
        ("case", "party_office_name"),
    )
    return _apply_oracle_case_report_screen(
        plan,
        title=title,
        base_entity="case",
        screen_fields=screen_fields,
    )


def _apply_oracle_full_detail_columns(plan: SearchPlan) -> SearchPlan:
    """Replace planner-selected columns with every approved display field."""
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    updated_tables = []
    for table in plan.result_tables:
        entity = ORACLE_SCHEMA_REGISTRY.get_entity(table.base_entity)
        columns = [
            FieldReference(entity=table.base_entity, field=name)
            for name, definition in entity.fields.items()
            if definition.displayable
            and not (
                table.base_entity == "advocate"
                and name in {
                    "name_contact", "station_label", "total_cases_label",
                    "win_count_label", "loss_count_label", "win_percentage_label",
                    "assigned_in_year_label", "activity_label",
                }
            )
        ]
        # Full detail expands the base entity without discarding explicitly
        # requested fields from approved related entities. This is essential
        # for case + advocate and case + proceedings result plans.
        selected_keys = {
            (column.entity, column.field)
            for column in columns
        }
        for column in table.columns:
            key = (column.entity, column.field)
            if column.entity != table.base_entity and key not in selected_keys:
                columns.append(column)
                selected_keys.add(key)
        if not columns:
            raise ValueError(
                f"No approved complete-detail fields are configured for {table.base_entity}."
            )
        updated_tables.append(table.model_copy(update={"columns": columns}))
    return plan.model_copy(update={"result_tables": updated_tables})


def run_search(
    user_query: str,
    show_llm_metrics: bool = False,
    clarified_entity: str | set[str] | None = None,
    clarification_response: str | None = None,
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

    fee_bills_date_clarification = _fee_bills_date_filter_clarification(
        cleaned_query
    )
    if fee_bills_date_clarification:
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=fee_bills_date_clarification,
        )

    reconcile_cases_clarification = (
        _reconcile_cases_unverified_control_clarification(cleaned_query)
    )
    if reconcile_cases_clarification:
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=reconcile_cases_clarification,
        )

    cases_by_reference_clarification = (
        _cases_by_reference_unverified_filter_clarification(cleaned_query)
    )
    if cases_by_reference_clarification:
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=cases_by_reference_clarification,
        )

    fee_bills_filter_clarification = _fee_bills_unverified_filter_clarification(
        cleaned_query
    )
    if fee_bills_filter_clarification:
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=fee_bills_filter_clarification,
        )

    stay_orders_clarification = _stay_orders_report_clarification(cleaned_query)
    if stay_orders_clarification:
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=stay_orders_clarification,
        )

    newly_initiated_clarification = _newly_initiated_report_clarification(
        cleaned_query
    )
    if newly_initiated_clarification:
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=newly_initiated_clarification,
        )

    up_to_1_lac_summary_clarification = _up_to_1_lac_summary_clarification(
        cleaned_query
    )
    if up_to_1_lac_summary_clarification:
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=up_to_1_lac_summary_clarification,
        )

    assistant_work_report_clarification = _assistant_work_report_clarification(
        cleaned_query
    )
    if assistant_work_report_clarification:
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=assistant_work_report_clarification,
        )

    if _is_office_wise_tracking_request(cleaned_query):
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=_office_wise_tracking_clarification(),
        )

    unsupported_consumer_mode = _consumer_unsupported_mode_clarification(cleaned_query)
    if unsupported_consumer_mode:
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=unsupported_consumer_mode,
        )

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

        supported_entities = SEARCHABLE_ENTITIES
        if not entities.issubset(supported_entities):
            raise ValueError("Unsupported LMS entity selection.")

        if settings.database_type == "oracle" and "consumer" in entities:
            if _query_language(cleaned_query) == "roman_urdu":
                question = (
                    "Consumer Profile par broad NULL scan nahi chala sakta. "
                    "Pehle exact Reference No ya Customer ID dein."
                )
            else:
                question = (
                    "A broad NULL scan across the multi-million-row Consumer Profile "
                    "is not allowed. Provide an exact Reference No or Customer ID "
                    "to keep the lookup bounded."
                )
            return SearchExecution(
                action="clarify",
                plan=None,
                results=[],
                elapsed_seconds=perf_counter() - started_at,
                clarification_question=question,
            )

        plan = _build_missing_value_plan(entities)
        validate_search_plan(plan, allow_missing_value_scan=True)
        database_started_at = perf_counter()
        results = data_access.execute_search(plan)
        database_elapsed = perf_counter() - database_started_at

        return SearchExecution(
            action="search",
            plan=plan,
            results=results,
            elapsed_seconds=perf_counter() - started_at,
            database_elapsed_seconds=database_elapsed,
        )

    # Mask identifiers across both turns before any user-provided text reaches Ollama.
    if clarification_response is not None:
        clarification_response = clarification_response.strip()
        if not clarification_response or len(clarification_response) > 500:
            raise ValueError("Clarification text must contain 1 to 500 characters.")
        validate_user_query(clarification_response)
        if _looks_like_prompt_injection(clarification_response):
            raise ValueError(
                "Clarification contains an instruction-override pattern. "
                "Please describe the LMS record you mean."
            )
        separator = "\n__CLARIFICATION_RESPONSE__\n"
        combined_masked = mask_sensitive_identifiers(
            cleaned_query + separator + clarification_response
        )
        masked_original, masked_clarification = combined_masked.text.split(
            separator, maxsplit=1
        )
        masked_query = combined_masked
    else:
        masked_query = mask_sensitive_identifiers(cleaned_query)
        masked_original = masked_query.text
        masked_clarification = None
    prompt_entity = clarified_entity
    if isinstance(prompt_entity, set):
        if len(prompt_entity) != 1:
            raise ValueError("Select exactly one LMS entity for this search.")
        prompt_entity = next(iter(prompt_entity))
    prompt = build_prompt(
        masked_original,
        clarified_entity=prompt_entity,
        clarification_response=masked_clarification,
        response_language=_query_language(cleaned_query),
    )
    llm_started_at = perf_counter()
    llm_response = ask_ollama(prompt, show_metrics=show_llm_metrics)
    llm_elapsed = perf_counter() - llm_started_at

    # The model can propose an outcome, but Python validates its exact shape.
    outcome = IntentResponse.model_validate_json(llm_response)

    # A search plan must not choose an entity merely because Qwen found a
    # matching name in one table. The original request or accumulated answers
    # must identify an LMS record type (or provide a typed identifier).
    if outcome.action == "search":
        explicit_entities = mentioned_entity_types(cleaned_query)
        if clarification_response is not None:
            explicit_entities.update(
                mentioned_entity_types(clarification_response)
            )
        if isinstance(clarified_entity, str):
            explicit_entities.add(clarified_entity)
        elif clarified_entity is not None:
            explicit_entities.update(clarified_entity)
        if settings.database_type == "oracle" and clarified_entity is None:
            screen_entity = _screen_primary_entity(cleaned_query)
            if screen_entity is not None:
                explicit_entities.add(screen_entity)
        identifier_kinds = {
            item.kind for item in masked_query.replacements.values()
        }
        has_typed_identifier = bool(
            identifier_kinds.intersection(
                {"PHONE", "CNIC", "NTN", "EMAIL", "ADVOCATE_ENROLLMENT", "BANK_ACCOUNT", "IP_ADDRESS"}
            )
        )

        if not explicit_entities and not has_typed_identifier:
            return SearchExecution(
                action="clarify",
                plan=None,
                results=[],
                elapsed_seconds=perf_counter() - started_at,
                clarification_question=_clarification_in_query_language(
                    cleaned_query,
                    outcome.clarification_question,
                ),
                llm_elapsed_seconds=llm_elapsed,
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
            llm_elapsed_seconds=llm_elapsed,
        )

    if outcome.action == "reject":
        return SearchExecution(
            action="reject",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            llm_elapsed_seconds=llm_elapsed,
        )

    plan = outcome.search_plan
    if plan is None:
        raise ValueError("The search planner did not provide a search plan.")

    if settings.database_type == "oracle":
        plan = _align_oracle_plan_base_entities(
            plan, explicit_entities, user_query=user_query
        )

    if (
        settings.database_type == "oracle"
        and explicit_entities == {"consumer"}
        and any(table.base_entity != "consumer" for table in plan.result_tables)
    ):
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=(
                "Yeh Consumer Profile Search hai. Reference No ya Customer ID "
                "ke zariye consumer record search karna hoga."
            ),
            llm_elapsed_seconds=llm_elapsed,
        )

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
        if selected_entity not in SEARCHABLE_ENTITIES:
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

    consumer_constraint_question = _consumer_profile_plan_clarification(plan)
    if consumer_constraint_question:
        return SearchExecution(
            action="clarify",
            plan=None,
            results=[],
            elapsed_seconds=perf_counter() - started_at,
            clarification_question=consumer_constraint_question,
            llm_elapsed_seconds=llm_elapsed,
        )
    if _is_oracle_up_to_1_lac_request(cleaned_query, plan):
        plan = _apply_oracle_up_to_1_lac_screen(plan)
    elif _is_pending_cases_request(cleaned_query, plan):
        plan = _apply_oracle_pending_cases_screen(plan)
    elif _is_archived_cases_request(cleaned_query, plan):
        plan = _apply_oracle_archived_cases_screen(plan)
    elif _is_reconcile_cases_request(cleaned_query, plan):
        plan = _apply_oracle_reconcile_cases_screen(plan)
    elif _is_cases_by_reference_request(cleaned_query, plan):
        plan = _apply_oracle_cases_by_reference_screen(plan)
    elif _is_unattended_cases_request(cleaned_query, plan):
        plan = _apply_oracle_unattended_cases_screen(plan)
    elif _is_initiated_cases_request(cleaned_query, plan):
        plan = _apply_oracle_initiated_cases_screen(plan)
    elif _is_decided_cases_request(cleaned_query, plan):
        plan = _apply_oracle_decided_cases_screen(plan)
    elif _is_daily_diary_request(cleaned_query, plan):
        plan = _apply_oracle_daily_diary_screen(plan)
    elif _is_court_clerk_report_request(cleaned_query, plan):
        plan = _apply_oracle_court_clerk_report_screen(plan)
    elif _is_court_directory_request(cleaned_query, plan):
        plan = _apply_oracle_court_directory_screen(plan)
    elif _is_direction_cases_request(cleaned_query, plan):
        plan = _apply_oracle_direction_cases_screen(plan)
    elif _is_court_clerk_info_request(cleaned_query, plan):
        plan = _apply_oracle_court_clerk_info_screen(plan)
    elif _is_party_offices_request(cleaned_query, plan):
        plan = _apply_oracle_party_offices_screen(plan)
    elif _is_color_wise_report_request(cleaned_query, plan):
        plan = _apply_oracle_color_wise_report_screen(plan)
    elif _is_monthly_payments_due_request(cleaned_query, plan):
        plan = _apply_oracle_monthly_payments_due_screen(plan)
    elif _is_fee_bills_request(cleaned_query, plan):
        plan = _apply_oracle_fee_bills_screen(plan)
    elif _is_counsel_wise_report_request(cleaned_query, plan):
        plan = _apply_oracle_counsel_wise_report_screen(plan)
    elif _is_non_panel_advances_request(cleaned_query, plan):
        plan = _apply_oracle_non_panel_advances_screen(plan)
    elif _is_advocate_efficiency_request(cleaned_query, plan):
        plan = _apply_oracle_advocate_efficiency_screen(plan)
    elif _is_advocate_directory_request(cleaned_query, plan):
        plan = _apply_oracle_advocate_directory_columns(plan)
    elif _is_oracle_directory_request(cleaned_query, plan):
        plan = _apply_oracle_entity_directory_columns(plan)
    elif _is_oracle_case_details_request(cleaned_query, plan):
        plan = _apply_oracle_case_details_screen(plan)
    elif settings.database_type == "oracle" and _is_full_detail_request(cleaned_query):
        plan = _apply_oracle_full_detail_columns(plan)
    plan = normalize_search_plan(plan)
    validate_search_plan(plan)

    database_started_at = perf_counter()
    results = data_access.execute_search(plan)
    database_elapsed = perf_counter() - database_started_at

    return SearchExecution(
        action="search",
        plan=plan,
        results=results,
        elapsed_seconds=perf_counter() - started_at,
        llm_elapsed_seconds=llm_elapsed,
        database_elapsed_seconds=database_elapsed,
    )


__all__ = ["SearchExecution", "run_search"]
