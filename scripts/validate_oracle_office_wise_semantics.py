"""Targeted read-only audit for Office-wise Tracking semantics.

Checks the verified Area sample against reminder-log coverage, tests the
lowercase tbl_partiesinfo assignment population, and discovers additional
Oracle objects/source references for Directions Awaited and Unattended.
Only aggregate counts, status IDs, object names, and column names are emitted.
No case titles, party/customer identifiers, reminder recipients, or free text
are selected. No joins are enabled by this audit.
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import MetaData, Table, func, inspect, select, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

AREA_OFFICE_CODE = 11561
# Confirmed against the original populated Office-wise UI sample and the
# mixed-case CaseStatus lookup. ID 2 is counted as Pending in that sample.
SAMPLE_STATUS_LABELS = {
    2: "Pending (Written Statement)",
    11: "Decided",
    12: "Initiated",
    13: "Pending",
}
PENDING_STATUS_IDS = (2, 13)
DECIDED_STATUS_IDS = (11,)
INITIATED_STATUS_IDS = (12,)
METADATA_TERMS = (
    "DIRECTION", "AWAIT", "UNATTENDED", "REMINDER", "COMPLIANCE",
    "ACTION", "PARTYOFFICE", "PARTIESINFO", "OFFICEADDRESS",
    "ASSIGN", "INSTRUCTION",
)
SOURCE_TERMS = (
    "DIRECTION", "AWAITED", "UNATTENDED", "REMINDER",
    "COMPLIANCE", "OFFICE_WISE", "OFFICE WISE", "PARTIESINFO",
)
KNOWN_TABLES = (
    "Cases", "CaseStatus", "Case_Status", "CaseProceeding",
    "UnattendedReminderLog", "tbl_partiesinfo", "OfficeAddress",
    "Offices", "partyoffices", "DirectionCases", "DirectionCaseActions",
    "PartyOfficeInstructions", "MultiOfcCases", "OfficeHierarchy",
)


def _count(connection, statement) -> int:
    return int(connection.execute(statement).scalar_one() or 0)


def _source_references(connection, owner: str) -> list[tuple[str, str, int]]:
    predicates = " OR ".join(
        f"TEXT LIKE :term_{index}" for index, _ in enumerate(SOURCE_TERMS)
    )
    params = {"owner": owner.upper()}
    params.update(
        {f"term_{i}": f"%{term}%" for i, term in enumerate(SOURCE_TERMS)}
    )
    rows = connection.execute(
        text(
            f"""
            SELECT NAME, TYPE, COUNT(*) AS MATCHING_LINES
            FROM ALL_SOURCE
            WHERE OWNER = :owner AND ({predicates})
            GROUP BY NAME, TYPE
            ORDER BY TYPE, NAME
            """
        ),
        params,
    ).all()
    return [(str(name), str(kind), int(lines)) for name, kind, lines in rows]


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle in the local .env.")
        return 2
    owner = (settings.oracle_schema or "").strip()
    if not owner or not owner.replace("_", "").isalnum():
        print("ERROR: ORACLE_SCHEMA must identify the LMS schema owner.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    try:
        inspector = inspect(engine)
        available = set(inspector.get_table_names(schema=owner))
        columns = {
            name: {item["name"] for item in inspector.get_columns(name, schema=owner)}
            for name in available
        }
        metadata = MetaData()
        enable_read_only_transactions(engine)
        with engine.connect() as connection, connection.begin():
            tables = {
                name: Table(name, metadata, schema=owner, autoload_with=connection)
                for name in KNOWN_TABLES if name in available
            }

            print("LESCO LMS Office-wise targeted semantics audit — READ ONLY")
            print(f"Schema: {owner}")
            print(f"Area sample OfficeCode: {AREA_OFFICE_CODE}")
            print("\n1. Candidate metadata discovery (no business values)")
            for name in sorted(available):
                hits = [
                    col for col in sorted(columns[name])
                    if any(term in col.upper().replace("_", "") for term in METADATA_TERMS)
                ]
                name_hit = any(term in name.upper().replace("_", "") for term in METADATA_TERMS)
                if hits or name_hit:
                    print(f"  {name}: {','.join(hits) if hits else '(table-name match)'}")

            print("\n2. Verified Area sample — Cases status distribution")
            cases = tables.get("Cases")
            addresses = tables.get("OfficeAddress")
            reminders = tables.get("UnattendedReminderLog")
            party_info = tables.get("tbl_partiesinfo")
            if cases is None or not {"CaseId", "SubdivisionCode", "CaseStatusId"}.issubset(columns["Cases"]):
                print("  BLOCKED: Cases does not expose the expected sample columns.")
            else:
                area = cases.c.SubdivisionCode == AREA_OFFICE_CODE
                total = _count(connection, select(func.count()).select_from(cases).where(area))
                print(f"  Area case count: {total}")
                case_status = tables.get("CaseStatus")
                if case_status is not None and {"CaseStatusId", "CaseStatusName"}.issubset(columns["CaseStatus"]):
                    status_rows = connection.execute(
                        select(
                            cases.c.CaseStatusId,
                            case_status.c.CaseStatusName,
                            func.count(func.distinct(cases.c.CaseId)),
                        ).select_from(cases.outerjoin(
                            case_status, cases.c.CaseStatusId == case_status.c.CaseStatusId
                        )).where(area).group_by(
                            cases.c.CaseStatusId, case_status.c.CaseStatusName
                        ).order_by(cases.c.CaseStatusId)
                    ).all()
                    for status_id, status_name, count in status_rows:
                        print(f"  StatusId={status_id} ({status_name or 'unmatched lookup'}): {count}")
                else:
                    status_rows = connection.execute(
                        select(cases.c.CaseStatusId, func.count(func.distinct(cases.c.CaseId)))
                        .where(area).group_by(cases.c.CaseStatusId).order_by(cases.c.CaseStatusId)
                    ).all()
                    for status_id, count in status_rows:
                        label = SAMPLE_STATUS_LABELS.get(status_id, "Unmapped status")
                        print(f"  StatusId={status_id} ({label}): {count}")

                if reminders is not None and "CaseId" in columns["UnattendedReminderLog"]:
                    joined = cases.join(reminders, cases.c.CaseId == reminders.c.CaseId)
                    with_reminders = _count(
                        connection,
                        select(func.count(func.distinct(cases.c.CaseId)))
                        .select_from(joined).where(area),
                    )
                    pending_with_reminders = _count(
                        connection,
                        select(func.count(func.distinct(cases.c.CaseId)))
                        .select_from(joined).where(
                            area, cases.c.CaseStatusId.in_(PENDING_STATUS_IDS)
                        ),
                    )
                    pending_without_reminders = _count(
                        connection,
                        select(func.count(func.distinct(cases.c.CaseId)))
                        .select_from(cases.outerjoin(
                            reminders, cases.c.CaseId == reminders.c.CaseId
                        )).where(
                            area, cases.c.CaseStatusId.in_(PENDING_STATUS_IDS),
                            reminders.c.CaseId.is_(None),
                        ),
                    )
                    print(f"  Distinct Area cases with any reminder log: {with_reminders}")
                    print(f"  Pending Area cases with any reminder log: {pending_with_reminders}")
                    print(f"  Pending Area cases without reminder log: {pending_without_reminders}")
                    if "Level" in columns["UnattendedReminderLog"]:
                        level_rows = connection.execute(
                            select(
                                reminders.c.Level,
                                func.count().label("log_rows"),
                                func.count(func.distinct(reminders.c.CaseId)).label("cases"),
                            ).select_from(joined).where(area)
                            .group_by(reminders.c.Level).order_by(reminders.c.Level)
                        ).all()
                        print("  Area reminder-level coverage:")
                        for level, log_rows, case_count in level_rows:
                            print(f"    {level}: rows={log_rows}, distinct_cases={case_count}")
                    cross_rows = connection.execute(
                        select(
                            cases.c.CaseStatusId,
                            func.count(func.distinct(cases.c.CaseId)).label("total_cases"),
                            func.count(func.distinct(reminders.c.CaseId)).label("reminded_cases"),
                        ).select_from(cases.outerjoin(
                            reminders, cases.c.CaseId == reminders.c.CaseId
                        )).where(area)
                        .group_by(cases.c.CaseStatusId).order_by(cases.c.CaseStatusId)
                    ).all()
                    print("  Status vs reminder presence:")
                    for status_id, case_count, reminded_count in cross_rows:
                        print(
                            f"    StatusId={status_id}: cases={case_count}, "
                            f"with_reminders={reminded_count}"
                        )
                else:
                    print("  UnattendedReminderLog.CaseId unavailable; reminder overlap not tested.")

            print("\n3. Lowercase tbl_partiesinfo assignment reconciliation")
            if (
                party_info is not None and addresses is not None and cases is not None
                and {"caseid", "officeaddressid"}.issubset(columns["tbl_partiesinfo"])
                and {"OfficeAddressId", "OfficeCode", "OfficeName"}.issubset(columns["OfficeAddress"])
            ):
                pi_area = party_info.join(
                    addresses,
                    party_info.c.officeaddressid == addresses.c.OfficeAddressId,
                )
                area_pi = pi_area.join(cases, party_info.c.caseid == cases.c.CaseId)
                assigned_cases = _count(
                    connection,
                    select(func.count(func.distinct(party_info.c.caseid)))
                    .select_from(pi_area).where(addresses.c.OfficeCode == AREA_OFFICE_CODE),
                )
                print(f"  tbl_partiesinfo distinct cases assigned to OfficeCode {AREA_OFFICE_CODE}: {assigned_cases}")
                per_case_offices = (
                    select(
                        party_info.c.caseid,
                        func.count(func.distinct(party_info.c.officeaddressid)).label("office_count"),
                    )
                    .where(
                        party_info.c.caseid.is_not(None),
                        party_info.c.officeaddressid.is_not(None),
                    )
                    .group_by(party_info.c.caseid)
                    .subquery()
                )
                multi_assigned = _count(
                    connection,
                    select(func.count()).select_from(per_case_offices)
                    .where(per_case_offices.c.office_count > 1),
                )
                max_offices = connection.execute(
                    select(func.max(per_case_offices.c.office_count))
                ).scalar_one()
                print(f"  Cases assigned to multiple distinct office addresses: {multi_assigned}")
                print(f"  Maximum office addresses assigned to one case: {max_offices or 0}")
                null_keys = _count(
                    connection,
                    select(func.count()).select_from(party_info).where(
                        party_info.c.caseid.is_(None) | party_info.c.officeaddressid.is_(None)
                    ),
                )
                print(f"  tbl_partiesinfo rows with null case/office keys: {null_keys}")
                status_rows = connection.execute(
                    select(
                        cases.c.CaseStatusId,
                        func.count(func.distinct(cases.c.CaseId)),
                    ).select_from(area_pi).where(
                        addresses.c.OfficeCode == AREA_OFFICE_CODE
                    ).group_by(cases.c.CaseStatusId).order_by(cases.c.CaseStatusId)
                ).all()
                print("  Assigned-case status distribution:")
                for status_id, count in status_rows:
                    print(
                        f"    StatusId={status_id} "
                        f"({SAMPLE_STATUS_LABELS.get(status_id, 'Unmapped status')}): {count}"
                    )
                if reminders is not None:
                    pi_reminder = area_pi.outerjoin(
                        reminders, cases.c.CaseId == reminders.c.CaseId
                    )
                    reminder_overlap = _count(
                        connection,
                        select(func.count(func.distinct(cases.c.CaseId)))
                        .select_from(pi_reminder).where(
                            addresses.c.OfficeCode == AREA_OFFICE_CODE,
                            reminders.c.CaseId.is_not(None),
                        ),
                    )
                    print(f"  Assigned cases with reminder logs: {reminder_overlap}")
            else:
                print("  Required tbl_partiesinfo / OfficeAddress / Cases columns unavailable.")

            print("\n4. Screenshot-defined Office-wise formulas — Area sample")
            if cases is not None and {"AdvocateId", "CaseStatusId", "CaseId", "SubdivisionCode"}.issubset(columns["Cases"]):
                not_decided_or_returned = ~cases.c.CaseStatusId.in_((10, 11, 14, 18))
                initiated_count = _count(
                    connection,
                    select(func.count(func.distinct(cases.c.CaseId))).where(
                        area, not_decided_or_returned,
                        cases.c.AdvocateId.is_(None),
                    ),
                )
                pending_count = _count(
                    connection,
                    select(func.count(func.distinct(cases.c.CaseId))).where(
                        area, not_decided_or_returned,
                        cases.c.AdvocateId.is_not(None),
                    ),
                )
                decided_count = _count(
                    connection,
                    select(func.count(func.distinct(cases.c.CaseId))).where(
                        area, cases.c.CaseStatusId.in_((10, 11, 18)),
                    ),
                )
                returned_count = _count(
                    connection,
                    select(func.count(func.distinct(cases.c.CaseId))).where(
                        area, cases.c.CaseStatusId == 14,
                    ),
                )
                print(f"  Initiated (not decided/returned + AdvocateId NULL): {initiated_count}")
                print(f"  Pending (not decided/returned + AdvocateId NOT NULL): {pending_count}")
                print(f"  Decided (status 10, 11, 18): {decided_count}")
                print(f"  Returned (status 14; excluded from initiated/pending): {returned_count}")
                print("  AdvocateId zero-value count (check whether 0 is used as unassigned): "
                      f"{_count(connection, select(func.count()).select_from(cases).where(area, cases.c.AdvocateId == 0))}")

            proceedings = tables.get("CaseProceeding")
            if proceedings is not None and {"CaseId", "CaseProceedingId", "DateOfHearing"}.issubset(columns["CaseProceeding"]):
                latest_ids = (
                    select(
                        proceedings.c.CaseId,
                        func.max(proceedings.c.CaseProceedingId).label("latest_id"),
                    )
                    .where(proceedings.c.CaseId.is_not(None))
                    .group_by(proceedings.c.CaseId)
                    .subquery()
                )
                latest = latest_ids.join(
                    proceedings,
                    proceedings.c.CaseProceedingId == latest_ids.c.latest_id,
                )
                latest_area = latest.join(cases, proceedings.c.CaseId == cases.c.CaseId)
                pending_rule = (
                    cases.c.SubdivisionCode == AREA_OFFICE_CODE,
                    ~cases.c.CaseStatusId.in_((10, 11, 14, 18)),
                    cases.c.AdvocateId.is_not(None),
                )
                latest_no_hearing = _count(
                    connection,
                    select(func.count(func.distinct(cases.c.CaseId)))
                    .select_from(latest_area)
                    .where(*pending_rule, proceedings.c.DateOfHearing.is_(None)),
                )
                latest_old_hearing = _count(
                    connection,
                    select(func.count(func.distinct(cases.c.CaseId)))
                    .select_from(latest_area)
                    .where(
                        *pending_rule,
                        proceedings.c.DateOfHearing.is_not(None),
                        proceedings.c.DateOfHearing < (func.sysdate() - 3),
                    ),
                )
                latest_recent_hearing = _count(
                    connection,
                    select(func.count(func.distinct(cases.c.CaseId)))
                    .select_from(latest_area)
                    .where(
                        *pending_rule,
                        proceedings.c.DateOfHearing.is_not(None),
                        proceedings.c.DateOfHearing >= (func.sysdate() - 3),
                    ),
                )
                print("  Latest proceeding chosen by MAX(CaseProceedingId) — verify against LMS ordering:")
                print(f"    Pending with no latest hearing date: {latest_no_hearing}")
                print(f"    Pending with latest hearing date >3 days old: {latest_old_hearing}")
                print(f"    Pending with latest hearing date within 3 days: {latest_recent_hearing}")
            else:
                print("  CaseProceeding latest-hearing test blocked: expected columns unavailable.")

            directions = tables.get("DirectionCases")
            if directions is not None:
                direction_columns = columns["DirectionCases"]
                if "Status" in direction_columns:
                    status_counts = connection.execute(
                        select(directions.c.Status, func.count())
                        .group_by(directions.c.Status).order_by(directions.c.Status)
                    ).all()
                    print(f"  DirectionCases.Status distribution: {status_counts}")
                if "ComplianceStatus" in direction_columns:
                    compliance_counts = connection.execute(
                        select(directions.c.ComplianceStatus, func.count())
                        .group_by(directions.c.ComplianceStatus)
                        .order_by(directions.c.ComplianceStatus)
                    ).all()
                    print(f"  DirectionCases.ComplianceStatus distribution: {compliance_counts}")
                if "ActionByOfficeId" in direction_columns:
                    print("  DirectionCases.ActionByOfficeId non-null: "
                          f"{_count(connection, select(func.count()).select_from(directions).where(directions.c.ActionByOfficeId.is_not(None)))}")
                    for target_name, target_col in (("OfficeAddress", "OfficeAddressId"), ("Offices", "OfficeId")):
                        target = tables.get(target_name)
                        if target is not None and target_col in columns[target_name]:
                            matched = _count(
                                connection,
                                select(func.count()).select_from(
                                    directions.join(target, directions.c.ActionByOfficeId == target.c[target_col])
                                ),
                            )
                            print(f"  ActionByOfficeId matches {target_name}.{target_col}: {matched}")
            print("\n5. Direction and unattended candidate table counts")
            for name in (
                "DirectionCases", "DirectionCaseActions",
                "PartyOfficeInstructions", "MultiOfcCases",
                "UnattendedReminderLog", "tbl_partiesinfo",
            ):
                if name in tables:
                    count = _count(
                        connection,
                        select(func.count()).select_from(tables[name]),
                    )
                    print(f"  {name}: {count} rows")

            print("\n6. Stored source references visible to this LMS account")
            try:
                refs = _source_references(connection, owner)
                if refs:
                    for name, kind, line_count in refs:
                        print(f"  {kind} {name}: {line_count} matching lines")
                else:
                    print("  No matching ALL_SOURCE lines visible.")
            except SQLAlchemyError as error:
                print(f"  ALL_SOURCE unavailable: {type(error).__name__}: {error}")

            print("\n7. Case metadata coverage")
            if cases is not None and "PartiesInfo" in columns["Cases"]:
                populated = _count(
                    connection,
                    select(func.count()).select_from(cases)
                    .where(cases.c.PartiesInfo.is_not(None)),
                )
                print(f"  Cases.PartiesInfo non-null rows: {populated}")
            if cases is not None and "CaseStatusId" in columns["Cases"]:
                print(
                    "  Cases distinct status IDs: "
                    f"{connection.execute(select(cases.c.CaseStatusId).distinct().order_by(cases.c.CaseStatusId)).scalars().all()}"
                )

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(f"FAILED: {type(error).__name__}: {error}")
        return 1
    finally:
        engine.dispose()

    print("\nRead-only guard enabled; no writes were attempted.")
    print(
        "This audit tests candidate evidence only. Do not implement an "
        "Unattended or Directions Awaited formula unless the original report "
        "semantics and row-level population are independently reconciled."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
