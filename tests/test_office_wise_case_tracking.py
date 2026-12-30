from sqlalchemy import Column, Date, Integer, MetaData, String, Table
from sqlalchemy.dialects import oracle

from app.reports.office_wise_case_tracking import (
    build_area_office_tracking_statement,
    latest_proceeding_subquery,
    normalize_office_tracking_row,
)


def _tables():
    metadata = MetaData()
    offices = Table(
        "OfficeAddress", metadata,
        Column("OfficeAddressId", Integer, primary_key=True),
        Column("OfficeName", String(200)),
        Column("OfficeCode", Integer),
    )
    cases = Table(
        "Cases", metadata,
        Column("CaseId", Integer, primary_key=True),
        Column("SubdivisionCode", Integer),
        Column("CaseStatusId", Integer),
        Column("AdvocateId", Integer),
    )
    proceedings = Table(
        "CaseProceeding", metadata,
        Column("CaseProceedingId", Integer, primary_key=True),
        Column("CaseId", Integer),
        Column("DateOfHearing", Date),
        Column("HearingDateStatus", Integer),
    )
    directions = Table(
        "DirectionCases", metadata,
        Column("DirectionCaseId", Integer, primary_key=True),
        Column("ActionByOfficeId", Integer),
        Column("Status", Integer),
        Column("ComplianceStatus", String(100)),
    )
    return offices, cases, proceedings, directions


def test_office_tracking_statement_uses_office_address_and_separate_direction_aggregate():
    offices, cases, proceedings, directions = _tables()
    statement = build_area_office_tracking_statement(
        offices, cases, proceedings, directions, office_code=11561
    )
    compiled = statement.compile(dialect=oracle.dialect())
    sql = str(compiled)
    assert "OFFICEADDRESS" in sql.upper()
    assert "DIRECTIONCASES" not in sql.upper()
    assert "DIRECTIONS_AWAITED" in sql.upper()
    assert "SUBDIVISIONCODE" in sql.upper()
    assert compiled.params.get("OfficeCode_1") == 11561
    assert "ROW_NUMBER() OVER" in sql.upper()


def test_directions_awaited_is_explicitly_unknown_until_mapping_is_verified():
    offices, cases, proceedings, directions = _tables()
    statement = build_area_office_tracking_statement(
        offices, cases, proceedings, directions, office_code=11561
    )
    sql = str(
        statement.compile(
            dialect=oracle.dialect(), compile_kwargs={"literal_binds": True}
        )
    ).upper()
    assert "DIRECTIONCASES" not in sql
    assert "NULL AS BASIS" in sql
    assert "NULL AS DIRECTIONS_AWAITED" in sql


def test_latest_proceeding_is_ranked_per_case_by_descending_id():
    _, _, proceedings, _ = _tables()
    sql = str(
        latest_proceeding_subquery(proceedings).select().compile(
            dialect=oracle.dialect(), compile_kwargs={"literal_binds": True}
        )
    ).upper()
    assert "PARTITION BY" in sql
    assert '"CASEPROCEEDINGID" DESC' in sql
    assert '"HEARINGDATESTATUS" = 1' in sql


def test_output_normalization_preserves_unknown_direction_counts():
    row = normalize_office_tracking_row(
        {
            "office": "Sample Office",
            "office_code": 11561,
            "basis": None,
            "total": 67,
            "initiated": 9,
            "pending": 57,
            "decided": 1,
            "unattended": 57,
            "directions_awaited": None,
        }
    )
    assert row["Basis"] is None
    assert row["Directions Awaited"] is None
    assert row["Total"] == 67
    assert row["Unattended"] == 57


def test_unattended_includes_cases_without_a_current_marked_proceeding():
    _, cases, proceedings, _ = _tables()
    from app.reports.office_wise_case_tracking import unattended_case_predicate

    latest = latest_proceeding_subquery(proceedings)
    predicate = unattended_case_predicate(cases, latest)
    sql = str(
        predicate.compile(
            dialect=oracle.dialect(), compile_kwargs={"literal_binds": True}
        )
    ).upper()
    assert "LATEST_RANK" in sql
    assert "IS NULL" in sql
    assert "SYSDATE" in sql
    assert '"CASES"."ADVOCATEID" IS NOT NULL' in sql


def test_unattended_current_proceeding_requires_marked_row_and_stale_or_missing_date():
    _, cases, proceedings, _ = _tables()
    from app.reports.office_wise_case_tracking import unattended_case_predicate

    latest = latest_proceeding_subquery(proceedings)
    predicate = unattended_case_predicate(cases, latest)
    sql = str(
        predicate.compile(
            dialect=oracle.dialect(), compile_kwargs={"literal_binds": True}
        )
    ).upper()
    latest_sql = str(
        latest.select().compile(
            dialect=oracle.dialect(), compile_kwargs={"literal_binds": True}
        )
    ).upper()
    assert '"CASEPROCEEDING"."HEARINGDATESTATUS" = 1' in latest_sql
    assert "OFFICE_LATEST_PROCEEDING.LATEST_RANK = 1" in sql
    assert "SYSDATE - 3" in sql


def test_initiated_requires_status_12_and_no_assigned_advocate():
    _, cases, _, _ = _tables()
    from app.reports.office_wise_case_tracking import case_classification_predicates

    initiated, _, _ = case_classification_predicates(cases)
    sql = str(
        initiated.compile(
            dialect=oracle.dialect(), compile_kwargs={"literal_binds": True}
        )
    ).upper()
    assert '"CASES"."CASESTATUSID" = 12' in sql
    assert '"CASES"."ADVOCATEID" IS NULL' in sql
    assert 'NOT IN (10, 11, 14, 18)' not in sql


def test_office_semantics_audit_checks_office_code_cardinality_before_join():
    from pathlib import Path

    audit = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "validate_oracle_office_wise_semantics.py"
    ).read_text(encoding="utf-8")
    assert "Duplicate OfficeCode groups / excess address rows" in audit
    assert "Cases with unmatched non-null SubdivisionCode" in audit
    assert "OfficeCode values with no matching Cases.SubdivisionCode" in audit
    assert "OfficeAddress.OfficeCode cardinality and case-code coverage" in audit


def test_office_code_audit_initializes_table_references_before_use():
    from pathlib import Path

    audit = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "validate_oracle_office_wise_semantics.py"
    ).read_text(encoding="utf-8")
    section = audit.index("OfficeAddress.OfficeCode cardinality and case-code coverage")
    assert audit.index('cases = tables.get("Cases")') < section
    assert audit.index('addresses = tables.get("OfficeAddress")') < section


def test_office_semantics_audit_uses_current_proceeding_marker_not_latest_history():
    from pathlib import Path

    audit = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "validate_oracle_office_wise_semantics.py"
    ).read_text(encoding="utf-8")
    assert 'proceedings.c.HearingDateStatus == 1' in audit
    assert "multiple marked current proceedings" in audit
    assert "latest proceeding chosen by MAX(CaseProceedingId)" not in audit
    assert "pending_rule" not in audit


def test_office_semantics_audit_does_not_assume_status_ids_are_pending():
    from pathlib import Path

    audit = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "validate_oracle_office_wise_semantics.py"
    ).read_text(encoding="utf-8")
    assert "PENDING_STATUS_IDS" not in audit
    assert "SAMPLE_STATUS_LABELS" not in audit
    assert "counted as Pending" not in audit
    assert "Status vs reminder presence" in audit

