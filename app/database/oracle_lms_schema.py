"""Reviewed, fail-closed mappings for the LMS Oracle test schema.

Only explicitly listed columns may be exposed to Smart Search. Physical Oracle
identifiers preserve their exact quoted/mixed-case spelling. This manifest is
metadata only; it does not execute queries or imply that unverified joins are
safe for production.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from app.database.oracle_metadata import OracleTable


@dataclass(frozen=True, slots=True)
class OracleFieldMapping:
    """Logical search field mapped to one reviewed physical Oracle column."""

    column: str
    label: str
    data_type: str
    displayable: bool = True
    filterable: bool = True
    sortable: bool = False


@dataclass(frozen=True, slots=True)
class OracleEntityMapping:
    """Reviewed Oracle table mapping for a logical LMS entity."""

    entity: str
    table: str
    key_columns: tuple[str, ...]
    key_review: str
    fields: Mapping[str, OracleFieldMapping]


@dataclass(frozen=True, slots=True)
class OracleRelationshipMapping:
    """Explicit join mapping; confidence describes the evidence, not a FK."""

    name: str
    left_entity: str
    left_column: str
    right_entity: str
    right_column: str
    cardinality: str
    join_type: str
    evidence: str
    production_ready: bool = False


def _fields(**items: OracleFieldMapping) -> Mapping[str, OracleFieldMapping]:
    return MappingProxyType(dict(items))


# Key columns are included for internal query identity only and are never
# displayable/filterable. Sensitive identifiers and document paths are omitted.
ORACLE_ENTITIES: Mapping[str, OracleEntityMapping] = MappingProxyType({
    "case": OracleEntityMapping(
        entity="case",
        table="Cases",
        key_columns=("CaseId",),
        key_review="declared_primary_key",
        fields=_fields(
            case_number=OracleFieldMapping("CaseNo", "Case Number", "text", sortable=True),
            title=OracleFieldMapping("CaseName", "Case Title", "text", sortable=True),
            category=OracleFieldMapping("CaseType", "Case Type", "numeric", sortable=True),
            status=OracleFieldMapping("Status", "Case Status", "numeric", sortable=True),
            filing_date=OracleFieldMapping("InstitutionDate", "Institution Date", "date", sortable=True),
            file_number=OracleFieldMapping("FileNo", "File Number", "text", sortable=True),
            diary_number=OracleFieldMapping("DiaryNo", "Diary Number", "text", sortable=True),
            plaintiff=OracleFieldMapping("Plaintiff", "Plaintiff", "text"),
            defendant=OracleFieldMapping("Defendant", "Defendant", "text"),
            judge_name=OracleFieldMapping("JudgeName", "Judge Name", "text"),
            remarks=OracleFieldMapping("Remarks", "Remarks", "text"),
        ),
    ),
    "advocate": OracleEntityMapping(
        entity="advocate",
        table="AdvocateInformation",
        key_columns=("AdvocateId",),
        key_review="candidate_key_not_declared_primary_key",
        fields=_fields(
            name=OracleFieldMapping("AdvocateName", "Advocate Name", "text", sortable=True),
            contact_no=OracleFieldMapping(
                "ContactNo", "Contact Number", "text",
                displayable=False, filterable=True,
            ),
            cnic=OracleFieldMapping(
                "CNIC", "CNIC", "text", displayable=False, filterable=True,
            ),
            ntn_no=OracleFieldMapping(
                "NTNNo", "NTN Number", "text",
                displayable=False, filterable=True,
            ),
            email=OracleFieldMapping(
                "Email", "Email", "text", displayable=False, filterable=True,
            ),
            advocate_type=OracleFieldMapping("AdvocateType", "Advocate Type", "text", sortable=True),
            status=OracleFieldMapping("Status", "Advocate Status", "numeric", sortable=True),
            appointment_type=OracleFieldMapping("AppointmentType", "Appointment Type", "text"),
            appointment_date=OracleFieldMapping("AppointmentDate", "Appointment Date", "date", sortable=True),
            expiry_date=OracleFieldMapping("ExpiryDate", "Expiry Date", "date", sortable=True),
            office_id=OracleFieldMapping("OfficeId", "Office ID", "numeric", displayable=False, filterable=True),
        ),
    ),
    "case_proceeding": OracleEntityMapping(
        entity="case_proceeding",
        table="CaseProceeding",
        key_columns=("CaseProceedingId",),
        key_review="candidate_key_not_declared_primary_key",
        fields=_fields(
            case_number=OracleFieldMapping("CaseNo", "Case Number", "text", sortable=True),
            hearing_date=OracleFieldMapping("DateOfHearing", "Hearing Date", "date", sortable=True),
            hearing_status=OracleFieldMapping("HearingDateStatus", "Hearing Status", "numeric", sortable=True),
            comments=OracleFieldMapping("Comments", "Proceeding Comments", "text"),
        ),
    ),
    "direction_case": OracleEntityMapping(
        entity="direction_case",
        table="DirectionCases",
        key_columns=("DirectionCaseId",),
        key_review="declared_primary_key",
        fields=_fields(
            file_number=OracleFieldMapping("FileNo", "File Number", "text", sortable=True),
            writ_petition_number=OracleFieldMapping("WPNo", "Writ Petition Number", "text", sortable=True),
            title=OracleFieldMapping("Title", "Title", "text", sortable=True),
            court_order_date=OracleFieldMapping("CourtOrderDate", "Court Order Date", "date", sortable=True),
            compliance_deadline=OracleFieldMapping("ComplianceDeadline", "Compliance Deadline", "date", sortable=True),
            received_on=OracleFieldMapping("ReceivedOn", "Received On", "date", sortable=True),
            nature_of_case=OracleFieldMapping("NatureOfCase", "Nature of Case", "text"),
            direction_to=OracleFieldMapping("DirectionTo", "Direction To", "text"),
            compliance_status=OracleFieldMapping("ComplianceStatus", "Compliance Status", "text", sortable=True),
            status=OracleFieldMapping("Status", "Status", "numeric", sortable=True),
        ),
    ),
})


ORACLE_RELATIONSHIPS: tuple[OracleRelationshipMapping, ...] = (
    OracleRelationshipMapping(
        name="case_advocate",
        left_entity="case",
        left_column="AdvocateId",
        right_entity="advocate",
        right_column="AdvocateId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Live test validation: AdvocateInformation.AdvocateId has 2,217 non-null "
            "unique values and zero duplicate groups; 21,343 of 22,036 non-null "
            "Cases.AdvocateId references matched, with 693 unmatched. LEFT OUTER JOIN "
            "preserves cases without an advocate match."
        ),
    ),
    OracleRelationshipMapping(
        name="case_proceedings",
        left_entity="case",
        left_column="CaseId",
        right_entity="case_proceeding",
        right_column="CaseId",
        cardinality="one_to_many",
        join_type="inner",
        evidence=(
            "Live test validation: all 155,975 CaseProceeding.CaseId references "
            "are non-null and matched a Cases row; CaseProceeding.CaseProceedingId "
            "has 155,975 non-null unique values and zero duplicate groups."
        ),
    ),
)


# Tables intentionally not enabled for general search. Some contain credentials,
# access-control data, customer PII, historical/deleted records, or unresolved
# semantics/joins. They remain discoverable through metadata inspection only.
EXCLUDED_TABLES: Mapping[str, str] = MappingProxyType({
    "TBL_CUSTOMERS": "Customer personal/contact/address and billing-related data requires separate approval.",
    "USERS": "Authentication and user personal data.",
    "Users": "Authentication and user personal data.",
    "SESSIONS": "Session payloads and network identifiers.",
    "PERSONAL_ACCESS_TOKENS": "Authentication tokens.",
    "PASSWORD_RESET_TOKENS": "Password-reset credentials.",
    "ACTIVITY_LOGS": "User activity and network metadata; separate audit policy required.",
    "Cases_History": "Historical snapshots are not current case records.",
    "CASES_HISTORY": "Historical snapshots are not current case records.",
    "CASES_DEL_HISTORY": "Deleted case records are excluded from current search.",
    "CaseProceeding_History": "Historical snapshots are not current proceedings.",
    "CASE_PROCEEDING_HISTORY": "Historical snapshots are not current proceedings.",
    "CASEPROCEEDING_DEL_HISTORY": "Deleted proceedings are excluded from current search.",
})


def _logical_oracle_type(data_type: str) -> str | None:
    """Normalize Oracle scalar types to the manifest's logical field types."""
    normalized = data_type.upper().strip()
    if normalized.startswith(("DATE", "TIMESTAMP")):
        return "date"
    if normalized.startswith(("NUMBER", "FLOAT", "INTEGER", "DECIMAL")):
        return "numeric"
    if normalized.startswith(
        ("VARCHAR", "NVARCHAR", "CHAR", "NCHAR", "CLOB", "NCLOB", "LONG")
    ):
        return "text"
    return None


def validate_oracle_mappings(
    tables: tuple[OracleTable, ...],
) -> tuple[str, ...]:
    """Return mapping errors against live Oracle metadata; never auto-expand."""
    discovered = {table.name: table for table in tables}
    errors: list[str] = []

    for entity in ORACLE_ENTITIES.values():
        table = discovered.get(entity.table)
        if table is None:
            errors.append(f"Missing mapped table: {entity.table}")
            continue

        columns_by_name = {column.name: column for column in table.columns}
        available_columns = set(columns_by_name)
        for key_column in entity.key_columns:
            if key_column not in available_columns:
                errors.append(f"Missing key column: {entity.table}.{key_column}")

        if entity.key_review == "declared_primary_key":
            actual_pk = tuple(table.primary_key)
            if actual_pk != entity.key_columns:
                errors.append(
                    f"Primary-key mismatch for {entity.table}: "
                    f"expected {entity.key_columns}, found {actual_pk}"
                )

        for logical_name, field in entity.fields.items():
            if field.column not in available_columns:
                errors.append(
                    f"Missing mapped column: {entity.table}.{field.column} "
                    f"(logical field {entity.entity}.{logical_name})"
                )
                continue

            actual_type = _logical_oracle_type(
                columns_by_name[field.column].data_type
            )
            if actual_type != field.data_type:
                errors.append(
                    f"Data-type mismatch for {entity.table}.{field.column}: "
                    f"expected {field.data_type}, found "
                    f"{actual_type or columns_by_name[field.column].data_type}"
                )

    for relation in ORACLE_RELATIONSHIPS:
        left = ORACLE_ENTITIES[relation.left_entity]
        right = ORACLE_ENTITIES[relation.right_entity]
        left_table = discovered.get(left.table)
        right_table = discovered.get(right.table)
        if left_table is None or right_table is None:
            continue
        if relation.left_column not in {c.name for c in left_table.columns}:
            errors.append(f"Missing join column: {left.table}.{relation.left_column}")
        if relation.right_column not in {c.name for c in right_table.columns}:
            errors.append(f"Missing join column: {right.table}.{relation.right_column}")

    return tuple(errors)


__all__ = [
    "EXCLUDED_TABLES",
    "ORACLE_ENTITIES",
    "ORACLE_RELATIONSHIPS",
    "OracleEntityMapping",
    "OracleFieldMapping",
    "OracleRelationshipMapping",
    "validate_oracle_mappings",
]
