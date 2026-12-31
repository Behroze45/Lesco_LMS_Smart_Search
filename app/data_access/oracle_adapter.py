"""Fail-closed Oracle query execution with registry-approved joins.

Every identifier is resolved through the reviewed Oracle registry. Join paths
are obtained only from explicitly approved relationship metadata, and queries
run inside read-only Oracle transactions.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    MetaData,
    Table,
    and_,
    case,
    exists,
    func,
    inspect,
    literal_column,
    or_,
    select,
    text,
)
from sqlalchemy.engine import Engine
from sqlalchemy.sql.elements import quoted_name

from app.core.config import settings
from app.database.oracle_lms_schema import ORACLE_ENTITIES
from app.database.oracle_metadata import (
    enable_oracle_call_timeout,
    enable_read_only_transactions,
    resolve_oracle_table_name,
)
from app.schema_registry.oracle_registry import (
    ORACLE_SCHEMA_REGISTRY,
    ORACLE_SEARCHABLE_ENTITIES,
)
from app.schema_registry.registry import SchemaRegistry
from app.search.schemas import SearchPlan, SearchResultTable

MAX_COLUMNS = 120
MAX_FILTERS = 20
MAX_MISSING_VALUE_FILTERS = 120
MAX_IN_VALUES = 100
MAX_TEXT_LENGTH = 500
MAX_OFFSET = 100_000
MAX_CHILD_ROWS = 5_000

_RECONCILE_RESULT_FIELDS = {
    ("case", "reference_number"): ("REFERENCE NO", "reference_no"),
    ("case", "consumer_name"): ("CONSUMER", "customer_name"),
    ("subdivision_hierarchy", "circle_name"): ("CIRCLE", "circle"),
    ("subdivision_hierarchy", "division_name"): ("DIVISION", "division"),
    ("subdivision_hierarchy", "subdivision_name"): ("SUB DIVISION", "sub_division"),
    ("case", "last_deferred_by"): ("LAST DEFERRED BY", "last_authority"),
    ("case", "reconcile_ro"): ("RO", "last_ro_name"),
    ("case", "reconcile_orders"): ("ORDERS", "orders"),
    ("case", "first_deferred_date"): ("FIRST DEFERRED", "first_deferral_date"),
    ("case", "last_deferred_date"): ("LAST DEFERRED", "last_deferral_date"),
    ("case", "reconcile_deferred_amount"): ("DEFERRED", "deferred_amount"),
    ("case", "withdrawn_amount"): ("WITHDRAWN", "released_amount"),
    ("case", "still_deferred_amount"): ("STILL DEFERRED", "outstanding_deferred"),
}


@dataclass(frozen=True, slots=True)
class OracleFieldReference:
    entity: str
    field: str


@dataclass(frozen=True, slots=True)
class OracleFilter:
    field: str
    operator: str
    value: Any = None
    entity: str | None = None


@dataclass(frozen=True, slots=True)
class OracleSort:
    field: str
    direction: str = "asc"
    entity: str | None = None


@dataclass(frozen=True, slots=True)
class OracleQuery:
    entity: str
    columns: tuple[str | OracleFieldReference, ...]
    filters: tuple[OracleFilter, ...] = ()
    any_of: tuple[OracleFilter, ...] = ()
    sort_by: tuple[OracleSort, ...] = ()
    limit: int = settings.query_default_limit
    offset: int = 0
    title: str = "Search Results"


def _result_column_label(request, item, registry: SchemaRegistry) -> str:
    """Return the original LMS grid heading for a selected Oracle field."""
    if (
        request.entity == "advocate_payment"
        and "monthly payments due" in request.title.casefold()
    ):
        labels = {
            ("case", "case_number"): "CASE NO.",
            ("case", "file_number"): "FILE NO.",
            ("case", "title"): "CASE TITLE",
            ("advocate", "name"): "ADVOCATE",
            ("advocate_payment", "monthly_status"): "STATUS",
            ("advocate_payment", "monthly_added_on"): "ADDED ON",
            ("advocate_payment", "advance_fee"): "ADVANCE FEE",
            ("advocate_payment", "total_fee"): "TOTAL FEE",
            ("advocate_payment", "remaining_fee"): "REMAINING FEE",
            ("advocate_payment", "advance_payment_label"): "ADVANCE PAYMENT",
            ("advocate_payment", "full_payment_label"): "FULL PAYMENT",
            ("advocate_payment", "monthly_payment"): "PAYMENT",
            ("advocate_payment", "monthly_dispatch_number"): "DISPATCH NO",
            ("advocate_payment", "dispatch_date"): "DISPATCH DATE",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "case" and "counsel-wise report" in request.title.casefold():
        labels = {
            ("case", "file_number"): "LMS Number",
            ("case", "computer_number"): "Computer Number",
            ("case", "case_number"): "Case No.",
            ("case", "title"): "Title of Case",
            ("case", "court_name"): "Court",
            ("case", "judge_name"): "Name of Judge",
            ("case", "filing_date"): "Date of Institution",
            ("case", "age_case_months"): "Age of Case (months)",
            ("case", "stay_order_date"): "Date of Stay Order",
            ("case", "age_stay_months"): "Age of Stay (months)",
            ("nature_of_dispute", "nature_of_dispute_name"): "Nature of Dispute",
            ("nature_of_case", "nature_of_case_name"): "Nature of the Case",
            ("case", "detection_bill_amount"): "Total Amount Involved",
            ("case", "amount_54c"): "Amount Deposited u/s 54-C",
            ("case", "total_amount_recoverable_label"): "Total Amount Recoverable",
            ("case", "amount_deferred_label"): "Amount Deferred",
            ("case", "next_hearing_label"): "Date of Next Hearing",
            ("advocate", "name"): "Name of Counsel / Lawyer",
            ("advocate", "contact_no"): "Counsel Number",
            ("case_status", "case_status_name"): "Present Status of Case",
            ("case", "reference_number"): "Reference #",
            ("case", "tariff_label"): "Tariff",
            ("case", "connection_status"): "Present Status of Connection",
            ("subdivision_hierarchy", "subdivision_name"): "Sub Division",
            ("subdivision_hierarchy", "division_name"): "Division",
            ("subdivision_hierarchy", "circle_name"): "Circle",
            ("case", "remarks"): "Remarks",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "case" and "fee bills" in request.title.casefold():
        labels = {
            ("case", "diary_number"): "DIARY NO",
            ("case", "bill_submission_date"): "BILL SUBMISSION DATE",
            ("case", "fee_bills_file_number"): "FILE NO",
            ("case", "case_number"): "CASE NO.",
            ("advocate", "name"): "COUNSEL'S NAME",
            ("case", "engagement_letter_number"): "ENGAGEMENT LETTER NO.",
            ("case", "engagement_letter_number_date"): "ENGAGEMENT LETTER NO. DATE",
            ("case", "reference_number"): "REFERENCE NUMBER",
            ("case", "title"): "CASE TITLE",
            ("case", "amount_involved_if_any"): "AMOUNT INVOLVED IF ANY",
            ("case", "court_name"): "COURT NAME",
            ("subdivision_hierarchy", "circle_name"): "CIRCLE",
            ("subdivision_hierarchy", "division_name"): "DIVISION",
            ("subdivision_hierarchy", "subdivision_name"): "SUB-DIVISION",
            ("case", "fee_amount"): "FEE AMOUNT",
            ("case", "payment_type_label"): "PAYMENT TYPE",
            ("case_status", "case_status_name"): "CASE STATUS",
            ("case", "total_fee"): "TOTAL FEE",
            ("case", "advance_fee"): "ADVANCE FEE",
            ("case", "remaining_fee"): "REMAINING FEE",
            ("case", "fee_bills_label"): "FEE BILLS",
            ("case", "fee_bill_approved_label"): "FEE BILL APPROVED",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "case" and any(
        screen in request.title.casefold()
        for screen in ("case details", "archived cases", "cases up to 1 lac")
    ):
        labels = {
            ("case", "case_id"): "Case Id",
            ("case", "plaintiff"): "Plaintiff",
            ("case", "defendant"): "Defendant",
            ("case", "case_type"): "Case Type",
            ("case", "category_label"): "Category",
            ("case", "case_number"): "Case No / Case ID",
            ("case", "fir_number"): "FIR No",
            ("case", "fir_date"): "FIR Date",
            ("case", "police_station"): "Police Station",
            ("nature_of_case", "nature_of_case_name"): "Nature of Case",
            ("nature_of_dispute", "nature_of_dispute_name"): "Nature of Dispute",
            ("advocate", "name"): "Advocate Name",
            ("case", "court_name"): "Court Name",
            ("case", "judge_name"): "Judge Name",
            ("case_status", "case_status_name"): "Case Status",
            ("case", "title"): "Case Title",
            ("case", "filing_date"): "Institution Date",
            ("case_proceeding", "hearing_date"): "Next Hearing",
            ("case_proceeding", "disputed_amount"): "Disputed Amt",
            ("case", "reference_number"): "Reference No",
            ("case", "file_number"): "File No",
            ("case", "entry_number"): "Entry No",
            ("case", "diary_number"): "Diary No",
            ("case", "diary_date"): "Diary Date",
            ("case", "computer_number"): "Computer No",
            ("case", "computer_date"): "Computer Date",
            ("case", "printing_date"): "Printing Date",
            ("lms_user", "user_name"): "Entered By",
            ("case", "remarks"): "Remarks",
            ("case_proceeding", "deferred_amount"): "Deferred Amt",
            ("case_proceeding", "recovered_amount"): "Recovered Amt",
            ("subdivision_hierarchy", "circle_name"): "Circle",
            ("subdivision_hierarchy", "division_name"): "Division",
            ("subdivision_hierarchy", "subdivision_name"): "Sub Division",
            ("case", "party_office_name"): "Party Office",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "case_proceeding" and "daily diary" in request.title.casefold():
        labels = {
            ("case_proceeding", "hearing_date"): "LAST DATE OF HEARING",
            ("case", "case_number"): "CASE NO",
            ("case", "reference_number"): "REFERENCE NO",
            ("case", "title"): "CASE TITLE",
            ("case", "court_name"): "COURT",
            ("case_proceeding", "disputed_amount"): "AMOUNT INVOLVED",
            ("case_proceeding", "comments"): "PROCEEDINGS / ORDERS",
            ("case", "next_hearing_label"): "NEXT DATE",
            ("proceeding_case_status", "case_status_name"): "STATUS",
            ("case", "remarks"): "REMARKS",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "case" and "pending cases" in request.title.casefold():
        labels = {
            ("case", "case_number"): "CASE NO / CASE ID",
            ("case", "fir_number"): "FIR NO",
            ("case", "fir_date"): "FIR DATE",
            ("case", "police_station"): "POLICE STATION",
            ("case", "title"): "CASE TITLE",
            ("case", "plaintiff"): "PLAINTIFF",
            ("case", "defendant"): "DEFENDANT",
            ("advocate", "name"): "ADVOCATE",
            ("case", "court_name"): "COURT",
            ("case", "filing_date"): "INST. DATE",
            ("case_status", "case_status_name"): "STATUS",
            ("subdivision_hierarchy", "subdivision_name"): "SUBDIVISION",
            ("subdivision_hierarchy", "division_name"): "DIVISION",
            ("subdivision_hierarchy", "circle_name"): "CIRCLE",
            ("subdivision_hierarchy", "region_name"): "REGION",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "case" and "unattended cases" in request.title.casefold():
        labels = {
            ("case", "office_name"): "OFFICE",
            ("subdivision_hierarchy", "circle_name"): "CIRCLE",
            ("subdivision_hierarchy", "division_name"): "DIVISION",
            ("subdivision_hierarchy", "subdivision_name"): "SUB DIVISION",
            ("case", "party_office_name"): "PARTY OFFICE",
            ("case", "plaintiff"): "PLAINTIFF",
            ("case", "defendant"): "DEFENDANT",
            ("case", "case_type"): "CASE TYPE",
            ("case", "case_number"): "CASE NO / CASE ID",
            ("case", "fir_number"): "FIR NO",
            ("case", "fir_date"): "FIR DATE",
            ("case", "police_station"): "POLICE STATION",
            ("case", "title"): "CASE TITLE",
            ("nature_of_case", "nature_of_case_name"): "NATURE OF CASE",
            ("nature_of_dispute", "nature_of_dispute_name"): "NATURE OF DISPUTE",
            ("advocate", "name_contact"): "ADVOCATE NAME / CONTACT NO",
            ("case", "court_name"): "COURT",
            ("case", "judge_name"): "JUDGE",
            ("case_status", "case_status_name"): "CASE STATUS",
            ("case", "filing_date"): "INSTITUTION DATE",
            ("case_proceeding", "hearing_date"): "NEXT HEARING DATE",
            ("case_proceeding", "disputed_amount"): "DISPUTED AMOUNT",
            ("case_proceeding", "deferred_amount"): "DEFERRED AMOUNT",
            ("case_proceeding", "recovered_amount"): "RECOVERABLE AMOUNT",
            ("case", "reference_number"): "REFERENCE NO",
            ("case", "file_number"): "FILE NO",
            ("case", "computer_number"): "COMPUTER NO",
            ("case", "computer_date"): "COMPUTER DATE",
            ("case", "diary_number"): "DIARY NO",
            ("case", "diary_date"): "DIARY DATE",
            ("case", "printing_date"): "PRINTING DATE",
            ("case", "remarks"): "REMARKS",
            ("lms_user", "user_name"): "ENTERED BY",
            ("case", "document_name"): "ATTACHED DOCUMENT",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "case" and "initiated cases" in request.title.casefold():
        labels = {
            ("case", "file_number"): "FILE NO",
            ("case", "case_number"): "CASE NO / CASE ID",
            ("case", "fir_number"): "FIR NO",
            ("case", "fir_date"): "FIR DATE",
            ("case", "police_station"): "POLICE STATION",
            ("case", "title"): "CASE TITLE",
            ("case", "plaintiff"): "PLAINTIFF",
            ("case", "defendant"): "DEFENDANT",
            ("advocate", "name"): "ADVOCATE",
            ("case", "court_name"): "COURT",
            ("case", "filing_date"): "INST. DATE",
            ("case", "added_datetime"): "ENTRY DATE",
            ("case", "counsel_engaged_label"): "COUNSEL ENGAGED",
            ("case_status", "case_status_name"): "STATUS",
            ("subdivision_hierarchy", "subdivision_name"): "SUBDIVISION",
            ("subdivision_hierarchy", "division_name"): "DIVISION",
            ("subdivision_hierarchy", "circle_name"): "CIRCLE",
            ("subdivision_hierarchy", "region_name"): "REGION",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "case" and "decided cases" in request.title.casefold():
        labels = {
            ("case", "office_name"): "OFFICE",
            ("subdivision_hierarchy", "circle_name"): "CIRCLE",
            ("subdivision_hierarchy", "division_name"): "DIVISION",
            ("subdivision_hierarchy", "subdivision_name"): "SUB DIVISION",
            ("case", "party_office_name"): "PARTY OFFICE",
            ("case", "plaintiff"): "PLAINTIFF",
            ("case", "defendant"): "DEFENDANT",
            ("case", "case_type"): "CASE TYPE",
            ("case", "case_number"): "CASE NO",
            ("case", "title"): "CASE TITLE",
            ("nature_of_case", "nature_of_case_name"): "NATURE OF CASE",
            ("nature_of_dispute", "nature_of_dispute_name"): "NATURE OF DISPUTE",
            ("advocate", "name"): "ADVOCATE",
            ("case", "court_name"): "COURT NAME",
            ("case", "judge_name"): "JUDGE NAME",
            ("case_status", "case_status_name"): "CASE STATUS",
            ("case", "filing_date"): "INSTITUTION DATE",
            ("case", "decided_date_label"): "DECIDED DATE",
            ("case_proceeding", "hearing_date"): "NEXT HEARING",
            ("case", "reference_number"): "REFERENCE NO",
            ("case", "file_number"): "FILE NO",
            ("case", "computer_number"): "COMPUTER NO",
            ("case", "computer_date"): "COMPUTER DATE",
            ("case", "diary_number"): "DIARY NO",
            ("case", "diary_date"): "DIARY DATE",
            ("case", "printing_date"): "PRINTING DATE",
            ("case", "remarks"): "REMARKS",
            ("case", "advance_fee"): "ADVANCE FEE",
            ("case", "total_fee"): "TOTAL FEE",
            ("case", "full_fee"): "FULL FEE",
            ("case", "remaining_fee"): "REMAINING FEE",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "case" and "color wise cases report" in request.title.casefold():
        labels = {
            ("case", "case_number"): "CASE NO",
            ("case", "title"): "CASE TITLE",
            ("case", "filing_date"): "INSTITUTION DATE",
            ("case", "reference_number"): "REFERENCE NO",
            ("case", "plaintiff"): "PLAINTIFF",
            ("case", "defendant"): "DEFENDANT",
            ("case", "diary_number"): "DIARY NO",
            ("case", "color_code_label"): "COLOR CODE",
            ("case_proceeding", "disputed_amount"): "DISPUTED AMOUNT",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "party_office" and "party offices" in request.title.casefold():
        labels = {
            ("party_office", "party_office_name"): "PARTY OFFICE",
            ("party_office", "hierarchy_label"): "CIRCLE / DIVISION / SUBDIVISION",
            ("party_office", "instructions_label"): "INSTRUCTIONS",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "court_clerk" and "court clerk info" in request.title.casefold():
        labels = {
            ("court_clerk", "clerk_name"): "COURT CLERK",
            ("court_clerk", "user_name"): "USER NAME",
            ("court_clerk_designation", "designation_name"): "DESIGNATION",
            ("court_clerk", "mobile_no"): "MOBILE NO",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "court" and "add court" in request.title.casefold():
        labels = {
            ("court", "category_label"): "CATEGORY",
            ("court", "court_name"): "COURT NAME",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "direction_case" and "direction cases" in request.title.casefold():
        labels = {
            ("direction_case", "file_number"): "FILE NO",
            ("direction_case", "writ_petition_number"): "WP NO / CONTEMPT NO",
            ("direction_case", "title"): "TITLE",
            ("direction_case", "court_order_date"): "COURT ORDER DATED",
            ("direction_case", "time_limit"): "TIME LIMIT",
            ("direction_case", "received_on"): "COURT ORDER RECEIVED ON",
            ("direction_case", "nature_of_case_label"): "NATURE OF CASE",
            ("direction_case", "action_by"): "ACTION BY",
            (
                "direction_case", "forwarded_on_label"
            ): "COURT ORDER FORWARDED BY MANAGER LEGAL ON",
            ("direction_case", "concerned_office_remarks"): "REMARKS BY CONCERNED OFFICE",
            ("direction_case", "connected_file_number"): "CONNECTED CASE_FILE NO",
            ("direction_case", "remarks_label"): "REMARKS",
            ("direction_case", "compliance_status"): "STATUS OF COMPLIANCE OF COURT ORDER",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "advocate" and "advocate fees & advances" in request.title.casefold():
        labels = {
            ("advocate", "name"): "ADVOCATE",
            ("advocate", "advocate_type"): "TYPE",
            ("advocate", "total_cases_label"): "CASES",
            ("advocate", "total_fee"): "TOTAL FEE",
            ("advocate", "advance_fee"): "ADVANCE FEE",
            ("advocate", "remaining_fee"): "REMAINING FEE",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "advocate" and "advocate efficiency report" in request.title.casefold():
        labels = {
            ("advocate", "advocate_type"): "ADVOCATE TYPE",
            ("advocate", "name"): "ADVOCATE NAME",
            ("advocate", "father_name"): "FATHER NAME",
            ("advocate", "contact_no"): "CONTACT NO",
            ("advocate", "station_label"): "STATION",
            ("advocate", "appointment_type"): "APPOINTMENT TYPE",
            ("advocate", "appointment_date"): "APPOINTMENT DATE",
            ("advocate", "expiry_date"): "EXPIRY DATE",
            ("advocate", "status"): "STATUS",
            ("advocate", "total_cases_label"): "TOTAL",
            ("advocate", "win_count_label"): "WIN",
            ("advocate", "loss_count_label"): "LOSS",
            ("advocate", "win_percentage_label"): "WIN %",
            ("advocate", "assigned_in_year_label"): "ASSIGNED IN 2026",
            ("advocate", "activity_label"): "ACTIVITY",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "court_clerk" and "court clerk report" in request.title.casefold():
        labels = {
            ("court_clerk", "user_name"): "USER NAME",
            ("court_clerk", "office_code"): "OFFICE CODE",
            ("court_clerk", "office_name"): "OFFICE NAME",
            ("court_clerk_designation", "designation_name"): "DESIGNATION",
            ("court_clerk", "clerk_name"): "COURT CLERK NAME",
            ("court_clerk", "mobile_no"): "MOBILE",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "case" and "reconcile cases" in request.title.casefold():
        labels = {
            ("case", "reference_number"): "REFERENCE NO",
            ("case", "consumer_name"): "CONSUMER",
            ("subdivision_hierarchy", "circle_name"): "CIRCLE",
            ("subdivision_hierarchy", "division_name"): "DIVISION",
            ("subdivision_hierarchy", "subdivision_name"): "SUB DIVISION",
            ("case", "last_deferred_by"): "LAST DEFERRED BY",
            ("case", "reconcile_ro"): "RO",
            ("case", "reconcile_orders"): "ORDERS",
            ("case", "first_deferred_date"): "FIRST DEFERRED",
            ("case", "last_deferred_date"): "LAST DEFERRED",
            ("case", "reconcile_deferred_amount"): "DEFERRED",
            ("case", "withdrawn_amount"): "WITHDRAWN",
            ("case", "still_deferred_amount"): "STILL DEFERRED",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "case" and "cases by reference" in request.title.casefold():
        labels = {
            ("case", "office_name"): "Office",
            ("subdivision_hierarchy", "circle_name"): "Circle",
            ("subdivision_hierarchy", "division_name"): "Division",
            ("subdivision_hierarchy", "subdivision_name"): "Sub-Division",
            ("case", "party_office_name"): "Party Office",
            ("case", "case_type"): "Case Type",
            ("case", "case_number"): "Case No",
            ("case", "title"): "Case Title",
            ("case", "plaintiff"): "Plaintiff",
            ("case", "defendant"): "Defendant",
            ("nature_of_case", "nature_of_case_name"): "Nature of Case",
            ("nature_of_dispute", "nature_of_dispute_name"): "Nature of Dispute",
            ("advocate", "name"): "Advocate",
            ("advocate", "advocate_type"): "Advocate Type",
            ("advocate", "contact_no"): "Advocate Contact",
            ("advocate", "address"): "Advocate Address",
            ("case", "court_name"): "Court",
            ("case", "judge_name"): "Judge",
            ("case_status", "case_status_name"): "Case Status",
            ("case", "filing_date"): "Institution Date",
            ("case_proceeding", "hearing_date"): "Next Hearing",
            ("case_proceeding", "disputed_amount"): "Disputed Amount",
            ("case_proceeding", "deferred_amount"): "Deferred Amount",
            ("case_proceeding", "recovered_amount"): "Recoverable Amount",
            ("case", "reference_number"): "Reference No",
            ("case", "file_number"): "File No",
            ("case", "computer_number"): "Computer No",
            ("case", "computer_date"): "Computer Date",
            ("case", "diary_number"): "Diary No",
            ("case", "diary_date"): "Diary Date",
            ("case", "printing_date"): "Printing Date",
            ("case", "fir_number"): "FIR No",
            ("case", "fir_date"): "FIR Date",
            ("case", "police_station"): "Police Station",
            ("case", "offence_sections"): "Offence (Sections)",
            ("case", "bail_status"): "Bail Status",
            ("case", "trial_status"): "Trial Status",
            ("case", "employee_involved"): "Employee Involved",
            ("case", "fir_amount"): "Amount Involved in FIR",
            ("case", "remarks"): "Remarks",
            ("lms_user", "user_name"): "Entered By",
        }
        label = labels.get((item.entity, item.field))
        if label is not None:
            return label
    if request.entity == "case" and "archived cases" in request.title.casefold():
        archived_labels = {
            ("case", "court_name"): "Court Name",
            ("case", "party_office_name"): "Party Office",
        }
        label = archived_labels.get((item.entity, item.field))
        if label is not None:
            return label
        if item.entity == "case_status" and item.field == "case_status_name":
            return "Category"
    field = registry.get_field(item.entity, item.field)
    if item.entity == request.entity:
        return field.label
    return f"{item.entity.replace('_', ' ').title()} — {field.label}"


class OracleReadOnlyDataAccess:
    """Execute allowlisted Oracle SELECT statements; never writes."""

    def __init__(
        self,
        engine: Engine,
        *,
        registry: SchemaRegistry = ORACLE_SCHEMA_REGISTRY,
        schema: str | None = None,
    ) -> None:
        if engine.dialect.name != "oracle":
            raise ValueError("OracleReadOnlyDataAccess requires an Oracle engine.")
        self._engine = engine
        self._registry = registry
        self._schema = schema
        enable_read_only_transactions(engine)
        enable_oracle_call_timeout(engine, settings.oracle_call_timeout_ms)

    def _is_valid_missing_value_scan(self, request: OracleQuery) -> bool:
        """Recognize only the deterministic all-visible-physical-fields NULL scan."""
        if request.title.casefold() != (
            f"{request.entity.title()} with null values".casefold()
        ):
            return False
        if request.filters or request.sort_by or not request.any_of:
            return False

        entity = self._registry.get_entity(request.entity)
        expected_columns = {
            (request.entity, name)
            for name, field in entity.fields.items()
            if field.displayable
        }
        actual_columns = {
            (item.entity, item.field)
            if isinstance(item, OracleFieldReference)
            else (request.entity, item)
            for item in request.columns
        }
        expected_filters = {
            (request.entity, name)
            for name, field in entity.fields.items()
            if field.filterable and field.displayable and not field.virtual
        }
        actual_filters = {
            (item.entity or request.entity, item.field)
            for item in request.any_of
        }
        return (
            len(request.columns) == len(expected_columns)
            and actual_columns == expected_columns
            and len(request.any_of) == len(expected_filters)
            and actual_filters == expected_filters
            and all(
                item.operator == "is_null" and item.value is None
                for item in request.any_of
            )
        )

    def _validate(self, request: OracleQuery) -> None:
        entity = self._registry.get_entity(request.entity)
        monthly_payments_report = (
            request.entity == "advocate_payment"
            and request.title.casefold() == "monthly payments due"
        )
        if request.entity not in ORACLE_SEARCHABLE_ENTITIES and not monthly_payments_report:
            raise ValueError(
                f"'{request.entity}' is supporting data, not an original LMS search screen or report."
            )
        if not entity.physical_table:
            raise ValueError("Oracle entity has no reviewed physical table.")
        if request.entity == "consumer":
            identity_fields = {"customer_id", "reference_number"}
            identity_filters = [
                item
                for item in request.filters
                if (item.entity or request.entity) == request.entity
                and item.field in identity_fields
            ]
            if not identity_filters:
                raise ValueError(
                    "Consumer Profile searches require an exact Reference No "
                    "or Customer ID in mandatory filters."
                )
            if any(
                item.operator not in {"equals", "in"}
                for item in identity_filters
            ):
                raise ValueError(
                    "Consumer Profile identity anchors require exact matching."
                )
        missing_value_scan = self._is_valid_missing_value_scan(request)
        if request.entity == "case" and request.title.casefold() == "reconcile cases":
            unsupported_columns = [
                self._column_reference(request.entity, item)
                for item in request.columns
                if (
                    self._column_reference(request.entity, item).entity,
                    self._column_reference(request.entity, item).field,
                ) not in _RECONCILE_RESULT_FIELDS
            ]
            if unsupported_columns:
                raise ValueError(
                    "Reconcile Cases supports only its captured report columns."
                )
        cibs_references = [
            item
            for item in (*request.filters, *request.any_of, *request.sort_by)
            if (item.entity or request.entity) == "case"
            and item.field.startswith("cibs_")
        ]
        if cibs_references and not (
            request.entity == "case"
            and request.title.casefold() == "reconcile cases"
        ):
            raise ValueError(
                "CIBS aggregate fields are available only in the Reconcile Cases report."
            )
        if not 1 <= len(request.columns) <= MAX_COLUMNS:
            raise ValueError(f"Select between 1 and {MAX_COLUMNS} columns.")
        if len(request.columns) != len(set(request.columns)):
            raise ValueError("Duplicate selected fields are not allowed.")
        filter_limit = (
            MAX_MISSING_VALUE_FILTERS if missing_value_scan else MAX_FILTERS
        )
        if len(request.filters) + len(request.any_of) > filter_limit:
            raise ValueError(f"At most {filter_limit} filters are allowed.")
        if request.any_of and len(request.any_of) < 2:
            raise ValueError("The any_of group requires at least two conditions.")
        if len(request.sort_by) > 5:
            raise ValueError("At most 5 sort fields are allowed.")
        if not 1 <= request.limit <= settings.query_max_limit:
            raise ValueError(
                f"Limit must be between 1 and {settings.query_max_limit}."
            )
        if (
            isinstance(request.offset, bool)
            or not isinstance(request.offset, int)
            or not 0 <= request.offset <= MAX_OFFSET
        ):
            raise ValueError(f"Offset must be between 0 and {MAX_OFFSET}.")

        column_refs = [
            self._column_reference(request.entity, item) for item in request.columns
        ]
        if len(column_refs) != len(set(column_refs)):
            raise ValueError("Duplicate selected fields are not allowed.")
        referenced_entities = {item.entity for item in column_refs}
        referenced_entities.update(
            item.entity or request.entity
            for item in (*request.filters, *request.any_of, *request.sort_by)
        )
        for target in referenced_entities:
            self._registry.get_join_path(request.entity, target)

        for reference in column_refs:
            field = self._registry.get_field(reference.entity, reference.field)
            if not field.displayable:
                raise ValueError(
                    f"Field {reference.entity}.{reference.field} is not displayable."
                )
        for item in (*request.filters, *request.any_of):
            entity = item.entity or request.entity
            field = self._registry.get_field(entity, item.field)
            if not field.filterable:
                raise ValueError(
                    f"Field {entity}.{item.field} is not filterable."
                )
            self._validate_filter(field.data_type, item)
        for item in request.sort_by:
            entity = item.entity or request.entity
            field = self._registry.get_field(entity, item.field)
            if not field.sortable:
                raise ValueError(
                    f"Field {entity}.{item.field} is not sortable."
                )
            if item.direction not in {"asc", "desc"}:
                raise ValueError("Sort direction must be 'asc' or 'desc'.")

    @staticmethod
    def _column_reference(
        base_entity: str, item: str | OracleFieldReference
    ) -> OracleFieldReference:
        if isinstance(item, OracleFieldReference):
            return item
        return OracleFieldReference(base_entity, item)

    @staticmethod
    def _validate_filter(data_type: str, item: OracleFilter) -> None:
        operator = item.operator
        null_operators = {"is_null", "is_not_null", "is_empty", "is_not_empty"}
        if operator in null_operators:
            if operator in {"is_empty", "is_not_empty"} and data_type != "text":
                raise ValueError(f"{operator} is supported only for text fields.")
            if item.value is not None:
                raise ValueError(f"{operator} does not accept a value.")
            return
        if operator not in {
            "equals", "not_equals", "contains", "starts_with", "in",
            "greater_than", "less_than", "greater_or_equal", "less_or_equal",
        }:
            raise ValueError(f"Unsupported Oracle filter operator: {operator}.")
        values = item.value if operator == "in" else [item.value]
        if operator == "in":
            if not isinstance(values, (list, tuple)) or not values:
                raise ValueError("'in' requires a non-empty list.")
            if len(values) > MAX_IN_VALUES:
                raise ValueError(f"'in' supports at most {MAX_IN_VALUES} values.")
        elif isinstance(item.value, (list, tuple, dict, set)) or item.value is None:
            raise ValueError(f"{operator} requires one non-null scalar value.")

        for value in values:
            if data_type == "text":
                if not isinstance(value, str):
                    raise TypeError("Text filters require string values.")
                if len(value) > MAX_TEXT_LENGTH:
                    raise ValueError("Text filter values exceed 500 characters.")
                if operator in {
                    "greater_than", "less_than",
                    "greater_or_equal", "less_or_equal",
                }:
                    raise ValueError("Ordered comparisons are not supported for text.")
            elif data_type == "numeric":
                if isinstance(value, bool) or not isinstance(
                    value, (int, float, Decimal)
                ):
                    raise TypeError("Numeric filters require numeric values.")
                if not Decimal(str(value)).is_finite():
                    raise ValueError("Numeric filter values must be finite.")
                if operator in {"contains", "starts_with"}:
                    raise ValueError(f"{operator} is not supported for numeric fields.")
            elif data_type == "date":
                if isinstance(value, str):
                    try:
                        parsed_date = date.fromisoformat(value)
                    except ValueError:
                        raise ValueError(
                            "Date filters require YYYY-MM-DD values."
                        ) from None
                    if parsed_date.isoformat() != value:
                        raise ValueError(
                            "Date filters require YYYY-MM-DD values."
                        )
                elif not isinstance(value, (date, datetime)):
                    raise TypeError("Date filters require YYYY-MM-DD values.")
                if operator in {"contains", "starts_with"}:
                    raise ValueError(f"{operator} is not supported for date fields.")
            else:
                raise ValueError(f"Unsupported Oracle field type: {data_type}.")

    @staticmethod
    def _filter_expression(column, data_type: str, item: OracleFilter):
        operator = item.operator
        value = item.value
        if operator == "is_null":
            return column.is_(None)
        if operator == "is_not_null":
            return column.is_not(None)
        if operator == "is_empty":
            return or_(column.is_(None), column == "")
        if operator == "is_not_empty":
            return column.is_not(None) & (column != "")
        if data_type == "date":
            if isinstance(value, str):
                value = date.fromisoformat(value)
            elif isinstance(value, (list, tuple)):
                value = [
                    date.fromisoformat(v) if isinstance(v, str) else v
                    for v in value
                ]

            def calendar_bounds(item):
                if isinstance(item, datetime):
                    return None
                if isinstance(item, date):
                    start = datetime.combine(item, datetime.min.time())
                    end = datetime.combine(item + timedelta(days=1), datetime.min.time())
                    return start, end
                return None

            if operator in {"equals", "not_equals"}:
                bounds = calendar_bounds(value)
                if bounds is not None:
                    start, end = bounds
                    same_calendar_day = and_(column >= start, column < end)
                    return (
                        same_calendar_day
                        if operator == "equals"
                        else ~same_calendar_day
                    )
            if operator == "in":
                day_conditions = []
                exact_values = []
                for filter_value in value:
                    bounds = calendar_bounds(filter_value)
                    if bounds is None:
                        exact_values.append(filter_value)
                    else:
                        start, end = bounds
                        day_conditions.append(and_(column >= start, column < end))
                if exact_values:
                    day_conditions.append(column.in_(exact_values))
                return or_(*day_conditions)
            if operator in {"greater_than", "greater_or_equal",
                            "less_than", "less_or_equal"}:
                bounds = calendar_bounds(value)
                if bounds is not None:
                    start, end = bounds
                    if operator == "greater_than":
                        return column >= end
                    if operator == "greater_or_equal":
                        return column >= start
                    if operator == "less_than":
                        return column < start
                    return column < end
        if operator == "in":
            return column.in_(value)
        if operator == "equals":
            return column == value
        if operator == "not_equals":
            return column != value
        if operator in {"contains", "starts_with"}:
            escaped = value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
            pattern = f"%{escaped}%" if operator == "contains" else f"{escaped}%"
            return column.ilike(pattern, escape="!")
        if operator == "greater_than":
            return column > value
        if operator == "less_than":
            return column < value
        if operator == "greater_or_equal":
            return column >= value
        if operator == "less_or_equal":
            return column <= value
        raise ValueError(f"Unsupported Oracle filter operator: {operator}.")

    @staticmethod
    def _format_value(value: Any) -> str:
        """Convert Oracle scalar and LOB values into display-safe text."""
        if value is None:
            return ""
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        read_lob = getattr(value, "read", None)
        if callable(read_lob):
            value = read_lob()
            if value is None:
                return ""
        return str(value)

    @staticmethod
    def _column(table: Table, physical_name: str):
        """Resolve physical columns, including Oracle's ROWID pseudocolumn."""
        if physical_name == "ROWID":
            # ROWID is a fixed Oracle pseudocolumn, not user-supplied SQL.
            return literal_column("ROWID")
        column = table.c.get(physical_name)
        if column is not None:
            return column
        normalized_name = physical_name.casefold()
        matches = [
            candidate
            for candidate in table.columns
            if candidate.name.casefold() == normalized_name
            or candidate.key.casefold() == normalized_name
        ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise ValueError(
                f"Reviewed Oracle column {physical_name!r} is ambiguous "
                f"in reflected table {table.name!r}."
            )
        raise ValueError(
            f"Reviewed Oracle column {physical_name!r} was not found "
            f"in reflected table {table.name!r}."
        )

    def _selected_expression(self, table: Table, entity_name: str, field):
        """Build a selected value without exposing unresolved physical IDs."""
        if entity_name == "advocate" and field.name == "name_contact":
            name = self._column(table, "AdvocateName")
            contact = self._column(table, "ContactNo")
            return case(
                (contact.is_not(None), name.concat(" / ").concat(contact)),
                else_=name,
            )
        if field.virtual:
            return literal_column("NULL")
        return self._column(table, field.physical_column)

    def _field_filter_expression(
        self, table: Table, entity_name: str, field, item: OracleFilter
    ):
        """Build safe predicates for physical and reviewed composite fields."""
        if entity_name == "advocate" and field.name == "name_contact":
            name = self._column(table, "AdvocateName")
            contact = self._column(table, "ContactNo")
            operator = item.operator
            if operator in {"not_equals", "is_null", "is_empty"}:
                return and_(
                    self._filter_expression(name, "text", item),
                    self._filter_expression(contact, "text", item),
                )
            if operator in {
                "equals", "in", "contains", "starts_with",
                "is_not_null", "is_not_empty",
            }:
                return or_(
                    self._filter_expression(name, "text", item),
                    self._filter_expression(contact, "text", item),
                )
        return self._filter_expression(
            self._column(table, field.physical_column), field.data_type, item
        )

    def _build_statement(self, table: Table, request: OracleQuery):
        selected = []
        for index, item in enumerate(request.columns):
            field = self._registry.get_field(
                request.entity, self._column_reference(request.entity, item).field
            )
            selected.append(
                self._selected_expression(table, request.entity, field).label(
                    f"result_{index}"
                )
            )
        statement = select(*selected).select_from(table)
        conditions = [
            self._field_filter_expression(
                table,
                request.entity,
                self._registry.get_field(request.entity, item.field),
                item,
            )
            for item in request.filters
        ]
        if conditions:
            statement = statement.where(and_(*conditions))
        if request.any_of:
            any_conditions = [
                self._field_filter_expression(
                    table,
                    request.entity,
                    self._registry.get_field(request.entity, item.field),
                    item,
                )
                for item in request.any_of
            ]
            statement = statement.where(or_(*any_conditions))
        ordered_columns = set()
        for item in request.sort_by:
            field = self._registry.get_field(request.entity, item.field)
            column = self._column(table, field.physical_column)
            statement = statement.order_by(
                column.desc() if item.direction == "desc" else column.asc()
            )
            ordered_columns.add(field.physical_column)

        # Stable key tie-breakers prevent rows moving between OFFSET pages
        # when the user-selected sort field contains duplicate values.
        for key_column in self._registry.get_entity(request.entity).key_columns:
            if key_column not in ordered_columns:
                statement = statement.order_by(self._column(table, key_column).asc())

        return statement.offset(request.offset).limit(request.limit)

    def execute_search_plan(
        self, plan: SearchPlan, *, offsets: dict[int, int] | None = None
    ) -> list[dict[str, Any]]:
        """Translate validated plans into allowlisted Oracle SELECTs with paging."""
        offsets = offsets or {}
        if any(
            isinstance(index, bool)
            or not isinstance(index, int)
            or index < 0
            or isinstance(offset, bool)
            or not isinstance(offset, int)
            or not 0 <= offset <= MAX_OFFSET
            for index, offset in offsets.items()
        ):
            raise ValueError(
                f"Result-table offsets must be integers between 0 and {MAX_OFFSET}."
            )
        if any(index >= len(plan.result_tables) for index in offsets):
            raise ValueError("Result-table offset index is outside the search plan.")

        results: list[dict[str, Any]] = []
        for table_index, table in enumerate(plan.result_tables):
            request = OracleQuery(
                entity=table.base_entity,
                columns=tuple(
                    OracleFieldReference(item.entity, item.field)
                    for item in table.columns
                ),
                filters=tuple(
                    OracleFilter(
                        item.field, item.operator, item.value,
                        entity=(
                            item.entity if item.entity != table.base_entity else None
                        ),
                    )
                    for item in table.filters
                ),
                any_of=tuple(
                    OracleFilter(
                        item.field, item.operator, item.value, entity=item.entity
                    )
                    for item in table.any_of
                ),
                sort_by=tuple(
                    OracleSort(
                        item.field, item.direction,
                        entity=(
                            item.entity if item.entity != table.base_entity else None
                        ),
                    )
                    for item in table.sort_by
                ),
                limit=table.limit,
                offset=offsets.get(table_index, 0),
                title=table.title,
            )
            is_full_directory = (
                request.entity in {
                    "advocate",
                    "direction_case",
                    "advocate_payment",
                    "court_clerk",
                    "court",
                    "party_office",
                }
                and request.limit >= min(500, settings.query_max_limit)
                and not request.filters
                and not request.any_of
            )
            if (
                request.entity == "case"
                and request.title.casefold() == "reconcile cases"
            ):
                self._validate(request)
                results.extend(self._execute_reconcile_cases(request))
                continue
            if not is_full_directory:
                results.extend(self.execute_search(request))
                continue

            batch_size = min(500, settings.query_max_limit)
            offset = request.offset
            combined = None
            while True:
                batch_request = OracleQuery(
                    entity=request.entity,
                    columns=request.columns,
                    filters=request.filters,
                    any_of=request.any_of,
                    sort_by=request.sort_by,
                    limit=batch_size,
                    offset=offset,
                    title=request.title,
                )
                batch_results = self.execute_search(batch_request)
                if combined is None:
                    combined = batch_results
                else:
                    if len(batch_results) != len(combined):
                        raise ValueError("Oracle directory batch shape changed.")
                    for index, item in enumerate(batch_results):
                        combined[index]["table"].rows.extend(item["table"].rows)
                fetched = len(batch_results[0]["table"].rows) if batch_results else 0
                if fetched < batch_size:
                    break
                offset += batch_size
                if offset > MAX_OFFSET:
                    raise ValueError(
                        "Oracle directory exceeds the safe 100,000-row retrieval "
                        "boundary. Narrow the search to continue."
                    )
            results.extend(combined or [])
        return results

    def _execute_reconcile_cases(self, request: OracleQuery) -> list[dict[str, Any]]:
        """Execute the captured CIBS aggregate, excluding cases already in LMS."""
        from app.data_access.reconcile_cibs import (
            RECONCILE_CASES_SQL,
            build_reconcile_query_parts,
        )

        requested_fields = [
            self._column_reference(request.entity, item)
            for item in request.columns
        ]
        selected = [
            (
                _result_column_label(request, item, self._registry),
                _RECONCILE_RESULT_FIELDS[(item.entity, item.field)][1],
            )
            for item in requested_fields
        ]
        where_sql, filter_params, order_sql = build_reconcile_query_parts(
            request.filters, request.any_of, request.sort_by
        )
        sql = str(RECONCILE_CASES_SQL).replace(
            "/*__RECONCILE_FILTERS__*/", where_sql
        ).replace("/*__RECONCILE_ORDER__*/", order_sql)
        # The supplied LMS query's authorityType=1 is the captured default.
        params = {
            "authority_type": 1,
            "circle": None,
            "division": None,
            "sub_division": None,
            "authority_subtype": None,
            "reference_no": None,
            "date_from": None,
            "date_to": None,
            "date_to_exclusive": None,
            "minimum_deferred": None,
            "sort_by": "outstanding",
            "offset": request.offset,
            "limit": request.limit,
        }
        params.update(filter_params)
        with self._engine.connect() as connection, connection.begin():
            records = connection.execute(text(sql), params).mappings().all()

        rows = [
            {
                label: self._format_value(record[source_field])
                for label, source_field in selected
            }
            for record in records
        ]
        labels = [label for label, _source_field in selected]
        return [{"title": request.title, "table": SearchResultTable(
            columns=labels, rows=rows
        )}]

    def execute_search(self, request: OracleQuery) -> list[dict[str, Any]]:
        """Run one reviewed Oracle SELECT and normalize its result."""
        self._validate(request)
        column_refs = [
            self._column_reference(request.entity, item) for item in request.columns
        ]
        referenced_entities = {request.entity}
        referenced_entities.update(item.entity for item in column_refs)
        referenced_entities.update(
            item.entity or request.entity
            for item in (*request.filters, *request.any_of, *request.sort_by)
        )
        # Reflect intermediate entities on approved paths as well as explicitly
        # selected entities; a valid path may contain bridge entities.
        for target in tuple(referenced_entities):
            for relationship in self._registry.get_join_path(request.entity, target):
                referenced_entities.add(relationship.left_entity)
                referenced_entities.add(relationship.right_entity)
        metadata = MetaData()
        with self._engine.connect() as connection, connection.begin():
            tables = {}
            inspector = inspect(connection)
            available_tables_by_schema = {}
            for entity_name in sorted(referenced_entities):
                mapping = ORACLE_ENTITIES[entity_name]
                definition = self._registry.get_entity(entity_name)
                schema = mapping.schema or self._schema
                if mapping.schema is not None and mapping.schema != self._schema:
                    # Cross-schema mappings (currently AMS tariff) retain their
                    # reviewed owner-qualified name. The LMS account's catalog
                    # visibility for other owners is not consistent enough to
                    # resolve them through the LMS schema inspector.
                    reflected_name = definition.physical_table
                else:
                    if schema not in available_tables_by_schema:
                        available_tables_by_schema[schema] = inspector.get_table_names(
                            schema=schema
                        )
                    reflected_name = resolve_oracle_table_name(
                        definition.physical_table,
                        available_tables_by_schema[schema],
                    )
                    if reflected_name is None:
                        qualified_name = (
                            f"{schema}.{definition.physical_table}"
                            if schema else definition.physical_table
                        )
                        raise ValueError(
                            "Reviewed Oracle table could not be resolved unambiguously "
                            f"through SQLAlchemy reflection: {qualified_name}"
                        )
                tables[entity_name] = Table(
                    reflected_name,
                    metadata,
                    schema=schema,
                    autoload_with=connection,
                )
            if len(referenced_entities) == 1:
                statement = self._build_statement(tables[request.entity], request)
                records = connection.execute(statement).mappings().all()
            elif self._is_latest_proceeding_amount_query(request):
                statement = self._build_latest_proceeding_statement(tables, request)
                records = connection.execute(statement).mappings().all()
            else:
                paths = [
                    self._registry.get_join_path(request.entity, target)
                    for target in referenced_entities
                    if target != request.entity
                ]
                relationships = {
                    relationship.name: relationship
                    for path in paths
                    for relationship in path
                }
                if any(
                    relationship.cardinality != "many_to_one"
                    for relationship in relationships.values()
                ):
                    return self._execute_one_to_many(
                        connection, tables, request, tuple(relationships.values())
                    )
                statement = self._build_joined_statement(tables, request)
                records = connection.execute(statement).mappings().all()

        labels = [
            _result_column_label(request, item, self._registry)
            for item in column_refs
        ]
        if len(labels) != len(set(labels)):
            raise ValueError("Selected fields produce duplicate result labels.")
        rows = []
        for record in records:
            row = {}
            for index, label in enumerate(labels):
                value = record[f"result_{index}"]
                row[label] = self._format_value(value)
            rows.append(row)
        return [{"title": request.title, "table": SearchResultTable(
            columns=labels, rows=rows
        )}]

    def _execute_one_to_many(
        self,
        connection,
        tables: dict[str, Table],
        request: OracleQuery,
        relationships: tuple,
    ) -> list[dict[str, Any]]:
        """Paginate unique parents first, then fetch their bounded child rows."""
        if len(relationships) != 1 or len(tables) != 2:
            raise ValueError(
                "Only a direct, single one-to-many relationship is supported."
            )
        relationship = relationships[0]
        if (
            relationship.cardinality != "one_to_many"
            or relationship.left_entity != request.entity
            or relationship.right_entity not in tables
            or relationship.left_column
            not in self._registry.get_entity(request.entity).key_columns
            or relationship.join_type not in {"inner", "left_outer"}
        ):
            raise ValueError("Unsafe one-to-many relationship shape.")

        child_entity = relationship.right_entity
        parent_refs = [
            self._column_reference(request.entity, item)
            for item in request.columns
            if self._column_reference(request.entity, item).entity == request.entity
        ]
        child_refs = [
            self._column_reference(request.entity, item)
            for item in request.columns
            if self._column_reference(request.entity, item).entity == child_entity
        ]
        if not parent_refs or not child_refs:
            raise ValueError(
                "One-to-many results require at least one parent and one child column."
            )

        parent = tables[request.entity]
        child = tables[child_entity]

        def condition(item: OracleFilter):
            target = item.entity or request.entity
            field = self._registry.get_field(target, item.field)
            table = tables[target]
            return self._field_filter_expression(table, target, field, item)

        parent_filters = [
            condition(item)
            for item in request.filters
            if (item.entity or request.entity) == request.entity
        ]
        child_filters = [
            condition(item)
            for item in request.filters
            if (item.entity or request.entity) == child_entity
        ]
        parent_any = [
            item for item in request.any_of
            if (item.entity or request.entity) == request.entity
        ]
        child_any = [
            item for item in request.any_of
            if (item.entity or request.entity) == child_entity
        ]
        if parent_any and child_any:
            raise ValueError(
                "OR conditions cannot span parent and child entities in a split result."
            )

        child_predicates = list(child_filters)
        if child_any:
            child_predicates.append(or_(*(condition(item) for item in child_any)))
        parent_predicates = list(parent_filters)
        if parent_any:
            parent_predicates.append(or_(*(condition(item) for item in parent_any)))

        parent_key = self._column(parent, relationship.left_column)
        child_key = self._column(child, relationship.right_column)
        child_exists = exists(
            select(1).select_from(child).where(
                child_key == parent_key,
                *child_predicates,
            )
        ).correlate(parent)
        if relationship.join_type == "inner" or child_predicates:
            parent_predicates.append(child_exists)

        parent_labels = [
            self._registry.get_field(item.entity, item.field).label
            for item in parent_refs
        ]
        child_labels = [
            self._registry.get_field(item.entity, item.field).label
            for item in child_refs
        ]
        if len(parent_labels) != len(set(parent_labels)):
            raise ValueError("Parent result contains duplicate labels.")
        if len(child_labels + ["Parent Case ID"]) != len(
            set(child_labels + ["Parent Case ID"])
        ):
            raise ValueError("Child result contains duplicate labels.")

        parent_selected = [
            self._column(
                parent,
                self._registry.get_field(item.entity, item.field).physical_column,
            ).label(f"parent_{index}")
            for index, item in enumerate(parent_refs)
        ]
        parent_statement = select(
            *parent_selected, parent_key.label("__parent_key")
        ).select_from(parent)
        if parent_predicates:
            parent_statement = parent_statement.where(and_(*parent_predicates))

        parent_ordered = set()
        for item in request.sort_by:
            target = item.entity or request.entity
            if target != request.entity:
                continue
            field = self._registry.get_field(target, item.field)
            column = self._column(parent, field.physical_column)
            parent_statement = parent_statement.order_by(
                column.desc() if item.direction == "desc" else column.asc()
            )
            parent_ordered.add(field.physical_column)
        for key_column in self._registry.get_entity(request.entity).key_columns:
            if key_column not in parent_ordered:
                parent_statement = parent_statement.order_by(self._column(parent, key_column).asc())
        parent_statement = parent_statement.offset(request.offset).limit(request.limit)

        parent_records = connection.execute(parent_statement).mappings().all()
        parent_ids = [record["__parent_key"] for record in parent_records]
        parent_rows = []
        for record in parent_records:
            parent_rows.append({
                label: (
                    record[f"parent_{index}"].isoformat()
                    if isinstance(record[f"parent_{index}"], (date, datetime))
                    else "" if record[f"parent_{index}"] is None
                    else str(record[f"parent_{index}"])
                )
                for index, label in enumerate(parent_labels)
            })

        child_rows = []
        if parent_ids:
            child_selected = [
                self._column(
                    child,
                    self._registry.get_field(item.entity, item.field).physical_column,
                ).label(f"child_{index}")
                for index, item in enumerate(child_refs)
            ]
            child_statement = select(
                *child_selected, child_key.label("__parent_key")
            ).where(child_key.in_(parent_ids))
            if child_predicates:
                child_statement = child_statement.where(and_(*child_predicates))
            child_ordered = set()
            for item in request.sort_by:
                target = item.entity or request.entity
                if target != child_entity:
                    continue
                field = self._registry.get_field(target, item.field)
                column = self._column(child, field.physical_column)
                child_statement = child_statement.order_by(
                    column.desc() if item.direction == "desc" else column.asc()
                )
                child_ordered.add(field.physical_column)
            for key_column in self._registry.get_entity(child_entity).key_columns:
                if key_column not in child_ordered:
                    child_statement = child_statement.order_by(self._column(child, key_column).asc())
            child_records = connection.execute(
                child_statement.limit(MAX_CHILD_ROWS + 1)
            ).mappings().all()
            if len(child_records) > MAX_CHILD_ROWS:
                raise ValueError(
                    f"Child result exceeds the {MAX_CHILD_ROWS}-row safety limit; "
                    "narrow the search or reduce the parent page size."
                )
            for record in child_records:
                row = {
                    label: (
                        record[f"child_{index}"].isoformat()
                        if isinstance(record[f"child_{index}"], (date, datetime))
                        else "" if record[f"child_{index}"] is None
                        else str(record[f"child_{index}"])
                    )
                    for index, label in enumerate(child_labels)
                }
                row["Parent Case ID"] = str(record["__parent_key"])
                child_rows.append(row)

        return [
            {
                "title": f"{request.title} — Parent Records",
                "table": SearchResultTable(columns=parent_labels, rows=parent_rows),
            },
            {
                "title": f"{request.title} — Related Records",
                "table": SearchResultTable(
                    columns=child_labels + ["Parent Case ID"], rows=child_rows
                ),
            },
        ]

    @staticmethod
    def _is_latest_proceeding_amount_query(request: OracleQuery) -> bool:
        """Use a single latest proceeding whenever a case query needs proceeding data."""
        if request.entity != "case":
            return False
        refs = [
            OracleReadOnlyDataAccess._column_reference(request.entity, item)
            for item in request.columns
        ]
        refs.extend(
            OracleFieldReference(item.entity or request.entity, item.field)
            for item in (*request.filters, *request.any_of, *request.sort_by)
        )
        return any(item.entity == "case_proceeding" for item in refs)

    def _build_latest_proceeding_statement(self, tables: dict[str, Table], request: OracleQuery):
        """Join each case to its latest proceeding and approved related lookups."""
        if not {"case", "case_proceeding"}.issubset(tables):
            raise ValueError("Latest-proceeding search requires case and proceeding tables.")
        cases, proceedings = tables["case"], tables["case_proceeding"]
        current_proceeding_reports = {
            "case details",
            "archived cases",
            "pending cases",
            "unattended cases",
            "initiated cases",
            "decided cases",
            "cases by reference",
            "cases up to 1 lac",
        }
        current_proceeding_report = (
            request.entity == "case"
            and request.title.casefold() in current_proceeding_reports
        )
        unattended_report = (
            current_proceeding_report
            and request.title.casefold() == "unattended cases"
        )
        ranked_statement = select(
            *proceedings.c,
            func.row_number().over(
                partition_by=self._column(proceedings, "CaseId"),
                order_by=self._column(proceedings, "CaseProceedingId").desc(),
            ).label("__latest_rank"),
        )
        if current_proceeding_report:
            # These LMS case screens display/filter the current proceeding.
            # HearingDateStatus=1 is the source marker; MAX(CaseProceedingId)
            # across all historical rows is not a valid substitute.
            ranked_statement = ranked_statement.where(
                self._column(proceedings, "HearingDateStatus") == 1
            )
        ranked = ranked_statement.subquery(
            quoted_name("latest_case_proceeding", True)
        )

        # CaseProceeding is joined through its ranked latest-row subquery.
        # Lookups attached to Cases and lookups attached to the latest
        # CaseProceeding row are resolved through their respective approved paths.
        join_targets = dict(tables)
        if "proceeding_case_status" in tables:
            # CaseStatus is also used by Cases.Category. The latest proceeding
            # status therefore needs a distinct SQL alias for the same lookup.
            join_targets["proceeding_case_status"] = tables[
                "proceeding_case_status"
            ].alias("latest_proceeding_case_status")
        related_entities = set(tables) - {"case", "case_proceeding"}
        paths = []
        for target in sorted(related_entities):
            # Proceeding status belongs to the ranked latest child row. Starting
            # from Case would select the one-to-many parent/child path instead.
            if target == "proceeding_case_status":
                paths.append(
                    (
                        "case_proceeding",
                        target,
                        self._registry.get_join_path("case_proceeding", target),
                    )
                )
                continue
            try:
                paths.append(
                    ("case", target, self._registry.get_join_path("case", target))
                )
            except ValueError:
                paths.append(
                    (
                        "case_proceeding",
                        target,
                        self._registry.get_join_path("case_proceeding", target),
                    )
                )
        ordered_relationships = []
        seen = set()
        connected = {"case", "case_proceeding"}
        for _, _, path in paths:
            for relationship in path:
                if relationship.name in seen:
                    continue
                if (
                    relationship.cardinality != "many_to_one"
                    or relationship.join_type not in {"inner", "left_outer"}
                ):
                    raise ValueError(
                        "Latest-proceeding lookups require approved many-to-one joins."
                    )
                if (
                    relationship.left_entity in connected
                    and relationship.right_entity not in connected
                ):
                    next_entity = relationship.right_entity
                elif (
                    relationship.right_entity in connected
                    and relationship.left_entity not in connected
                ):
                    next_entity = relationship.left_entity
                elif (
                    relationship.left_entity in connected
                    and relationship.right_entity in connected
                ):
                    continue
                else:
                    raise ValueError(
                        "Approved latest-proceeding lookup paths do not form a join tree."
                    )
                ordered_relationships.append(relationship)
                connected.add(next_entity)
                seen.add(relationship.name)
        if connected != ({"case", "case_proceeding"} | related_entities):
            raise ValueError("Could not construct all approved latest-proceeding lookups.")

        refs = [self._column_reference(request.entity, item) for item in request.columns]
        selected = []
        for index, ref in enumerate(refs):
            target = ranked if ref.entity == "case_proceeding" else join_targets[ref.entity]
            field = self._registry.get_field(ref.entity, ref.field)
            selected.append(
                self._selected_expression(target, ref.entity, field).label(
                    f"result_{index}"
                )
            )
        case_proceeding_join = (
            cases.outerjoin(
                ranked,
                self._column(cases, "CaseId") == self._column(ranked, "CaseId"),
            )
            if current_proceeding_report
            else cases.join(
                ranked,
                self._column(cases, "CaseId") == self._column(ranked, "CaseId"),
            )
        )
        statement = select(*selected).select_from(case_proceeding_join)
        if unattended_report:
            hearing_date = self._column(ranked, "DateOfHearing")
            statement = statement.where(
                or_(
                    self._column(ranked, "CaseProceedingId").is_(None),
                    hearing_date.is_(None),
                    hearing_date < (func.sysdate() - 3),
                )
            )
        elif current_proceeding_report:
            # Preserve case rows that have no marked current proceeding. A
            # requested hearing-date filter still excludes NULL naturally.
            statement = statement.where(
                or_(
                    self._column(ranked, "CaseProceedingId").is_(None),
                    self._column(ranked, "__latest_rank") == 1,
                )
            )
        else:
            statement = statement.where(self._column(ranked, "__latest_rank") == 1)
        joined_entities = {"case", "case_proceeding"}
        for relationship in ordered_relationships:
            left = (
                ranked if relationship.left_entity == "case_proceeding"
                else join_targets[relationship.left_entity]
            )
            right = (
                ranked if relationship.right_entity == "case_proceeding"
                else join_targets[relationship.right_entity]
            )
            left_column = self._column(left, relationship.left_column)
            right_column = self._column(right, relationship.right_column)
            if relationship.right_column_cast == "number":
                right_column = func.to_number(right_column)
            elif relationship.right_column_cast is not None:
                raise ValueError("Unsupported approved relationship column cast.")

            left_joined = relationship.left_entity in joined_entities
            right_joined = relationship.right_entity in joined_entities
            if left_joined == right_joined:
                raise ValueError("Approved lookup joins do not form a simple join tree.")
            if relationship.join_type == "left_outer" and not left_joined:
                raise ValueError(
                    "LEFT OUTER relationships must preserve their left entity."
                )
            next_table = right if left_joined else left
            if next_table is ranked:
                raise ValueError("Latest proceeding row is already joined.")
            statement = statement.join(
                next_table,
                left_column == right_column,
                isouter=relationship.join_type == "left_outer",
            )
            joined_entities.add(
                relationship.right_entity if left_joined else relationship.left_entity
            )

        def expression(item: OracleFilter):
            entity = item.entity or request.entity
            target = ranked if entity == "case_proceeding" else join_targets[entity]
            field = self._registry.get_field(entity, item.field)
            return self._field_filter_expression(target, entity, field, item)

        if request.filters:
            statement = statement.where(
                and_(*(expression(item) for item in request.filters))
            )
        if request.any_of:
            statement = statement.where(
                or_(*(expression(item) for item in request.any_of))
            )
        for item in request.sort_by:
            entity = item.entity or request.entity
            target = ranked if entity == "case_proceeding" else tables[entity]
            field = self._registry.get_field(entity, item.field)
            column = self._column(target, field.physical_column)
            statement = statement.order_by(
                column.desc() if item.direction == "desc" else column.asc()
            )
        ordered_case_keys = set()
        for item in request.sort_by:
            entity = item.entity or request.entity
            if entity == "case":
                ordered_case_keys.add(
                    self._registry.get_field(entity, item.field).physical_column
                )
        for key_column in self._registry.get_entity("case").key_columns:
            if key_column not in ordered_case_keys:
                statement = statement.order_by(self._column(cases, key_column).asc())
        return statement.offset(request.offset).limit(request.limit)

    def _build_joined_statement(
        self, tables: dict[str, Table], request: OracleQuery
    ):
        """Build joins exclusively from approved registry paths and fixed metadata."""
        paths = [
            self._registry.get_join_path(request.entity, target)
            for target in sorted(tables)
            if target != request.entity
        ]
        ordered_relationships = []
        seen = set()
        connected = {request.entity}
        for path in paths:
            for relationship in path:
                if relationship.name in seen:
                    continue
                if (
                    relationship.left_entity in connected
                    and relationship.right_entity not in connected
                ):
                    next_entity = relationship.right_entity
                elif (
                    relationship.right_entity in connected
                    and relationship.left_entity not in connected
                ):
                    next_entity = relationship.left_entity
                elif (
                    relationship.left_entity in connected
                    and relationship.right_entity in connected
                ):
                    continue
                else:
                    raise ValueError(
                        "Approved join paths do not form a safe join tree."
                    )
                ordered_relationships.append(relationship)
                connected.add(next_entity)
                seen.add(relationship.name)

        if connected != set(tables):
            raise ValueError("Could not construct a complete approved join tree.")

        # Reject row-multiplying relationships before resolving selected columns.
        # OFFSET/LIMIT over joined rows can split or duplicate parent records.
        if any(
            relationship.cardinality != "many_to_one"
            for relationship in ordered_relationships
        ):
            raise ValueError(
                "One-to-many and many-to-many joins require a parent-key "
                "pagination strategy and are not enabled."
            )

        references = [
            self._column_reference(request.entity, item) for item in request.columns
        ]
        selected = [
            self._column(
                tables[item.entity],
                self._registry.get_field(item.entity, item.field).physical_column,
            ).label(f"result_{index}")
            for index, item in enumerate(references)
        ]
        statement = select(*selected).select_from(tables[request.entity])
        joined_entities = {request.entity}
        for relationship in ordered_relationships:
            left = tables[relationship.left_entity]
            right = tables[relationship.right_entity]
            if relationship.join_type not in {"inner", "left_outer"}:
                raise ValueError("Unsupported approved relationship join type.")
            left_column = self._column(left, relationship.left_column)
            right_column = self._column(right, relationship.right_column)
            if relationship.right_column_cast == "number":
                # Live validation confirmed all lookup keys are numeric.
                right_column = func.to_number(right_column)
            elif relationship.right_column_cast is not None:
                raise ValueError("Unsupported approved relationship column cast.")
            left_joined = relationship.left_entity in joined_entities
            right_joined = relationship.right_entity in joined_entities
            if left_joined == right_joined:
                raise ValueError("Approved joins do not form a simple join tree.")
            if relationship.join_type == "left_outer" and not left_joined:
                raise ValueError(
                    "LEFT OUTER relationships can only be traversed from their "
                    "preserved left entity."
                )
            next_table = right if left_joined else left
            statement = statement.join(
                next_table,
                left_column == right_column,
                isouter=relationship.join_type == "left_outer",
            )
            joined_entities.add(
                relationship.right_entity if left_joined else relationship.left_entity
            )

        def expression(item: OracleFilter):
            entity = item.entity or request.entity
            field = self._registry.get_field(entity, item.field)
            return self._field_filter_expression(
                tables[entity], entity, field, item
            )

        if request.filters:
            statement = statement.where(
                and_(*(expression(item) for item in request.filters))
            )
        if request.any_of:
            statement = statement.where(
                or_(*(expression(item) for item in request.any_of))
            )
        for item in request.sort_by:
            entity = item.entity or request.entity
            field = self._registry.get_field(entity, item.field)
            column = self._column(tables[entity], field.physical_column)
            statement = statement.order_by(
                column.desc() if item.direction == "desc" else column.asc()
            )
        for key_column in self._registry.get_entity(request.entity).key_columns:
            statement = statement.order_by(
                self._column(tables[request.entity], key_column).asc()
            )
        return statement.offset(request.offset).limit(request.limit)


__all__ = [
    "OracleFieldReference",
    "OracleFilter",
    "OracleQuery",
    "OracleReadOnlyDataAccess",
    "OracleSort",
]
