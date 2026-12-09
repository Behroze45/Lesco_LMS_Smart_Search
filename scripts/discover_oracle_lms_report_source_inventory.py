"""Discover Oracle metadata candidates for every supplied LMS module/report.

The scan uses Oracle dictionary metadata only. It does not select business rows,
perform aggregate scans, expose values, infer approved joins, or enable routes.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

# Each entry represents a distinct item from the LMS menu/report inventory.
# Terms are deliberately broad discovery hints, not approved source mappings.
REPORT_PROFILES = {
    "Advocate Panel / Advocate Details": (
        "ADVOCATE", "COUNSEL", "ENROLLMENT", "BARNO", "LAWYER",
    ),
    "Case Management / Case Details": (
        "CASE", "LITIGATION", "FIR", "SUIT", "PETITION",
    ),
    "Direction Cases": ("DIRECTION", "ACTION", "COMPLIANCE"),
    "Daily Diary": ("PROCEEDING", "DIARY", "HEARING", "ORDER", "ACTION"),
    "Fee Bill": ("FEE", "BILL", "AMOUNT", "ADVOCATEPAYMENT"),
    "Party Offices": ("PARTYOFFICE", "OFFICEADDRESS", "MULTIOFC", "OFFICE"),
    "Court Clerk": ("COURTCLERK", "CLERK", "DESIGNATION"),
    "Court Clerk Info": ("COURTCLERK", "CLERK", "DESIGNATION"),
    "Clerk Compliance": ("CLERK", "COMPLIANCE", "ACTION", "STATUS"),
    "Add Court": ("COURT", "COURTNAME", "COURTID"),
    "Search Consumer": (
        "CUSTOMER", "CONSUMER", "REFERENCE", "TARIFF", "SANCTIONEDLOAD",
    ),
    "Billing Parameters": (
        "BILL", "BILLCYCLE", "TARIFF", "PARAMETER", "RATE", "UNIT",
    ),
    "Meter Reading": (
        "METER", "READING", "MTRNO", "KWH", "KVARH", "CONSUMPTION",
    ),
    "Billing Details": (
        "BILL", "BILLING", "BILLAMOUNT", "NETBILL", "ARREARS", "DUEDATE",
    ),
    "Payment Details": (
        "PAYMENT", "PAID", "RECEIPT", "VOUCHER", "TOKEN", "TRANSACTION",
    ),
    "Customer Data Summary": (
        "CUSTOMER", "CONSUMER", "REFERENCE", "FEEDER", "SUBDIV", "DIVCODE",
        "CIRCODE", "REGCODE", "TARIFF", "LOAD",
    ),
    "Reference Number History": (
        "REFERENCE", "REFNO", "HISTORY", "OLDREFERENCE", "NEWREFERENCE",
    ),
    "Deferments (CIBS)": (
        "DEFER", "WITHDRAW", "CIBS", "RELEASE", "DEFERRED", "BILLCYC",
    ),
    "Reconcile Cases": ("RECONCILE", "RECONCILIATION", "CASE", "REFERENCE"),
    "Advocate Efficiency Report": (
        "ADVOCATE", "COUNSEL", "EFFICIENCY", "PROCEEDING", "CASE",
    ),
    "Counsel-wise Report": ("COUNSEL", "ADVOCATE", "CASE", "PAYMENT"),
    "Office-wise Tracking": (
        "OFFICE", "OFFICEID", "TRACK", "ACTION", "CASE", "COMPLIANCE",
    ),
    "Stay Orders > 6 Months": ("STAY", "ORDER", "DATE", "HEARING", "CASE"),
    "Advocate Fees & Advances": (
        "ADVOCATE", "FEE", "ADVANCE", "PAYMENT", "REMAINING",
    ),
    "Monthly Payments Due": (
        "PAYMENT", "DUE", "MONTH", "DATE", "AMOUNT", "BILL",
    ),
    "Pending Cases Report": ("CASE", "PENDING", "STATUS", "NEXTHEARING"),
    "Unattended Cases Report": (
        "CASE", "UNATTENDED", "LASTACTION", "PROCEEDING", "HEARING",
    ),
    "Civil & Criminal by Reference": (
        "CASE", "CIVIL", "CRIMINAL", "REFERENCE", "FIR",
    ),
    "Newly Initiated Reports": (
        "CASE", "INITIATED", "FILING", "CREATED", "ADDED", "DATE",
    ),
    "Assistant Work Report": (
        "ASSISTANT", "USER", "WORK", "ACTION", "ASSIGNED", "CASE",
    ),
    "Court Clerk Report": ("COURTCLERK", "CLERK", "COURT", "CASE", "REPORT"),
    "Colored Case Report": ("CASE", "COLOR", "COLOUR", "CATEGORY", "STATUS"),
    "Decided Cases": ("CASE", "DECIDED", "DISPOSAL", "DECISION", "STATUS"),
}

MAX_MATCHES_PER_REPORT = 40


def _matching_terms(name: str, terms: tuple[str, ...]) -> tuple[str, ...]:
    normalized = name.upper().replace("_", "")
    return tuple(
        term for term in terms
        if term.replace("_", "") in normalized
    )


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this metadata discovery."
        )
        return 2

    from sqlalchemy import inspect

    from app.database.connection import engine

    try:
        inspector = inspect(engine)
        table_names = sorted(
            inspector.get_table_names(schema=settings.oracle_schema)
        )
        table_metadata = []
        for table_name in table_names:
            columns = inspector.get_columns(
                table_name, schema=settings.oracle_schema
            )
            column_names = tuple(column["name"] for column in columns)
            primary_key = tuple(
                inspector.get_pk_constraint(
                    table_name, schema=settings.oracle_schema
                ).get("constrained_columns")
                or ()
            )
            table_metadata.append(
                (table_name, column_names, primary_key)
            )
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: LMS report-source metadata discovery failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS complete report-source metadata inventory")
    print("Oracle dictionary metadata only; no business rows or values.")
    print(f"Oracle tables inspected: {len(table_metadata)}")
    print(f"LMS modules/reports inventoried: {len(REPORT_PROFILES)}")

    matched_tables = set()
    for report_name, terms in REPORT_PROFILES.items():
        candidates = []
        for table_name, column_names, primary_key in table_metadata:
            table_hits = _matching_terms(table_name, terms)
            column_hits = {
                column: _matching_terms(column, terms)
                for column in column_names
            }
            column_hits = {
                column: hits for column, hits in column_hits.items() if hits
            }
            if table_hits or column_hits:
                candidates.append(
                    (table_name, primary_key, table_hits, column_hits)
                )

        candidates.sort(
            key=lambda item: (
                -(len(item[2]) + len(item[3])),
                item[0].upper(),
            )
        )
        print(
            f"\nREPORT: {report_name} | candidate_tables={len(candidates)}"
        )
        if not candidates:
            print("  NO METADATA CANDIDATE FOUND")
            continue

        for table_name, primary_key, table_hits, column_hits in (
            candidates[:MAX_MATCHES_PER_REPORT]
        ):
            matched_tables.add(table_name)
            print(
                f"  TABLE: {table_name} | "
                f"PK={primary_key or '(none)'}"
            )
            if table_hits:
                print(f"    TABLE-NAME TERMS: {', '.join(table_hits)}")
            for column_name, hits in column_hits.items():
                print(
                    f"    COLUMN: {column_name} | "
                    f"TERMS: {', '.join(hits)}"
                )
        if len(candidates) > MAX_MATCHES_PER_REPORT:
            print(
                f"  OUTPUT LIMITED: {len(candidates) - MAX_MATCHES_PER_REPORT} "
                "additional candidates omitted for this report."
            )

    print("\nTABLE COVERAGE")
    print(f"Tables matching at least one report: {len(matched_tables)}")
    print(f"Tables with no keyword match: {len(table_metadata) - len(matched_tables)}")
    for table_name, column_names, _ in table_metadata:
        if table_name not in matched_tables:
            print(f"  UNMATCHED TABLE: {table_name} | columns={len(column_names)}")

    print(
        "\nKeyword matches are discovery leads only, not confirmed source "
        "mappings."
    )
    print(
        "No joins, search routes, user field access, or LLM exposure were "
        "enabled."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
