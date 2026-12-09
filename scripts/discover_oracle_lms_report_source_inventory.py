"""Discover Oracle metadata candidates for every supplied LMS module/report.

The scan uses Oracle dictionary metadata only. It does not select business rows,
perform aggregate scans, expose values, infer approved joins, or enable routes.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

# High-signal domain terms only. Generic audit fields (AddedBy, UpdatedBy,
# timestamps, etc.) are deliberately excluded from report-source matching.
REPORT_PROFILES = {
    "Advocate Panel / Advocate Details": (
        "ADVOCATE", "COUNSEL", "ENROLLMENT", "BARNO", "LAWYER",
    ),
    "Case Management / Case Details": (
        "CASEID", "CASENO", "CASENAME", "CASENO", "NATUREOFCASE",
        "CASESTATUS", "COURTID", "CUSTOMERID", "REFERENCE",
    ),
    "Direction Cases": (
        "DIRECTIONCASE", "ACTIONTYPE", "COMPLIANCESTATUS", "SOURCECASE",
    ),
    "Daily Diary": (
        "PROCEEDING", "DIARYNO", "HEARINGDATE", "NEXTHEARING",
        "ORDERDATE", "ORDERDETAIL",
    ),
    "Fee Bill": (
        "FEE", "BILLNO", "ADVOCATEPAYMENT", "TOTALFEE", "ADVANCEFEE",
        "REMAININGFEE", "AMOUNT",
    ),
    "Party Offices": (
        "PARTYOFFICE", "OFFICEADDRESS", "MULTIOFC", "OFFICEADDRESSID",
    ),
    "Court Clerk": (
        "COURTCLERK", "CLERKID", "CLERKNAME", "CLERKDESIGNATION",
    ),
    "Court Clerk Info": (
        "COURTCLERK", "CLERKID", "CLERKNAME", "CLERKDESIGNATION",
    ),
    "Clerk Compliance": (
        "CLERK", "COMPLIANCESTATUS", "ACTIONTYPE", "COURTCLERKID",
    ),
    "Add Court": ("COURTID", "COURTNAME", "NAMEOFCOURT", "COURTCATEGORY"),
    "Search Consumer": (
        "CUSTOMERID", "CUSTOMERNAME", "CONSUMER", "REFERENCENO",
        "TARIFF", "SANCTIONEDLOAD",
    ),
    "Billing Parameters": (
        "BILLCYCLE", "BILLCYC", "TARIFF", "BILLPARAMETER", "RATE",
        "SANCTIONEDLOAD", "UNITS",
    ),
    "Meter Reading": (
        "METERNO", "METERNUMBER", "MTRNO", "READING", "PREVIOUSREAD",
        "CURRENTREAD", "KWH", "KVARH", "CONSUMPTION",
    ),
    "Billing Details": (
        "BILLNO", "BILLNUMBER", "BILLAMOUNT", "NETBILL", "ARREARS",
        "DUEDATE", "BILLMONTH", "BILLCYCLE",
    ),
    "Payment Details": (
        "PAYMENTID", "PAYMENTDATE", "PAYMENTAMOUNT", "PAIDAMOUNT",
        "RECEIPT", "VOUCHER", "TOKENNO", "TRANSACTION",
    ),
    "Customer Data Summary": (
        "CUSTOMERID", "CUSTOMERNAME", "REFERENCENO", "FEEDERCODE",
        "FEEDERNAME", "SUBDIVCODE", "DIVCODE", "CIRCODE", "REGCODE",
        "TARIFF", "SANCTIONEDLOAD",
    ),
    "Reference Number History": (
        "REFERENCENO", "REFERENCE_NO", "OLDREFERENCE", "NEWREFERENCE",
        "REFERENCEHISTORY",
    ),
    "Deferments (CIBS)": (
        "DEFER", "WITHDRAW", "CIBS", "RELEASE", "BILLCYC", "CUSTID",
    ),
    "Reconcile Cases": (
        "RECONCILE", "RECONCILIATION", "CASEID", "REFERENCENO",
        "CUSTOMERID",
    ),
    "Advocate Efficiency Report": (
        "ADVOCATEID", "COUNSEL", "PROCEEDING", "CASEID", "HEARINGDATE",
    ),
    "Counsel-wise Report": (
        "COUNSEL", "ADVOCATEID", "ADVOCATENAME", "CASEID", "PAYMENT",
    ),
    "Office-wise Tracking": (
        "OFFICEID", "OFFICEADDRESSID", "DIRECTIONCASE", "ACTIONTYPE",
        "COMPLIANCESTATUS", "CASEID",
    ),
    "Stay Orders > 6 Months": (
        "STAYSTATUS", "STAYORDER", "ORDERDATE", "NEXTHEARING", "CASEID",
    ),
    "Advocate Fees & Advances": (
        "ADVOCATEID", "TOTALFEE", "ADVANCEFEE", "REMAININGFEE",
        "PAYMENTDATE", "AMOUNT",
    ),
    "Monthly Payments Due": (
        "PAYMENTDATE", "DUEDATE", "PAYMENTAMOUNT", "AMOUNT", "BILLMONTH",
    ),
    "Pending Cases Report": (
        "CASEID", "CASENO", "CASESTATUS", "NEXTHEARING", "STATUS",
    ),
    "Unattended Cases Report": (
        "CASEID", "LASTACTION", "PROCEEDING", "HEARINGDATE",
        "ACTIONDATE", "ASSIGNEDTO",
    ),
    "Civil & Criminal by Reference": (
        "CASEID", "CASENO", "CASETYPE", "REFERENCENO", "FIR",
    ),
    "Newly Initiated Reports": (
        "CASEID", "CASENO", "FILINGDATE", "INITIATEDDATE", "CREATEDAT",
    ),
    "Assistant Work Report": (
        "ASSISTANT", "ASSIGNEDTO", "ASSIGNEDBY", "TASK", "WORKTYPE",
        "ACTIONTYPE", "USERID",
    ),
    "Court Clerk Report": (
        "COURTCLERK", "CLERKID", "CLERKNAME", "COURTID", "CASEID",
    ),
    "Colored Case Report": (
        "CASEID", "CASETYPE", "CASESTATUS", "STAYSTATUS",
        "CONNECTIONSTATUS", "BAILSTATUS", "TRIALSTATUS", "COLOR",
    ),
    "Decided Cases": (
        "CASEID", "DECISIONID", "DECISIONDATE", "DECISIONDETAILS",
        "DISPOSALDATE", "DECIDEDDATE", "CASESTATUS",
    ),
}

MAX_TABLES_PER_REPORT = 8
MAX_COLUMNS_PER_TABLE = 8
AUDIT_COLUMN_NAMES = {
    "ADDEDBY", "ADDEDDATETIME", "UPDATEDBY", "UPDATEDDATETIME",
    "CREATEDAT", "UPDATEDAT", "CREATEDBY", "MODIFIEDBY",
    "MODIFIEDAT", "USERAGENT",
}


def _normalize(name: str) -> str:
    return name.upper().replace("_", "").replace("-", "")


def _matching_terms(name: str, terms: tuple[str, ...]) -> tuple[str, ...]:
    normalized = _normalize(name)
    return tuple(term for term in terms if _normalize(term) in normalized)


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
            table_metadata.append((table_name, column_names, primary_key))
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: LMS report-source metadata discovery failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS report-source metadata inventory (concise)")
    print("Oracle metadata only; no business rows, values, or aggregate scans.")
    print(f"Oracle tables inspected: {len(table_metadata)}")
    print(f"LMS modules/reports inventoried: {len(REPORT_PROFILES)}")
    print("Audit-only columns are excluded from candidate scoring.")

    matched_tables = set()
    for report_name, terms in REPORT_PROFILES.items():
        candidates = []
        for table_name, column_names, primary_key in table_metadata:
            table_hits = _matching_terms(table_name, terms)
            column_hits = []
            for column_name in column_names:
                if _normalize(column_name) in AUDIT_COLUMN_NAMES:
                    continue
                hits = _matching_terms(column_name, terms)
                if hits:
                    column_hits.append((column_name, hits))
            if table_hits or column_hits:
                score = len(table_hits) * 3 + len(column_hits)
                candidates.append(
                    (score, table_name, primary_key, table_hits, column_hits)
                )

        candidates.sort(key=lambda item: (-item[0], item[1].upper()))
        print(f"\nREPORT: {report_name} | candidates={len(candidates)}")
        if not candidates:
            print("  NO HIGH-SIGNAL METADATA CANDIDATE")
            continue

        for score, table_name, primary_key, table_hits, column_hits in (
            candidates[:MAX_TABLES_PER_REPORT]
        ):
            matched_tables.add(table_name)
            print(
                f"  {table_name} | score={score} | "
                f"PK={primary_key or '(none)'}"
            )
            if table_hits:
                print(f"    table terms: {', '.join(table_hits)}")
            selected_columns = column_hits[:MAX_COLUMNS_PER_TABLE]
            for column_name, hits in selected_columns:
                print(f"    {column_name}: {', '.join(hits)}")
            remaining = len(column_hits) - len(selected_columns)
            if remaining:
                print(f"    ... {remaining} additional matching columns")

        remaining_tables = len(candidates) - MAX_TABLES_PER_REPORT
        if remaining_tables:
            print(f"  ... {remaining_tables} additional candidate tables")

    print("\nINVENTORY SUMMARY")
    print(f"Tables matched by at least one report: {len(matched_tables)}")
    print(f"Tables with no high-signal match: {len(table_metadata) - len(matched_tables)}")
    print(
        "\nMatches are heuristic discovery leads, not confirmed report "
        "sources or approved joins."
    )
    print("No search routes, user field access, or LLM exposure were enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
