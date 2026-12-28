"""Read-only discovery audit for the original LMS Office-wise Case Tracking sources.

The audit deliberately reports aggregate counts and office labels only. It does
not select case titles, party names, customer identifiers, instruction text,
credentials, or other case-level business data. It does not enable any joins.
"""
from __future__ import annotations

import sys
from collections.abc import Iterable
from pathlib import Path

# Add the repository root for direct script execution (python scripts/name.py).
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import MetaData, Table, func, inspect, select, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

CANDIDATE_TABLES = (
    "Cases",
    "TBL_PARTIESINFO",
    "tbl_partiesinfo",
    "MultiOfcCases",
    "OfficeAddress",
    "Offices",
    "PARTYOFFICES",
    "partyoffices",
    "users",
    "OFFICE_HIERARCHY",
    "OfficeHierarchy",
    "DirectionCases",
    "DirectionCaseActions",
    "UnattendedReminderLog",
)

REFERENCE_CANDIDATES = (
    ("TBL_PARTIESINFO", "CaseId", "Cases", "CaseId"),
    ("tbl_partiesinfo", "caseid", "Cases", "CaseId"),
    ("tbl_partiesinfo", "officeaddressid", "OfficeAddress", "OfficeAddressId"),
    ("tbl_partiesinfo", "officeid", "Offices", "OfficeId"),
    ("users", "party_office_id", "partyoffices", "partyofficeid"),
    ("users", "office_id", "Offices", "OfficeId"),
    ("partyoffices", "sourceofficeid", "Offices", "OfficeId"),
    ("TBL_PARTIESINFO", "OfficeAddressId", "OfficeAddress", "OfficeAddressId"),
    ("TBL_PARTIESINFO", "OfficeId", "Offices", "OfficeId"),
    ("MultiOfcCases", "CaseId", "Cases", "CaseId"),
    ("MultiOfcCases", "OfficeAddressId", "OfficeAddress", "OfficeAddressId"),
    ("Cases", "PartyOfficeId", "PARTYOFFICES", "PARTYOFFICEID"),
    ("PARTYOFFICES", "SourceOfficeId", "Offices", "OfficeId"),
    ("OFFICE_HIERARCHY", "AncestorOfficeId", "Offices", "OfficeId"),
    ("OFFICE_HIERARCHY", "DescendantOfficeId", "Offices", "OfficeId"),
    ("OfficeHierarchy", "ancestorOfficeId", "Offices", "OfficeId"),
    ("OfficeHierarchy", "descendantOfficeId", "Offices", "OfficeId"),
    ("DirectionCases", "SourceCaseId", "Cases", "CaseId"),
    ("DirectionCaseActions", "DirectionCaseId", "DirectionCases", "DirectionCaseId"),
    ("UnattendedReminderLog", "CaseId", "Cases", "CaseId"),
)


def _quoted(identifier: str) -> str:
    """Quote a fixed identifier obtained from Oracle metadata."""
    return '"' + identifier.replace('"', '""') + '"'


def _has_columns(columns: dict[str, set[str]], table: str, names: Iterable[str]) -> bool:
    return table in columns and set(names).issubset(columns[table])


def _print_source_code_references(connection, owner: str) -> None:
    """Find stored objects mentioning candidate report source identifiers."""
    print("\nStored source references (optional ALL_SOURCE access):")
    try:
        rows = connection.execute(
            text(
                """
                SELECT NAME, TYPE, COUNT(*) AS MATCHING_LINES
                FROM ALL_SOURCE
                WHERE OWNER = :owner
                  AND (
                      TEXT LIKE '%OFFICE_WISE%'
                      OR TEXT LIKE '%OFFICE WISE%'
                      OR TEXT LIKE '%TBL_PARTIESINFO%'
                      OR TEXT LIKE '%MULTIOFCCASES%'
                      OR TEXT LIKE '%OFFICE_HIERARCHY%'
                      OR TEXT LIKE '%UNATTENDEDREMINDERLOG%'
                      OR TEXT LIKE '%DIRECTIONCASE%'
                  )
                GROUP BY NAME, TYPE
                ORDER BY TYPE, NAME
                """
            ),
            {"owner": owner.upper()},
        ).all()
    except SQLAlchemyError as error:
        print(f"  unavailable: {type(error).__name__}: {error}")
        return
    if not rows:
        print("  no matching stored-source lines visible to this LMS account")
        return
    for name, object_type, matching_lines in rows:
        print(f"  {object_type} {name}: {matching_lines} matching source lines")


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle in the local .env.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    schema = settings.oracle_schema
    try:
        inspector = inspect(engine)
        available = set(inspector.get_table_names(schema=schema))
        columns = {
            name: {
                item["name"]
                for item in inspector.get_columns(name, schema=schema)
            }
            for name in CANDIDATE_TABLES
            if name in available
        }
        enable_read_only_transactions(engine)
        metadata = MetaData()
        with engine.connect() as connection, connection.begin():
            tables = {
                name: Table(
                    name, metadata, schema=schema, autoload_with=connection
                )
                for name in columns
            }
            print("LESCO LMS Office-wise source discovery — read-only")
            print(f"Schema: {schema}")
            print("\nWider schema office/case candidate discovery (metadata only):")
            relevant_terms = (
                "OFFICE", "PARTY", "CASE", "SUBDIV", "CIRCLE", "DIVISION",
                "DIRECTION", "REMINDER", "ASSIGN", "DEPARTMENT", "UNIT",
            )
            wider_candidates = []
            for object_name in sorted(available):
                object_columns = {
                    item["name"]
                    for item in inspector.get_columns(object_name, schema=schema)
                }
                matching_columns = sorted(
                    column for column in object_columns
                    if any(term in column.upper() for term in relevant_terms)
                )
                if matching_columns or any(
                    term in object_name.upper()
                    for term in ("OFFICE", "PARTY", "CASE", "DIRECTION", "REMINDER")
                ):
                    wider_candidates.append((object_name, matching_columns))
            for object_name, matching_columns in wider_candidates:
                print(
                    f"  {object_name}: "
                    f"{','.join(matching_columns) if matching_columns else '(name match only)'}"
                )

            print("\nCandidate table inventory:")
            for name in CANDIDATE_TABLES:
                if name not in tables:
                    print(f"  {name}: NOT FOUND")
                    continue
                count = connection.execute(
                    select(func.count()).select_from(tables[name])
                ).scalar_one()
                print(f"  {name}: {count} rows; columns={','.join(sorted(columns[name]))}")

            print("\nCandidate relationship coverage:")
            for source, source_col, target, target_col in REFERENCE_CANDIDATES:
                if not _has_columns(columns, source, (source_col,)):
                    print(f"  {source}.{source_col} -> {target}.{target_col}: SOURCE MISSING")
                    continue
                if not _has_columns(columns, target, (target_col,)):
                    print(f"  {source}.{source_col} -> {target}.{target_col}: TARGET MISSING")
                    continue
                src = tables[source]
                tgt = tables[target]
                source_key = src.c[source_col]
                target_key = tgt.c[target_col]
                metrics = connection.execute(
                    select(
                        func.count().label("row_count"),
                        func.count(source_key).label("non_null"),
                        func.count(target_key).label("matched_rows"),
                        func.count(func.distinct(source_key)).label("distinct_source_keys"),
                    ).select_from(src.outerjoin(tgt, source_key == target_key))
                ).one()
                source_non_null = connection.execute(
                    select(func.count()).select_from(src).where(source_key.is_not(None))
                ).scalar_one()
                matched_distinct = connection.execute(
                    select(func.count(func.distinct(source_key)))
                    .select_from(src.join(tgt, source_key == target_key))
                ).scalar_one()
                print(
                    f"  {source}.{source_col} -> {target}.{target_col}: "
                    f"source_rows={source_non_null}, non_null={source_non_null}, "
                    f"matched_join_rows={metrics.matched_rows}, "
                    f"distinct_source_keys={metrics.distinct_source_keys}, "
                    f"distinct_matched_keys={matched_distinct}"
                )

            print("\nLowercase party-office assignment coverage:")
            if _has_columns(columns, "tbl_partiesinfo", ("caseid", "officeaddressid")):
                pi = tables["tbl_partiesinfo"]
                office_addresses = tables.get("OfficeAddress")
                distinct_cases = connection.execute(
                    select(func.count(func.distinct(pi.c.caseid)))
                ).scalar_one()
                duplicate_pairs = (
                    select(pi.c.caseid, pi.c.officeaddressid)
                    .group_by(pi.c.caseid, pi.c.officeaddressid)
                    .having(func.count() > 1)
                    .subquery()
                )
                duplicate_count = connection.execute(
                    select(func.count()).select_from(duplicate_pairs)
                ).scalar_one()
                print(f"  tbl_partiesinfo distinct case IDs: {distinct_cases}")
                print(f"  tbl_partiesinfo duplicate case/office-address pairs: {duplicate_count}")
                if office_addresses is not None:
                    grouped = connection.execute(
                        select(
                            office_addresses.c.OfficeCode,
                            office_addresses.c.OfficeName,
                            func.count().label("assignment_rows"),
                            func.count(func.distinct(pi.c.caseid)).label("distinct_cases"),
                        )
                        .select_from(pi.join(
                            office_addresses,
                            pi.c.officeaddressid == office_addresses.c.OfficeAddressId,
                        ))
                        .group_by(office_addresses.c.OfficeCode, office_addresses.c.OfficeName)
                        .order_by(func.count(func.distinct(pi.c.caseid)).desc())
                    ).fetchmany(50)
                    print("  Top lowercase tbl_partiesinfo office assignments (max 50):")
                    for code, name, assignment_rows, case_count in grouped:
                        print(f"    {code} | {name} | rows={assignment_rows} | cases={case_count}")
            else:
                print("  tbl_partiesinfo case/office-address columns unavailable")

            if _has_columns(columns, "users", ("party_office_id",)):
                user_table = tables["users"]
                print(
                    "  users distinct party_office_id values: "
                    f"{connection.execute(select(func.count(func.distinct(user_table.c.party_office_id))).where(user_table.c.party_office_id.is_not(None))).scalar_one()}"
                )

            print("\nCase-to-office assignment coverage:")
            if (
                _has_columns(columns, "TBL_PARTIESINFO", ("CaseId", "OfficeAddressId"))
                and _has_columns(columns, "OfficeAddress", ("OfficeAddressId",))
            ):
                pi = tables["TBL_PARTIESINFO"]
                addresses = tables["OfficeAddress"]
                per_case = (
                    select(pi.c.CaseId)
                    .group_by(pi.c.CaseId)
                    .subquery()
                )
                print(
                    "  TBL_PARTIESINFO distinct cases: "
                    f"{connection.execute(select(func.count()).select_from(per_case)).scalar_one()}"
                )
                duplicate_pairs = (
                    select(pi.c.CaseId, pi.c.OfficeAddressId)
                    .group_by(pi.c.CaseId, pi.c.OfficeAddressId)
                    .having(func.count() > 1)
                    .subquery()
                )
                print(
                    "  TBL_PARTIESINFO duplicate CaseId/OfficeAddressId pairs: "
                    f"{connection.execute(select(func.count()).select_from(duplicate_pairs)).scalar_one()}"
                )
                if "OfficeName" in columns["OfficeAddress"] and "OfficeCode" in columns["OfficeAddress"]:
                    grouped = connection.execute(
                        select(
                            addresses.c.OfficeCode,
                            addresses.c.OfficeName,
                            func.count().label("assignment_rows"),
                            func.count(func.distinct(pi.c.CaseId)).label("distinct_cases"),
                        )
                        .select_from(pi.join(addresses, pi.c.OfficeAddressId == addresses.c.OfficeAddressId))
                        .group_by(addresses.c.OfficeCode, addresses.c.OfficeName)
                        .order_by(func.count(func.distinct(pi.c.CaseId)).desc())
                    ).fetchmany(50)
                    print("  Top TBL_PARTIESINFO office-address assignments (max 50):")
                    for code, name, rows, cases_count in grouped:
                        print(f"    {code} | {name} | rows={rows} | cases={cases_count}")
            else:
                print("  TBL_PARTIESINFO CaseId/OfficeAddressId mapping unavailable")

            if _has_columns(columns, "MultiOfcCases", ("CaseId", "OfficeAddressId")):
                multi = tables["MultiOfcCases"]
                print(
                    "  MultiOfcCases distinct cases: "
                    f"{connection.execute(select(func.count(func.distinct(multi.c.CaseId)))).scalar_one()}"
                )
                duplicate_pairs = (
                    select(multi.c.CaseId, multi.c.OfficeAddressId)
                    .group_by(multi.c.CaseId, multi.c.OfficeAddressId)
                    .having(func.count() > 1)
                    .subquery()
                )
                duplicate_pair_count = connection.execute(
                    select(func.count()).select_from(duplicate_pairs)
                ).scalar_one()
                print(
                    "  MultiOfcCases duplicate CaseId/OfficeAddressId pairs: "
                    f"{duplicate_pair_count}"
                )

            print("\nOffice hierarchy coverage:")
            for hierarchy in ("OFFICE_HIERARCHY", "OfficeHierarchy"):
                if hierarchy not in tables:
                    continue
                h = tables[hierarchy]
                ancestor = next(
                    (name for name in ("AncestorOfficeId", "ancestorOfficeId") if name in columns[hierarchy]),
                    None,
                )
                descendant = next(
                    (name for name in ("DescendantOfficeId", "descendantOfficeId") if name in columns[hierarchy]),
                    None,
                )
                offices = tables.get("Offices")
                if offices is None or "OfficeId" not in columns.get("Offices", set()):
                    print(f"  {hierarchy}: Offices.OfficeId target missing")
                    continue
                if ancestor is None or descendant is None:
                    print(f"  {hierarchy}: expected ancestor/descendant columns not found")
                    continue
                for label, col in (("ancestor", ancestor), ("descendant", descendant)):
                    non_null = connection.execute(
                        select(func.count()).select_from(h).where(h.c[col].is_not(None))
                    ).scalar_one()
                    matched = connection.execute(
                        select(func.count()).select_from(
                            h.join(offices, h.c[col] == offices.c.OfficeId)
                        )
                    ).scalar_one()
                    print(
                        f"  {hierarchy}.{label} ({col}) -> Offices.OfficeId: "
                        f"non_null={non_null}, matched={matched}"
                    )

            print("\nDirections Awaited source metrics:")
            if "DirectionCases" in tables:
                d = tables["DirectionCases"]
                print(f"  DirectionCases rows: {connection.execute(select(func.count()).select_from(d)).scalar_one()}")
                for col in ("Status", "ComplianceStatus"):
                    if col in columns["DirectionCases"]:
                        grouped = connection.execute(
                            select(d.c[col], func.count()).group_by(d.c[col]).order_by(d.c[col])
                        ).all()
                        print(f"  DirectionCases {col} distribution: {grouped}")
            if "DirectionCaseActions" in tables:
                a = tables["DirectionCaseActions"]
                print(f"  DirectionCaseActions rows: {connection.execute(select(func.count()).select_from(a)).scalar_one()}")
                for col in ("ActionType", "ComplianceStatus"):
                    if col in columns["DirectionCaseActions"]:
                        grouped = connection.execute(
                            select(a.c[col], func.count()).group_by(a.c[col]).order_by(a.c[col])
                        ).all()
                        print(f"  DirectionCaseActions {col} distribution: {grouped}")

            print("\nUnattended reminder source metrics:")
            if "UnattendedReminderLog" in tables:
                u = tables["UnattendedReminderLog"]
                print(f"  UnattendedReminderLog rows: {connection.execute(select(func.count()).select_from(u)).scalar_one()}")
                print(
                    "  distinct cases with reminders: "
                    f"{connection.execute(select(func.count(func.distinct(u.c.CaseId)))).scalar_one()}"
                )
                if "Level" in columns["UnattendedReminderLog"]:
                    print(
                        "  reminder levels: "
                        f"{connection.execute(select(u.c.Level, func.count()).group_by(u.c.Level).order_by(u.c.Level)).all()}"
                    )
                if "SentAt" in columns["UnattendedReminderLog"]:
                    print(
                        "  latest reminder timestamp: "
                        f"{connection.execute(select(func.max(u.c.SentAt))).scalar_one()}"
                    )

            _print_source_code_references(connection, schema)

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(f"FAILED: {type(error).__name__}: {error}")
        return 1
    finally:
        engine.dispose()

    print("\nRead-only transaction guard enabled; no writes were attempted.")
    print("This is discovery evidence only; do not enable joins until report semantics are reconciled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
