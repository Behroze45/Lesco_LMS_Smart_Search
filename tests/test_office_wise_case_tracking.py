from sqlalchemy import Column, Date, Integer, MetaData, String, Table
from sqlalchemy.dialects import oracle

from app.reports.office_wise_case_tracking import (
    build_area_office_tracking_statement,
    directions_awaited_predicate,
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
    assert "DIRECTIONCASES" in sql.upper()
    assert "ACTIONBYOFFICEID" in sql.upper()
    assert "SUBDIVISIONCODE" in sql.upper()
    assert compiled.params.get("OfficeCode_1") == 11561
    assert "ROW_NUMBER() OVER" in sql.upper()


def test_directions_awaited_excludes_only_complied_and_requires_active():
    _, _, _, directions = _tables()
    predicate = directions_awaited_predicate(directions)
    sql = str(
        predicate.compile(
            dialect=oracle.dialect(), compile_kwargs={"literal_binds": True}
        )
    ).upper()
    assert '"DIRECTIONCASES"."STATUS" = 1' in sql
    assert "COMPLIED" in sql
    assert "COMPLIANCESTATUS" in sql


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


def test_output_normalization_keeps_zero_direction_counts():
    row = normalize_office_tracking_row(
        {
            "office": "Sample Office",
            "office_code": 11561,
            "basis": "Area",
            "total": 67,
            "initiated": 9,
            "pending": 57,
            "decided": 1,
            "unattended": 57,
            "directions_awaited": None,
        }
    )
    assert row["Directions Awaited"] == 0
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
    assert '"OFFICE_LATEST_PROCEEDING"."LATEST_RANK" = 1' in sql
    assert "SYSDATE - 3" in sql
