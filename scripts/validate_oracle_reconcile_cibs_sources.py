"""Read-only, aggregate-only validation of Reconcile Cases CIBS source candidates."""

from __future__ import annotations

import decimal
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import settings

TABLES = (
    "TBL_CIBS_DEFERMENTS",
    "TBL_CIBS_DEFER_WITHDRAWALS",
    "TBL_CIBS_USERS",
    "TBL_CUSTOMERS",
)
FIELDS = {
    "TBL_CIBS_DEFERMENTS": (
        "doc_id", "cust_id", "reference_no", "case_no", "case_id_no",
        "deferred_amount", "released_amount", "deferral_date",
        "last_release_date", "released_consumer", "ro_user_id", "ou_id", "order_details",
        "doc_type", "authority_type", "authority_subtype", "order_status",
    ),
    "TBL_CIBS_DEFER_WITHDRAWALS": (
        "doc_id", "parent_doc_id", "cust_id", "withdrawal_amount",
        "balance_amount", "withdrawal_date", "user_id", "in_favour_of", "order_details",
    ),
    "TBL_CIBS_USERS": ("user_id", "login", "name"),
    "TBL_CUSTOMERS": (
        "customerid", "customername", "referenceno", "cirname", "divname",
        "subdivname",
    ),
}
AMOUNTS = {
    ("TBL_CIBS_DEFERMENTS", "deferred_amount"),
    ("TBL_CIBS_DEFERMENTS", "released_amount"),
    ("TBL_CIBS_DEFER_WITHDRAWALS", "withdrawal_amount"),
    ("TBL_CIBS_DEFER_WITHDRAWALS", "balance_amount"),
}
DATES = {
    ("TBL_CIBS_DEFERMENTS", "deferral_date"),
    ("TBL_CIBS_DEFERMENTS", "last_release_date"),
    ("TBL_CIBS_DEFER_WITHDRAWALS", "withdrawal_date"),
}


def _quote(value: str) -> str:
    if not value or '"' in value:
        raise ValueError("Unsafe Oracle identifier.")
    return f'"{value}"'


def _table(schema: str, name: str) -> str:
    return f"{_quote(schema)}.{_quote(name)}"


def _kind(data_type: str) -> str:
    value = data_type.upper()
    if "CHAR" in value or "CLOB" in value:
        return "text"
    if any(item in value for item in ("NUMBER", "FLOAT", "INTEGER", "DECIMAL")):
        return "numeric"
    if "DATE" in value or "TIMESTAMP" in value:
        return "date"
    return "other"


def _relationship_metrics(
    connection, schema, source_table, source_column, target_table,
    target_column, physical_columns,
):
    source = _table(schema, source_table)
    target = _table(schema, target_table)
    source_ref = _quote(
        physical_columns[source_table][source_column.name.casefold()]
    )
    target_ref = _quote(
        physical_columns[target_table][target_column.name.casefold()]
    )
    left = "src.k"
    right = "tgt.k"
    left_kind = _kind(source_column.data_type)
    right_kind = _kind(target_column.data_type)
    if left_kind == right_kind == "numeric":
        comparison = f"{left} = {right}"
    elif left_kind == right_kind == "text":
        comparison = f"TRIM({left}) = TRIM({right})"
    else:
        comparison = f"TRIM(TO_CHAR({left})) = TRIM(TO_CHAR({right}))"

    source_rows = int(
        connection.execute(text(f"SELECT COUNT(*) FROM {source}")).scalar_one()
    )
    if source_rows == 0:
        # Separate aggregate and duplicate-group metrics into CTEs. This
        # avoids ORA-00937 and scans the target only for the aggregate profile
        # and duplicate-key grouping, rather than once per metric.
        target_stats = connection.execute(
            text(
                f"WITH target_aggregate AS ("
                f"SELECT COUNT(*) AS target_rows, "
                f"COUNT({target_ref}) AS target_non_null, "
                f"COUNT(DISTINCT {target_ref}) AS target_distinct_keys "
                f"FROM {target}), "
                f"target_duplicates AS ("
                f"SELECT COUNT(*) AS target_duplicate_groups FROM ("
                f"SELECT {target_ref} FROM {target} "
                f"WHERE {target_ref} IS NOT NULL GROUP BY {target_ref} "
                f"HAVING COUNT(*) > 1)) "
                f"SELECT target_aggregate.target_rows, "
                f"target_aggregate.target_non_null, "
                f"target_aggregate.target_distinct_keys, "
                f"target_duplicates.target_duplicate_groups "
                f"FROM target_aggregate CROSS JOIN target_duplicates"
            )
        ).mappings().one()
        return {
            "source_rows": 0,
            "source_non_null": 0,
            "source_distinct_keys": 0,
            "matched_source_rows": 0,
            "unmatched_source_rows": 0,
            "joined_rows": 0,
            "target_rows": int(target_stats["target_rows"] or 0),
            "target_non_null": int(target_stats["target_non_null"] or 0),
            "target_distinct_keys": int(target_stats["target_distinct_keys"] or 0),
            "target_duplicate_groups": int(
                target_stats["target_duplicate_groups"] or 0
            ),
        }

    sql = f"""
        WITH src AS (
            SELECT {source_ref} AS k FROM {source}
        ),
        tgt AS (
            SELECT {target_ref} AS k, COUNT(*) AS n
            FROM {target}
            WHERE {target_ref} IS NOT NULL
            GROUP BY {target_ref}
        ),
        tgt_stats AS (
            SELECT COUNT(*) AS target_distinct_keys,
                   NVL(SUM(n), 0) AS target_non_null,
                   NVL(SUM(CASE WHEN n > 1 THEN 1 ELSE 0 END), 0)
                       AS target_duplicate_groups
            FROM tgt
        ),
        joined AS (
            SELECT src.k, tgt.n
            FROM src LEFT JOIN tgt ON {comparison}
        )
        SELECT COUNT(*) AS source_rows,
               COUNT(joined.k) AS source_non_null,
               COUNT(DISTINCT joined.k) AS source_distinct_keys,
               NVL(SUM(CASE WHEN joined.n IS NOT NULL THEN 1 ELSE 0 END), 0)
                   AS matched_source_rows,
               NVL(SUM(CASE WHEN joined.k IS NOT NULL AND joined.n IS NULL
                   THEN 1 ELSE 0 END), 0) AS unmatched_source_rows,
               NVL(SUM(joined.n), 0) AS joined_rows,
               (SELECT COUNT(*) FROM {target}) AS target_rows,
               stats.target_non_null,
               stats.target_distinct_keys,
               stats.target_duplicate_groups
        FROM joined CROSS JOIN tgt_stats stats
        GROUP BY stats.target_non_null, stats.target_distinct_keys,
                 stats.target_duplicate_groups
    """
    row = connection.execute(text(sql)).mappings().one()
    return {key: int(value or 0) for key, value in row.items()}


def _table_profile(connection, schema, table_name, columns, physical_columns):
    table = _table(schema, table_name)
    expressions = []
    aliases = []
    for index, column_name in enumerate(FIELDS[table_name]):
        column = columns.get(column_name.casefold())
        if column is None:
            continue
        ref = _quote(
            physical_columns[table_name][column.name.casefold()]
        )
        count_alias = f"nonnull_{index}"
        expressions.append(f"COUNT({ref}) AS {count_alias}")
        aliases.append((column.name, "non_null", count_alias))
        key = (table_name, column.name.casefold())
        if key in AMOUNTS and _kind(column.data_type) == "numeric":
            sum_alias = f"sum_{index}"
            expressions.append(f"SUM({ref}) AS {sum_alias}")
            aliases.append((column.name, "sum", sum_alias))
        if key in DATES and _kind(column.data_type) == "date":
            min_alias, max_alias = f"min_{index}", f"max_{index}"
            expressions.extend([
                f"TO_CHAR(MIN({ref}), 'YYYY-MM-DD HH24:MI:SS') AS {min_alias}",
                f"TO_CHAR(MAX({ref}), 'YYYY-MM-DD HH24:MI:SS') AS {max_alias}",
            ])
            aliases.extend([
                (column.name, "min", min_alias),
                (column.name, "max", max_alias),
            ])
    if not expressions:
        return {}
    row = connection.execute(
        text(f"SELECT {', '.join(expressions)} FROM {table}")
    ).mappings().one()
    result = {}
    for field, metric, alias in aliases:
        result.setdefault(field, {})[metric] = row[alias]
    return result



def _consumer_scope_metrics(connection, schema, tables, physical_columns):
    """Count distinct CIBS consumers without exposing customer identifiers."""
    deferments = tables["TBL_CIBS_DEFERMENTS"]
    withdrawals = tables["TBL_CIBS_DEFER_WITHDRAWALS"]
    customers = tables["TBL_CUSTOMERS"]
    d_cust = _quote(physical_columns[deferments]["cust_id"])
    w_cust = _quote(physical_columns[withdrawals]["cust_id"])
    c_id = _quote(physical_columns[customers]["customerid"])
    sql = f"""
        WITH deferment_consumers AS (
            SELECT DISTINCT {d_cust} AS customer_key
            FROM {_table(schema, deferments)}
            WHERE {d_cust} IS NOT NULL
        ),
        withdrawal_consumers AS (
            SELECT DISTINCT {w_cust} AS customer_key
            FROM {_table(schema, withdrawals)}
            WHERE {w_cust} IS NOT NULL
        )
        SELECT
            (SELECT COUNT(*) FROM deferment_consumers)
                AS deferment_consumers,
            (SELECT COUNT(*) FROM withdrawal_consumers)
                AS withdrawal_consumers,
            (SELECT COUNT(*) FROM deferment_consumers d
             JOIN {_table(schema, customers)} c
               ON c.{c_id} = d.customer_key)
                AS deferment_consumers_in_customers,
            (SELECT COUNT(*) FROM withdrawal_consumers w
             JOIN {_table(schema, customers)} c
               ON c.{c_id} = w.customer_key)
                AS withdrawal_consumers_in_customers,
            (SELECT COUNT(*) FROM deferment_consumers d
             JOIN withdrawal_consumers w
               ON w.customer_key = d.customer_key)
                AS consumers_in_both
        FROM dual
    """
    row = connection.execute(text(sql)).mappings().one()
    return {key: int(value or 0) for key, value in row.items()}



def _deferments_not_in_lms_metrics(connection, schema, tables, physical_columns, case_table):
    """Compare all-history, positive-document, and positive-consumer scopes."""
    deferments, withdrawals, customers = (
        tables["TBL_CIBS_DEFERMENTS"],
        tables["TBL_CIBS_DEFER_WITHDRAWALS"],
        tables["TBL_CUSTOMERS"],
    )
    d = {key: _quote(physical_columns[deferments][key]) for key in
         ("doc_id", "cust_id", "deferred_amount")}
    w = {key: _quote(physical_columns[withdrawals][key]) for key in
         ("parent_doc_id", "withdrawal_amount")}
    c = {key: _quote(physical_columns[customers][key]) for key in
         ("customerid", "referenceno")}
    case_ref = _quote(physical_columns[case_table]["referenceno"])
    sql = f"""
        WITH no_lms_customers AS (
            SELECT DISTINCT c.{c["customerid"]} AS customer_key
            FROM {_table(schema, customers)} c
            WHERE EXISTS (
                SELECT 1 FROM {_table(schema, deferments)} d
                WHERE d.{d["cust_id"]} = c.{c["customerid"]}
            )
            AND NOT EXISTS (
                SELECT 1 FROM {_table(schema, case_table)} l
                WHERE TRIM(l.{case_ref}) = TRIM(c.{c["referenceno"]})
            )
        ),
        withdrawals_by_document AS (
            SELECT w.{w["parent_doc_id"]} AS document_key,
                   SUM(w.{w["withdrawal_amount"]}) AS withdrawn_total
            FROM {_table(schema, withdrawals)} w
            GROUP BY w.{w["parent_doc_id"]}
        ),
        document_balances AS (
            SELECT d.{d["doc_id"]} AS document_key,
                   d.{d["cust_id"]} AS customer_key,
                   NVL(d.{d["deferred_amount"]}, 0) AS deferred_total,
                   NVL(w.withdrawn_total, 0) AS withdrawn_total,
                   NVL(d.{d["deferred_amount"]}, 0)
                       - NVL(w.withdrawn_total, 0) AS still_deferred
            FROM {_table(schema, deferments)} d
            LEFT JOIN withdrawals_by_document w
              ON w.document_key = d.{d["doc_id"]}
        ),
        report_documents AS (
            SELECT b.*
            FROM document_balances b
            JOIN no_lms_customers n ON n.customer_key = b.customer_key
        ),
        customer_balances AS (
            SELECT customer_key,
                   SUM(deferred_total) AS deferred_total,
                   SUM(withdrawn_total) AS withdrawn_total,
                   SUM(still_deferred) AS still_deferred
            FROM report_documents
            GROUP BY customer_key
        ),
        all_history AS (
            SELECT COUNT(*) AS consumer_count,
                   SUM(deferred_total) AS deferred_total,
                   SUM(withdrawn_total) AS withdrawn_total,
                   SUM(still_deferred) AS still_deferred
            FROM customer_balances
        ),
        positive_documents AS (
            SELECT *
            FROM report_documents
            WHERE still_deferred > 0
        ),
        positive_consumers AS (
            SELECT *
            FROM customer_balances
            WHERE still_deferred > 0
        ),
        zero_consumers AS (
            SELECT *
            FROM customer_balances
            WHERE still_deferred = 0
        ),
        negative_consumers AS (
            SELECT *
            FROM customer_balances
            WHERE still_deferred < 0
        ),
        nonpositive_consumers AS (
            SELECT *
            FROM customer_balances
            WHERE still_deferred <= 0
        ),
        consumer_partition AS (
            SELECT
                (SELECT COUNT(*) FROM positive_consumers)
                  + (SELECT COUNT(*) FROM nonpositive_consumers)
                    AS partition_consumer_count,
                (SELECT SUM(deferred_total) FROM positive_consumers)
                  + (SELECT SUM(deferred_total) FROM nonpositive_consumers)
                    AS partition_deferred_total,
                (SELECT SUM(withdrawn_total) FROM positive_consumers)
                  + (SELECT SUM(withdrawn_total) FROM nonpositive_consumers)
                    AS partition_withdrawn_total,
                (SELECT SUM(still_deferred) FROM positive_consumers)
                  + (SELECT SUM(still_deferred) FROM nonpositive_consumers)
                    AS partition_still_deferred
            FROM dual
        )
        SELECT all_history.consumer_count,
               all_history.deferred_total,
               all_history.withdrawn_total,
               all_history.still_deferred,
               (SELECT COUNT(*) FROM report_documents)
                   AS all_deferment_documents,
               (SELECT COUNT(*) FROM positive_documents)
                   AS positive_deferment_documents,
               (SELECT COUNT(DISTINCT customer_key) FROM positive_documents)
                   AS positive_document_consumers,
               (SELECT SUM(deferred_total) FROM positive_documents)
                   AS positive_document_deferred,
               (SELECT SUM(withdrawn_total) FROM positive_documents)
                   AS positive_document_withdrawn,
               (SELECT SUM(still_deferred) FROM positive_documents)
                   AS positive_document_still_deferred,
               (SELECT COUNT(*) FROM positive_consumers)
                   AS positive_balance_consumers,
               (SELECT SUM(deferred_total) FROM positive_consumers)
                   AS positive_consumer_deferred,
               (SELECT SUM(withdrawn_total) FROM positive_consumers)
                   AS positive_consumer_withdrawn,
               (SELECT SUM(still_deferred) FROM positive_consumers)
                   AS positive_consumer_still_deferred,
               (SELECT COUNT(*) FROM zero_consumers)
                   AS zero_balance_consumers,
               (SELECT COUNT(*) FROM negative_consumers)
                   AS negative_balance_consumers,
               (SELECT COUNT(*) FROM nonpositive_consumers)
                   AS nonpositive_balance_consumers,
               consumer_partition.partition_consumer_count,
               consumer_partition.partition_deferred_total,
               consumer_partition.partition_withdrawn_total,
               consumer_partition.partition_still_deferred,
               CASE
                 WHEN consumer_partition.partition_consumer_count =
                      all_history.consumer_count
                  AND ABS(NVL(consumer_partition.partition_deferred_total, 0)
                      - NVL(all_history.deferred_total, 0)) < 0.01
                  AND ABS(NVL(consumer_partition.partition_withdrawn_total, 0)
                      - NVL(all_history.withdrawn_total, 0)) < 0.01
                  AND ABS(NVL(consumer_partition.partition_still_deferred, 0)
                      - NVL(all_history.still_deferred, 0)) < 0.01
                 THEN 'PASS' ELSE 'FAIL'
               END AS positive_plus_nonpositive_reconciles
        FROM all_history CROSS JOIN consumer_partition
    """
    row = connection.execute(text(sql)).mappings().one()
    return dict(row)



def _cibs_category_profiles(connection, schema, tables, physical_columns):
    """Print aggregate category distributions for likely CIBS report filters."""
    candidates = (
        ("TBL_CIBS_DEFERMENTS", "doc_type"),
        ("TBL_CIBS_DEFERMENTS", "authority_type"),
        ("TBL_CIBS_DEFERMENTS", "authority_subtype"),
    )
    print("\nCIBS CATEGORY DISTRIBUTIONS (aggregate counts only)")
    for logical_table, field in candidates:
        actual = tables.get(logical_table)
        if not actual:
            continue
        physical = physical_columns.get(actual, {}).get(field)
        if not physical:
            continue
        ref = _quote(physical)
        sql = f"""
            SELECT NVL(TO_CHAR({ref}), '<NULL>') AS category_value,
                   COUNT(*) AS row_count,
                   COUNT(DISTINCT {_quote(physical_columns[actual]['cust_id'])})
                       AS consumer_count,
                   SUM(NVL({_quote(physical_columns[actual]['deferred_amount'])}, 0))
                       AS deferred_total
            FROM {_table(schema, actual)}
            GROUP BY {ref}
            ORDER BY COUNT(*) DESC
        """
        print(f"\n{actual}.{physical}")
        for row in connection.execute(text(sql)).mappings():
            print(
                f"  value={row['category_value']!r}; "
                f"rows={int(row['row_count'] or 0):,}; "
                f"consumers={int(row['consumer_count'] or 0):,}; "
                f"deferred={row['deferred_total']}"
            )


def _reference_no_scope_metrics(connection, schema, tables, physical_columns, case_table):
    """Compare the UI's reference-number grain with customer-id grain."""
    deferments = tables["TBL_CIBS_DEFERMENTS"]
    withdrawals = tables["TBL_CIBS_DEFER_WITHDRAWALS"]
    customers = tables["TBL_CUSTOMERS"]
    d = {key: _quote(physical_columns[deferments][key]) for key in
         ("doc_id", "cust_id", "reference_no", "deferred_amount")}
    w = {key: _quote(physical_columns[withdrawals][key]) for key in
         ("parent_doc_id", "withdrawal_amount")}
    c_ref = _quote(physical_columns[customers]["referenceno"])
    l_ref = _quote(physical_columns[case_table]["referenceno"])
    sql = f"""
        WITH withdrawal_totals AS (
            SELECT {w["parent_doc_id"]} AS doc_id,
                   SUM({w["withdrawal_amount"]}) AS withdrawn
            FROM {_table(schema, withdrawals)}
            GROUP BY {w["parent_doc_id"]}
        ),
        documents AS (
            SELECT d.{d["reference_no"]} AS reference_no,
                   d.{d["cust_id"]} AS customer_id,
                   NVL(d.{d["deferred_amount"]}, 0) AS deferred,
                   NVL(w.withdrawn, 0) AS withdrawn,
                   NVL(d.{d["deferred_amount"]}, 0) - NVL(w.withdrawn, 0)
                       AS outstanding
            FROM {_table(schema, deferments)} d
            LEFT JOIN withdrawal_totals w
              ON w.doc_id = d.{d["doc_id"]}
            WHERE d.{d["reference_no"]} IS NOT NULL
        ),
        reference_balances AS (
            SELECT reference_no,
                   SUM(deferred) AS deferred,
                   SUM(withdrawn) AS withdrawn,
                   SUM(outstanding) AS outstanding
            FROM documents
            GROUP BY reference_no
        ),
        no_lms_references AS (
            SELECT r.*
            FROM reference_balances r
            WHERE NOT EXISTS (
                SELECT 1 FROM {_table(schema, case_table)} l
                WHERE TRIM(l.{l_ref}) = TRIM(r.reference_no)
            )
        ),
        customer_scoped AS (
            SELECT DISTINCT d.customer_id
            FROM documents d
            JOIN {_table(schema, customers)} c
              ON c.{_quote(physical_columns[customers]["customerid"])} = d.customer_id
            WHERE NOT EXISTS (
                SELECT 1 FROM {_table(schema, case_table)} l
                WHERE TRIM(l.{l_ref}) = TRIM(c.{c_ref})
            )
        )
        SELECT
            (SELECT COUNT(*) FROM reference_balances) AS all_references,
            (SELECT COUNT(*) FROM no_lms_references) AS no_lms_references,
            (SELECT SUM(deferred) FROM no_lms_references) AS no_lms_deferred,
            (SELECT SUM(withdrawn) FROM no_lms_references) AS no_lms_withdrawn,
            (SELECT SUM(outstanding) FROM no_lms_references) AS no_lms_outstanding,
            (SELECT COUNT(*) FROM no_lms_references WHERE outstanding > 0)
                AS positive_outstanding_references,
            (SELECT COUNT(*) FROM no_lms_references WHERE outstanding = 0)
                AS zero_outstanding_references,
            (SELECT COUNT(*) FROM no_lms_references WHERE outstanding < 0)
                AS negative_outstanding_references,
            (SELECT COUNT(*) FROM customer_scoped) AS customer_id_scope
        FROM dual
    """
    row = connection.execute(text(sql)).mappings().one()
    return dict(row)



def _targeted_report_scope_metrics(connection, schema, tables, physical_columns, case_table):
    """Test direct reference-number exclusion and alternative balance semantics."""
    deferments = tables["TBL_CIBS_DEFERMENTS"]
    withdrawals = tables["TBL_CIBS_DEFER_WITHDRAWALS"]
    customers = tables["TBL_CUSTOMERS"]
    d = {key: _quote(physical_columns[deferments][key]) for key in (
        "doc_id", "cust_id", "reference_no", "deferred_amount",
        "released_amount", "doc_type", "authority_type", "authority_subtype",
    )}
    w = {key: _quote(physical_columns[withdrawals][key]) for key in (
        "parent_doc_id", "withdrawal_amount", "balance_amount",
    )}
    c_id = _quote(physical_columns[customers]["customerid"])
    c_ref = _quote(physical_columns[customers]["referenceno"])
    l_ref = _quote(physical_columns[case_table]["referenceno"])
    sql = f"""
        WITH withdrawal_by_doc AS (
            SELECT {w["parent_doc_id"]} doc_id,
                   SUM(NVL({w["withdrawal_amount"]}, 0)) withdrawn,
                   MAX({w["balance_amount"]}) max_event_balance,
                   COUNT({w["balance_amount"]}) balance_events
            FROM {_table(schema, withdrawals)}
            GROUP BY {w["parent_doc_id"]}
        ),
        docs AS (
            SELECT d.{d["doc_id"]} doc_id, d.{d["cust_id"]} cust_id,
                   d.{d["reference_no"]} reference_no,
                   NVL(d.{d["deferred_amount"]}, 0) deferred,
                   NVL(d.{d["released_amount"]}, 0) released,
                   NVL(w.withdrawn, 0) withdrawn,
                   NVL(d.{d["deferred_amount"]}, 0)
                     - NVL(w.withdrawn, 0) AS withdrawal_balance,
                   NVL(d.{d["deferred_amount"]}, 0)
                     - NVL(d.{d["released_amount"]}, 0) AS released_balance,
                   w.max_event_balance, w.balance_events,
                   d.{d["doc_type"]} doc_type,
                   d.{d["authority_type"]} authority_type,
                   d.{d["authority_subtype"]} authority_subtype
            FROM {_table(schema, deferments)} d
            LEFT JOIN withdrawal_by_doc w
              ON w.doc_id = d.{d["doc_id"]}
            WHERE d.{d["reference_no"]} IS NOT NULL
        ),
        no_lms_docs AS (
            SELECT x.* FROM docs x
            WHERE NOT EXISTS (
                SELECT 1 FROM {_table(schema, case_table)} l
                WHERE TRIM(l.{l_ref}) = TRIM(x.reference_no)
            )
        ),
        ref_balances AS (
            SELECT reference_no, SUM(deferred) deferred,
                   SUM(released) released, SUM(withdrawn) withdrawn,
                   SUM(withdrawal_balance) withdrawal_balance,
                   SUM(released_balance) released_balance
            FROM no_lms_docs GROUP BY reference_no
        ),
        customer_balances AS (
            SELECT cust_id, SUM(deferred) deferred,
                   SUM(released) released, SUM(withdrawn) withdrawn,
                   SUM(withdrawal_balance) withdrawal_balance,
                   SUM(released_balance) released_balance
            FROM no_lms_docs GROUP BY cust_id
        ),
        overall AS (
            SELECT COUNT(*) docs, COUNT(DISTINCT cust_id) consumers,
                   COUNT(DISTINCT reference_no) references_count,
                   SUM(deferred) deferred, SUM(released) released,
                   SUM(withdrawn) withdrawn,
                   SUM(withdrawal_balance) withdrawal_balance,
                   SUM(released_balance) released_balance,
                   SUM(CASE WHEN withdrawal_balance > 0 THEN 1 ELSE 0 END)
                     positive_docs,
                   SUM(CASE WHEN released_balance > 0 THEN 1 ELSE 0 END)
                     released_positive_docs,
                   SUM(CASE WHEN max_event_balance > 0 THEN 1 ELSE 0 END)
                     docs_last_event_balance_positive,
                   SUM(CASE WHEN balance_events > 0 THEN 1 ELSE 0 END)
                     docs_with_balance_events
            FROM no_lms_docs
        )
        SELECT overall.*,
          (SELECT COUNT(*) FROM ref_balances) ref_groups,
          (SELECT COUNT(*) FROM ref_balances WHERE withdrawal_balance > 0)
            positive_ref_groups,
          (SELECT COUNT(*) FROM ref_balances WHERE withdrawal_balance <= 0)
            nonpositive_ref_groups,
          (SELECT COUNT(*) FROM customer_balances) customer_groups,
          (SELECT COUNT(*) FROM customer_balances WHERE withdrawal_balance > 0)
            positive_customer_groups,
          (SELECT COUNT(*) FROM customer_balances WHERE withdrawal_balance <= 0)
            nonpositive_customer_groups,
          (SELECT SUM(deferred) FROM ref_balances) ref_deferred,
          (SELECT SUM(withdrawn) FROM ref_balances) ref_withdrawn,
          (SELECT SUM(withdrawal_balance) FROM ref_balances) ref_outstanding,
          (SELECT SUM(deferred) FROM customer_balances) customer_deferred,
          (SELECT SUM(withdrawn) FROM customer_balances) customer_withdrawn,
          (SELECT SUM(withdrawal_balance) FROM customer_balances)
            customer_outstanding
        FROM overall
    """
    row = connection.execute(text(sql)).mappings().one()
    print("\nDIRECT REFERENCE_NO SCOPE + BALANCE SEMANTICS (aggregate only)")
    for key, value in row.items():
        print(f"  {key}: {value}")

    print("\nDIRECT NO-LMS REFERENCE SCOPE BY CODED DIMENSIONS")
    for field in ("doc_type", "authority_type", "authority_subtype"):
        grouped_sql = f"""
            WITH withdrawal_by_doc AS (
                SELECT {w["parent_doc_id"]} doc_id,
                       SUM(NVL({w["withdrawal_amount"]}, 0)) withdrawn
                FROM {_table(schema, withdrawals)}
                GROUP BY {w["parent_doc_id"]}
            ),
            no_lms_docs AS (
                SELECT d.{d["cust_id"]} cust_id,
                       d.{d["reference_no"]} reference_no,
                       NVL(d.{d["deferred_amount"]}, 0) deferred,
                       NVL(w.withdrawn, 0) withdrawn,
                       NVL(d.{d["deferred_amount"]}, 0)
                         - NVL(w.withdrawn, 0) outstanding,
                       d.{d[field]} category
                FROM {_table(schema, deferments)} d
                LEFT JOIN withdrawal_by_doc w
                  ON w.doc_id = d.{d["doc_id"]}
                WHERE d.{d["reference_no"]} IS NOT NULL
                  AND NOT EXISTS (
                    SELECT 1 FROM {_table(schema, case_table)} l
                    WHERE TRIM(l.{l_ref}) = TRIM(d.{d["reference_no"]})
                  )
            )
            SELECT NVL(TO_CHAR(category), '<NULL>') code,
                   COUNT(*) documents,
                   COUNT(DISTINCT cust_id) consumers,
                   COUNT(DISTINCT reference_no) references_count,
                   SUM(deferred) deferred, SUM(withdrawn) withdrawn,
                   SUM(outstanding) outstanding
            FROM no_lms_docs
            GROUP BY category
            ORDER BY COUNT(*) DESC
        """
        print(f"  {field}:")
        for item in connection.execute(text(grouped_sql)).mappings():
            print("    " + "; ".join(f"{k}={v}" for k, v in item.items()))

    customer_scope_sql = f"""
        SELECT COUNT(DISTINCT d.{d["cust_id"]}) consumers,
               COUNT(DISTINCT d.{d["reference_no"]}) references_count,
               COUNT(*) documents,
               SUM(NVL(d.{d["deferred_amount"]}, 0)) deferred,
               SUM(NVL(d.{d["released_amount"]}, 0)) released
        FROM {_table(schema, deferments)} d
        JOIN {_table(schema, customers)} c
          ON c.{c_id} = d.{d["cust_id"]}
        WHERE d.{d["reference_no"]} IS NOT NULL
          AND NOT EXISTS (
            SELECT 1 FROM {_table(schema, case_table)} l
            WHERE TRIM(l.{l_ref}) = TRIM(c.{c_ref})
          )
    """
    customer_scope = connection.execute(text(customer_scope_sql)).mappings().one()
    print("\nCUSTOMER-MASTER REFERENCE EXCLUSION COMPARISON")
    for key, value in customer_scope.items():
        print(f"  {key}: {value}")




def _report_scope_crosscheck(connection, schema, tables, physical_columns, case_table):
    """Compare CIBS-reference and customer-master exclusions for the UI candidate."""
    dtab = tables["TBL_CIBS_DEFERMENTS"]
    wtab = tables["TBL_CIBS_DEFER_WITHDRAWALS"]
    ctab = tables["TBL_CUSTOMERS"]
    d = {key: _quote(physical_columns[dtab][key]) for key in (
        "doc_id", "cust_id", "reference_no", "deferred_amount",
        "released_amount", "doc_type", "authority_type",
    )}
    w = {key: _quote(physical_columns[wtab][key]) for key in (
        "parent_doc_id", "withdrawal_amount",
    )}
    c_id = _quote(physical_columns[ctab]["customerid"])
    c_ref = _quote(physical_columns[ctab]["referenceno"])
    l_ref = _quote(physical_columns[case_table]["referenceno"])
    sql = f"""
        WITH withdrawal_by_doc AS (
            SELECT {w["parent_doc_id"]} doc_id,
                   SUM(NVL({w["withdrawal_amount"]}, 0)) withdrawn
            FROM {_table(schema, wtab)}
            GROUP BY {w["parent_doc_id"]}
        ),
        base_docs AS (
            SELECT d.{d["doc_id"]} doc_id, d.{d["cust_id"]} cust_id,
                   d.{d["reference_no"]} cibs_reference,
                   c.{c_ref} customer_reference,
                   d.{d["doc_type"]} doc_type,
                   d.{d["authority_type"]} authority_type,
                   NVL(d.{d["deferred_amount"]}, 0) deferred,
                   NVL(d.{d["released_amount"]}, 0) released,
                   NVL(w.withdrawn, 0) withdrawn
            FROM {_table(schema, dtab)} d
            LEFT JOIN {_table(schema, ctab)} c
              ON c.{c_id} = d.{d["cust_id"]}
            LEFT JOIN withdrawal_by_doc w
              ON w.doc_id = d.{d["doc_id"]}
        ),
        scoped AS (
            SELECT 'CIBS_REFERENCE' scope_name, b.*
            FROM base_docs b
            WHERE b.cibs_reference IS NOT NULL
              AND NOT EXISTS (
                SELECT 1 FROM {_table(schema, case_table)} l
                WHERE TRIM(l.{l_ref}) = TRIM(b.cibs_reference)
              )
            UNION ALL
            SELECT 'CUSTOMER_REFERENCE' scope_name, b.*
            FROM base_docs b
            WHERE b.customer_reference IS NOT NULL
              AND NOT EXISTS (
                SELECT 1 FROM {_table(schema, case_table)} l
                WHERE TRIM(l.{l_ref}) = TRIM(b.customer_reference)
              )
        ),
        consumer_balances AS (
            SELECT scope_name, doc_type, authority_type, cust_id,
                   SUM(deferred) deferred, SUM(released) released,
                   SUM(withdrawn) withdrawn
            FROM scoped
            GROUP BY scope_name, doc_type, authority_type, cust_id
        )
        SELECT scope_name, doc_type, authority_type,
               COUNT(*) consumers,
               SUM(deferred) deferred,
               SUM(released) released,
               SUM(withdrawn) withdrawn,
               SUM(deferred - withdrawn) withdrawal_still_deferred,
               SUM(deferred - released) released_still_deferred,
               SUM(CASE WHEN deferred - withdrawn > 0 THEN 1 ELSE 0 END)
                 positive_withdrawal_consumers,
               SUM(CASE WHEN deferred - released > 0 THEN 1 ELSE 0 END)
                 positive_released_consumers,
               SUM(CASE WHEN deferred - withdrawn > 0
                        THEN deferred ELSE 0 END)
                 positive_withdrawal_deferred,
               SUM(CASE WHEN deferred - withdrawn > 0
                        THEN deferred - withdrawn ELSE 0 END)
                 positive_withdrawal_still_deferred,
               SUM(CASE WHEN deferred - released > 0
                        THEN deferred ELSE 0 END)
                 positive_released_deferred,
               SUM(CASE WHEN deferred - released > 0
                        THEN deferred - released ELSE 0 END)
                 positive_released_still_deferred
        FROM consumer_balances
        GROUP BY scope_name, doc_type, authority_type
        ORDER BY scope_name, authority_type, doc_type
    """
    print("\\nUI SCOPE CROSS-CHECK: CIBS REFERENCE VS CUSTOMER-MASTER REFERENCE")
    for row in connection.execute(text(sql)).mappings():
        print("  " + "; ".join(f"{key}={value}" for key, value in row.items()))


def _authority_doc_type_matrix(connection, schema, tables, physical_columns, case_table):
    """Compare coded CIBS populations at consumer and reference grain."""
    dtab = tables["TBL_CIBS_DEFERMENTS"]
    wtab = tables["TBL_CIBS_DEFER_WITHDRAWALS"]
    d = {key: _quote(physical_columns[dtab][key]) for key in (
        "doc_id", "cust_id", "reference_no", "deferred_amount",
        "released_amount", "doc_type", "authority_type", "authority_subtype",
    )}
    w = {key: _quote(physical_columns[wtab][key]) for key in (
        "parent_doc_id", "withdrawal_amount",
    )}
    lref = _quote(physical_columns[case_table]["referenceno"])
    cte = f"""
        WITH withdrawal_by_doc AS (
            SELECT {w["parent_doc_id"]} doc_id,
                   SUM(NVL({w["withdrawal_amount"]}, 0)) withdrawn
            FROM {_table(schema, wtab)}
            GROUP BY {w["parent_doc_id"]}
        ),
        eligible_docs AS (
            SELECT d.{d["doc_id"]} doc_id, d.{d["cust_id"]} cust_id,
                   d.{d["reference_no"]} reference_no,
                   d.{d["doc_type"]} doc_type,
                   d.{d["authority_type"]} authority_type,
                   NVL(d.{d["deferred_amount"]}, 0) deferred,
                   NVL(d.{d["released_amount"]}, 0) released,
                   NVL(w.withdrawn, 0) withdrawn,
                   NVL(d.{d["deferred_amount"]}, 0)
                     - NVL(w.withdrawn, 0) withdrawal_outstanding,
                   NVL(d.{d["deferred_amount"]}, 0)
                     - NVL(d.{d["released_amount"]}, 0) released_outstanding
            FROM {_table(schema, dtab)} d
            LEFT JOIN withdrawal_by_doc w
              ON w.doc_id = d.{d["doc_id"]}
            WHERE d.{d["reference_no"]} IS NOT NULL
              AND NOT EXISTS (
                SELECT 1 FROM {_table(schema, case_table)} l
                WHERE TRIM(l.{lref}) = TRIM(d.{d["reference_no"]})
              )
        ),
        consumer_balances AS (
            SELECT doc_type, authority_type, cust_id,
                   SUM(deferred) deferred, SUM(released) released,
                   SUM(withdrawn) withdrawn,
                   SUM(withdrawal_outstanding) withdrawal_outstanding,
                   SUM(released_outstanding) released_outstanding
            FROM eligible_docs
            GROUP BY doc_type, authority_type, cust_id
        ),
        reference_balances AS (
            SELECT doc_type, authority_type, reference_no,
                   SUM(deferred) deferred, SUM(released) released,
                   SUM(withdrawn) withdrawn,
                   SUM(withdrawal_outstanding) withdrawal_outstanding,
                   SUM(released_outstanding) released_outstanding
            FROM eligible_docs
            GROUP BY doc_type, authority_type, reference_no
        )
    """
    print("\nDOC_TYPE x AUTHORITY_TYPE CROSS-TAB (direct no-LMS scope)")
    sql = cte + """
        SELECT doc_type, authority_type,
               COUNT(*) document_count,
               COUNT(DISTINCT cust_id) document_consumers,
               SUM(deferred) deferred, SUM(released) released,
               SUM(withdrawn) withdrawn,
               SUM(withdrawal_outstanding) withdrawal_outstanding,
               SUM(released_outstanding) released_outstanding
        FROM eligible_docs
        GROUP BY doc_type, authority_type
        ORDER BY authority_type, doc_type
    """
    for row in connection.execute(text(sql)).mappings():
        print("  " + "; ".join(f"{k}={v}" for k, v in row.items()))

    print("\nAUTHORITY / DOC-TYPE CONSUMER BALANCE PARTITIONS")
    sql = cte + """
        SELECT doc_type, authority_type,
               COUNT(*) consumers,
               SUM(CASE WHEN withdrawal_outstanding > 0 THEN 1 ELSE 0 END)
                 positive_withdrawal_consumers,
               SUM(CASE WHEN withdrawal_outstanding = 0 THEN 1 ELSE 0 END)
                 zero_withdrawal_consumers,
               SUM(CASE WHEN withdrawal_outstanding < 0 THEN 1 ELSE 0 END)
                 negative_withdrawal_consumers,
               SUM(CASE WHEN released_outstanding > 0 THEN 1 ELSE 0 END)
                 positive_released_consumers,
               SUM(CASE WHEN released_outstanding = 0 THEN 1 ELSE 0 END)
                 zero_released_consumers,
               SUM(CASE WHEN released_outstanding < 0 THEN 1 ELSE 0 END)
                 negative_released_consumers,
               SUM(deferred) deferred,
               SUM(released) released,
               SUM(withdrawn) withdrawn,
               SUM(withdrawal_outstanding) withdrawal_outstanding,
               SUM(released_outstanding) released_outstanding,
               SUM(CASE WHEN withdrawal_outstanding > 0 THEN deferred ELSE 0 END)
                 positive_withdrawal_deferred,
               SUM(CASE WHEN withdrawal_outstanding > 0 THEN released ELSE 0 END)
                 positive_withdrawal_released,
               SUM(CASE WHEN withdrawal_outstanding > 0 THEN withdrawal_outstanding ELSE 0 END)
                 positive_withdrawal_outstanding,
               SUM(CASE WHEN released_outstanding > 0 THEN deferred ELSE 0 END)
                 positive_released_deferred,
               SUM(CASE WHEN released_outstanding > 0 THEN released ELSE 0 END)
                 positive_released_amount,
               SUM(CASE WHEN released_outstanding > 0 THEN released_outstanding ELSE 0 END)
                 positive_released_outstanding
        FROM consumer_balances
        GROUP BY doc_type, authority_type
        ORDER BY authority_type, doc_type
    """
    for row in connection.execute(text(sql)).mappings():
        print("  " + "; ".join(f"{k}={v}" for k, v in row.items()))

    print("\nAUTHORITY_TYPE=1 RELEASED VS WITHDRAWAL TOTALS BY BALANCE SIGN")
    sql = cte + """
        SELECT COUNT(*) consumers,
               SUM(CASE WHEN withdrawal_outstanding > 0 THEN 1 ELSE 0 END)
                 positive_withdrawal,
               SUM(CASE WHEN withdrawal_outstanding <= 0 THEN 1 ELSE 0 END)
                 nonpositive_withdrawal,
               SUM(CASE WHEN released_outstanding > 0 THEN 1 ELSE 0 END)
                 positive_released,
               SUM(CASE WHEN released_outstanding <= 0 THEN 1 ELSE 0 END)
                 nonpositive_released,
               SUM(deferred) deferred, SUM(released) released,
               SUM(withdrawn) withdrawn,
               SUM(withdrawal_outstanding) withdrawal_outstanding,
               SUM(released_outstanding) released_outstanding,
               SUM(CASE WHEN withdrawal_outstanding > 0 THEN deferred ELSE 0 END)
                 positive_withdrawal_deferred,
               SUM(CASE WHEN withdrawal_outstanding > 0 THEN released ELSE 0 END)
                 positive_withdrawal_released,
               SUM(CASE WHEN withdrawal_outstanding > 0 THEN withdrawal_outstanding ELSE 0 END)
                 positive_withdrawal_outstanding,
               SUM(CASE WHEN released_outstanding > 0 THEN deferred ELSE 0 END)
                 positive_released_deferred,
               SUM(CASE WHEN released_outstanding > 0 THEN released ELSE 0 END)
                 positive_released_amount,
               SUM(CASE WHEN released_outstanding > 0 THEN released_outstanding ELSE 0 END)
                 positive_released_outstanding
        FROM consumer_balances
        WHERE authority_type = 1
    """
    row = connection.execute(text(sql)).mappings().one()
    for key, value in row.items():
        print(f"  {key}: {value}")



def _latest_event_balance_audit(connection, schema, tables, physical_columns, case_table):
    """Compare cumulative withdrawals with the latest stored balance snapshot."""
    dtab = tables["TBL_CIBS_DEFERMENTS"]
    wtab = tables["TBL_CIBS_DEFER_WITHDRAWALS"]
    d = {key: _quote(physical_columns[dtab][key]) for key in (
        "doc_id", "cust_id", "reference_no", "deferred_amount",
        "released_amount", "deferral_date", "doc_type", "authority_type",
    )}
    w = {key: _quote(physical_columns[wtab][key]) for key in (
        "doc_id", "parent_doc_id", "withdrawal_amount", "balance_amount",
        "withdrawal_date", "in_favour_of",
    )}
    lref = _quote(physical_columns[case_table]["referenceno"])
    cte = f"""
        WITH withdrawal_ranked AS (
            SELECT w.{w["parent_doc_id"]} parent_doc_id,
                   w.{w["withdrawal_amount"]} withdrawal_amount,
                   w.{w["balance_amount"]} balance_amount,
                   w.{w["withdrawal_date"]} withdrawal_date,
                   w.{w["in_favour_of"]} in_favour_of,
                   ROW_NUMBER() OVER (
                     PARTITION BY w.{w["parent_doc_id"]}
                     ORDER BY w.{w["withdrawal_date"]} DESC NULLS LAST,
                              w.{w["doc_id"]} DESC
                   ) rn
            FROM {_table(schema, wtab)} w
        ),
        withdrawal_totals AS (
            SELECT parent_doc_id,
                   SUM(NVL(withdrawal_amount, 0)) cumulative_withdrawal,
                   MAX(CASE WHEN rn = 1 THEN balance_amount END) latest_balance,
                   MAX(CASE WHEN rn = 1 THEN in_favour_of END) latest_in_favour_of,
                   MAX(CASE WHEN rn = 1 THEN withdrawal_date END) latest_withdrawal_date
            FROM withdrawal_ranked
            GROUP BY parent_doc_id
        ),
        eligible_docs AS (
            SELECT d.{d["doc_id"]} doc_id, d.{d["cust_id"]} cust_id,
                   d.{d["doc_type"]} doc_type, d.{d["authority_type"]} authority_type,
                   d.{d["deferral_date"]} deferral_date,
                   NVL(d.{d["deferred_amount"]}, 0) deferred,
                   NVL(d.{d["released_amount"]}, 0) released,
                   NVL(w.cumulative_withdrawal, 0) cumulative_withdrawal,
                   w.latest_balance, w.latest_in_favour_of,
                   w.latest_withdrawal_date
            FROM {_table(schema, dtab)} d
            LEFT JOIN withdrawal_totals w
              ON w.parent_doc_id = d.{d["doc_id"]}
            WHERE d.{d["reference_no"]} IS NOT NULL
              AND NOT EXISTS (
                SELECT 1 FROM {_table(schema, case_table)} l
                WHERE TRIM(l.{lref}) = TRIM(d.{d["reference_no"]})
              )
        ),
        consumer_balances AS (
            SELECT doc_type, authority_type, cust_id,
                   SUM(deferred) deferred,
                   SUM(released) released,
                   SUM(cumulative_withdrawal) cumulative_withdrawal,
                   SUM(deferred - cumulative_withdrawal) calculated_balance,
                   SUM(NVL(latest_balance, 0)) latest_snapshot_balance,
                   COUNT(*) document_count,
                   SUM(CASE WHEN latest_balance IS NOT NULL THEN 1 ELSE 0 END)
                     documents_with_snapshot
            FROM eligible_docs
            GROUP BY doc_type, authority_type, cust_id
        )
    """
    print("\\nLATEST WITHDRAWAL SNAPSHOT VS CUMULATIVE BALANCE")
    sql = cte + """
        SELECT doc_type, authority_type, COUNT(*) consumers,
               SUM(deferred) deferred,
               SUM(released) released,
               SUM(cumulative_withdrawal) cumulative_withdrawal,
               SUM(calculated_balance) calculated_balance,
               SUM(latest_snapshot_balance) latest_snapshot_balance,
               SUM(CASE WHEN latest_snapshot_balance > 0 THEN 1 ELSE 0 END)
                 positive_snapshot_consumers,
               SUM(CASE WHEN latest_snapshot_balance = 0 THEN 1 ELSE 0 END)
                 zero_snapshot_consumers,
               SUM(CASE WHEN latest_snapshot_balance < 0 THEN 1 ELSE 0 END)
                 negative_snapshot_consumers,
               SUM(documents_with_snapshot) documents_with_snapshot,
               SUM(document_count) documents
        FROM consumer_balances
        WHERE authority_type = 1
        GROUP BY doc_type, authority_type
        ORDER BY doc_type
    """
    for row in connection.execute(text(sql)).mappings():
        print("  " + "; ".join(f"{key}={value}" for key, value in row.items()))

    print("\\nLATEST WITHDRAWAL IN-FAVOUR-OF DISTRIBUTION (authority type 1)")
    sql = cte + """
        SELECT NVL(TO_CHAR(latest_in_favour_of), '<NULL>') in_favour_of,
               COUNT(*) latest_withdrawal_documents,
               SUM(NVL(latest_balance, 0)) latest_balance_total
        FROM (
            SELECT doc_type, authority_type, cust_id, doc_id,
                   latest_balance, latest_in_favour_of
            FROM eligible_docs
            WHERE authority_type = 1
              AND latest_withdrawal_date IS NOT NULL
        )
        GROUP BY latest_in_favour_of
        ORDER BY COUNT(*) DESC
    """
    for row in connection.execute(text(sql)).mappings():
        print("  " + "; ".join(f"{key}={value}" for key, value in row.items()))



def _consumer_release_direction_audit(connection, schema, tables, physical_columns, case_table):
    """Profile release-direction flags without assuming their business meaning."""
    dtab = tables["TBL_CIBS_DEFERMENTS"]
    wtab = tables["TBL_CIBS_DEFER_WITHDRAWALS"]
    d = {key: _quote(physical_columns[dtab][key]) for key in (
        "doc_id", "cust_id", "reference_no", "deferred_amount",
        "released_amount", "released_consumer", "doc_type",
        "authority_type", "authority_subtype", "order_status",
    )}
    w = {key: _quote(physical_columns[wtab][key]) for key in (
        "parent_doc_id", "withdrawal_amount", "balance_amount",
        "in_favour_of",
    )}
    lref = _quote(physical_columns[case_table]["referenceno"])
    eligible = f"""
        WITH eligible AS (
          SELECT d.{d["doc_id"]} doc_id, d.{d["cust_id"]} cust_id,
                 d.{d["doc_type"]} doc_type,
                 d.{d["authority_type"]} authority_type,
                 d.{d["authority_subtype"]} authority_subtype,
                 d.{d["order_status"]} order_status,
                 d.{d["released_consumer"]} released_consumer,
                 NVL(d.{d["deferred_amount"]}, 0) deferred,
                 NVL(d.{d["released_amount"]}, 0) released
          FROM {_table(schema, dtab)} d
          WHERE d.{d["reference_no"]} IS NOT NULL
            AND NOT EXISTS (
              SELECT 1 FROM {_table(schema, case_table)} l
              WHERE TRIM(l.{lref}) = TRIM(d.{d["reference_no"]})
            )
            AND d.{d["authority_type"]} = 1
        )
    """
    print("\\nRELEASE FLAGS BY DEFERMENT (authority type 1)")
    for field in ("released_consumer", "authority_subtype", "order_status"):
        sql = eligible + f"""
          SELECT doc_type, NVL(TO_CHAR({field}), '<NULL>') flag_value,
                 COUNT(*) documents, COUNT(DISTINCT cust_id) consumers,
                 SUM(deferred) deferred, SUM(released) released
          FROM eligible
          GROUP BY doc_type, {field}
          ORDER BY doc_type, {field}
        """
        print(f"  GROUPED BY {field}")
        for row in connection.execute(text(sql)).mappings():
            print("    " + "; ".join(f"{key}={value}" for key, value in row.items()))

    print("\\nWITHDRAWAL DIRECTION BY TRANSACTION (authority type 1)")
    sql = eligible + f"""
      SELECT e.doc_type,
             NVL(TO_CHAR(w.{w["in_favour_of"]}), '<NULL>') in_favour_of,
             COUNT(*) withdrawal_rows,
             COUNT(DISTINCT e.doc_id) deferment_documents,
             COUNT(DISTINCT e.cust_id) consumers,
             SUM(NVL(w.{w["withdrawal_amount"]}, 0)) withdrawal_amount,
             SUM(NVL(w.{w["balance_amount"]}, 0)) balance_amount
      FROM eligible e
      JOIN {_table(schema, wtab)} w
        ON w.{w["parent_doc_id"]} = e.doc_id
      GROUP BY e.doc_type, w.{w["in_favour_of"]}
      ORDER BY e.doc_type, w.{w["in_favour_of"]}
    """
    for row in connection.execute(text(sql)).mappings():
        print("  " + "; ".join(f"{key}={value}" for key, value in row.items()))




def _lms_reference_match_partition_audit(
    connection, schema, tables, physical_columns, case_table,
):
    """Partition deferments using pre-deduplicated LMS/customer reference sets."""
    dtab = tables["TBL_CIBS_DEFERMENTS"]
    wtab = tables["TBL_CIBS_DEFER_WITHDRAWALS"]
    ctab = tables["TBL_CUSTOMERS"]
    d = {key: _quote(physical_columns[dtab][key]) for key in (
        "doc_id", "cust_id", "reference_no", "deferred_amount",
        "released_amount", "doc_type", "authority_type",
    )}
    w_parent = _quote(physical_columns[wtab]["parent_doc_id"])
    w_amount = _quote(physical_columns[wtab]["withdrawal_amount"])
    c_id = _quote(physical_columns[ctab]["customerid"])
    c_ref = _quote(physical_columns[ctab]["referenceno"])
    l_ref = _quote(physical_columns[case_table]["referenceno"])
    sql = f"""
        WITH lms_refs AS (
            SELECT /*+ MATERIALIZE */ DISTINCT TRIM({l_ref}) reference_no
            FROM {_table(schema, case_table)}
            WHERE {l_ref} IS NOT NULL
        ),
        customer_lms_matches AS (
            SELECT /*+ MATERIALIZE */ DISTINCT c.{c_id} customer_id
            FROM {_table(schema, ctab)} c
            JOIN lms_refs l ON l.reference_no = TRIM(c.{c_ref})
            WHERE c.{c_id} IS NOT NULL
        ),
        withdrawal_totals AS (
            SELECT {w_parent} doc_id,
                   SUM(NVL({w_amount}, 0)) withdrawn
            FROM {_table(schema, wtab)}
            GROUP BY {w_parent}
        ),
        classified AS (
            SELECT d.{d["cust_id"]} customer_id,
                   d.{d["doc_type"]} doc_type,
                   d.{d["authority_type"]} authority_type,
                   NVL(d.{d["deferred_amount"]}, 0) deferred,
                   NVL(d.{d["released_amount"]}, 0) released,
                   NVL(w.withdrawn, 0) withdrawn,
                   CASE
                     WHEN lm_c.customer_id IS NOT NULL
                      AND lm_d.reference_no IS NOT NULL THEN 'MATCH_BOTH'
                     WHEN lm_d.reference_no IS NOT NULL THEN 'MATCH_CIBS_ONLY'
                     WHEN lm_c.customer_id IS NOT NULL THEN 'MATCH_CUSTOMER_ONLY'
                     ELSE 'NO_MATCH_EITHER'
                   END match_scope
            FROM {_table(schema, dtab)} d
            LEFT JOIN lms_refs lm_d
              ON lm_d.reference_no = TRIM(d.{d["reference_no"]})
            LEFT JOIN customer_lms_matches lm_c
              ON lm_c.customer_id = d.{d["cust_id"]}
            LEFT JOIN withdrawal_totals w
              ON w.doc_id = d.{d["doc_id"]}
            WHERE d.{d["cust_id"]} IS NOT NULL
        )
        SELECT match_scope, doc_type, authority_type,
               COUNT(*) documents,
               COUNT(DISTINCT customer_id) consumers,
               SUM(deferred) deferred_total,
               SUM(released) released_total,
               SUM(withdrawn) cumulative_withdrawal,
               SUM(deferred - withdrawn) calculated_outstanding
        FROM classified
        GROUP BY match_scope, doc_type, authority_type
        ORDER BY match_scope, authority_type, doc_type
    """
    print("\nEXCLUSIVE LMS REFERENCE-MATCH PARTITIONS (aggregate only)")
    for row in connection.execute(text(sql)).mappings():
        print("  " + "; ".join(f"{key}={value}" for key, value in row.items()))



def _lms_case_key_scope_audit(connection, schema, tables, physical_columns, case_table):
    """Compare safe anti-join candidates for defining CIBS records absent from LMS."""
    dtab = tables["TBL_CIBS_DEFERMENTS"]
    wtab = tables["TBL_CIBS_DEFER_WITHDRAWALS"]
    ctab = tables["TBL_CUSTOMERS"]
    d = {key: _quote(physical_columns[dtab][key]) for key in (
        "doc_id", "cust_id", "reference_no", "case_no", "case_id_no",
        "deferred_amount", "released_amount", "doc_type", "authority_type",
    )}
    w_parent = _quote(physical_columns[wtab]["parent_doc_id"])
    w_amount = _quote(physical_columns[wtab]["withdrawal_amount"])
    c_id = _quote(physical_columns[ctab]["customerid"])
    c_ref = _quote(physical_columns[ctab]["referenceno"])
    l_ref = _quote(physical_columns[case_table]["referenceno"])
    l_case_no = _quote(physical_columns[case_table]["caseno"])
    l_case_id = _quote(physical_columns[case_table]["caseid"])
    sql = f"""
        WITH lms_refs AS (
            SELECT /*+ MATERIALIZE */ DISTINCT TRIM({l_ref}) ref_key
            FROM {_table(schema, case_table)}
            WHERE {l_ref} IS NOT NULL
        ),
        lms_case_nos AS (
            SELECT /*+ MATERIALIZE */ DISTINCT
                   TRIM(TO_CHAR({l_case_no})) case_no_key
            FROM {_table(schema, case_table)}
            WHERE {l_case_no} IS NOT NULL
        ),
        lms_case_ids AS (
            SELECT /*+ MATERIALIZE */ DISTINCT
                   TRIM(TO_CHAR({l_case_id})) case_id_key
            FROM {_table(schema, case_table)}
            WHERE {l_case_id} IS NOT NULL
        ),
        customer_lms_matches AS (
            SELECT /*+ MATERIALIZE */ DISTINCT c.{c_id} customer_id
            FROM {_table(schema, ctab)} c
            JOIN lms_refs l ON l.ref_key = TRIM(c.{c_ref})
            WHERE c.{c_id} IS NOT NULL
        ),
        withdrawals AS (
            SELECT {w_parent} doc_id,
                   SUM(NVL({w_amount}, 0)) withdrawn
            FROM {_table(schema, wtab)}
            GROUP BY {w_parent}
        ),
        docs AS (
            SELECT d.{d["doc_id"]} doc_id,
                   d.{d["cust_id"]} cust_id,
                   d.{d["doc_type"]} doc_type,
                   d.{d["authority_type"]} authority_type,
                   NVL(d.{d["deferred_amount"]}, 0) deferred,
                   NVL(d.{d["released_amount"]}, 0) released,
                   NVL(w.withdrawn, 0) withdrawn,
                   CASE WHEN lr.ref_key IS NOT NULL THEN 1 ELSE 0 END ref_match,
                   CASE WHEN ln.case_no_key IS NOT NULL THEN 1 ELSE 0 END case_no_match,
                   CASE WHEN li.case_id_key IS NOT NULL THEN 1 ELSE 0 END case_id_match,
                   CASE WHEN cm.customer_id IS NOT NULL THEN 1 ELSE 0 END
                     customer_ref_match
            FROM {_table(schema, dtab)} d
            LEFT JOIN lms_refs lr
              ON lr.ref_key = TRIM(d.{d["reference_no"]})
            LEFT JOIN lms_case_nos ln
              ON ln.case_no_key = TRIM(TO_CHAR(d.{d["case_no"]}))
            LEFT JOIN lms_case_ids li
              ON li.case_id_key = TRIM(TO_CHAR(d.{d["case_id_no"]}))
            LEFT JOIN customer_lms_matches cm
              ON cm.customer_id = d.{d["cust_id"]}
            LEFT JOIN withdrawals w ON w.doc_id = d.{d["doc_id"]}
            WHERE d.{d["cust_id"]} IS NOT NULL
              AND d.{d["authority_type"]} = 1
        ),
        candidates AS (
            SELECT 'REF_NO' scope_name, x.* FROM docs x WHERE ref_match = 0
            UNION ALL
            SELECT 'CASE_NO' scope_name, x.* FROM docs x WHERE case_no_match = 0
            UNION ALL
            SELECT 'CASE_ID' scope_name, x.* FROM docs x WHERE case_id_match = 0
            UNION ALL
            SELECT 'CUSTOMER_REF' scope_name, x.* FROM docs x
             WHERE customer_ref_match = 0
            UNION ALL
            SELECT 'ANY_LMS_KEY' scope_name, x.* FROM docs x
             WHERE ref_match = 0 AND case_no_match = 0
               AND case_id_match = 0 AND customer_ref_match = 0
        )
        SELECT scope_name, doc_type,
               COUNT(*) documents,
               COUNT(DISTINCT cust_id) consumers,
               SUM(deferred) deferred,
               SUM(released) released,
               SUM(withdrawn) withdrawn,
               SUM(deferred - withdrawn) withdrawal_outstanding
        FROM candidates
        GROUP BY scope_name, doc_type
        ORDER BY scope_name, doc_type
    """
    print("\nLMS CASE-KEY SCOPE COMPARISON (aggregate only)")
    for row in connection.execute(text(sql)).mappings():
        print("  " + "; ".join(f"{key}={value}" for key, value in row.items()))



def _latest_consumer_scope_audit(connection, schema, tables, physical_columns, case_table):
    """Compare latest-per-consumer populations before/after LMS reference exclusion."""
    dtab = tables["TBL_CIBS_DEFERMENTS"]
    wtab = tables["TBL_CIBS_DEFER_WITHDRAWALS"]
    d = {key: _quote(physical_columns[dtab][key]) for key in (
        "doc_id", "cust_id", "reference_no", "deferred_amount",
        "released_amount", "deferral_date", "doc_type", "authority_type",
    )}
    w_parent = _quote(physical_columns[wtab]["parent_doc_id"])
    w_amount = _quote(physical_columns[wtab]["withdrawal_amount"])
    lref = _quote(physical_columns[case_table]["referenceno"])
    sql = f"""
        WITH withdrawal_totals AS (
            SELECT {w_parent} doc_id,
                   SUM(NVL({w_amount}, 0)) withdrawn
            FROM {_table(schema, wtab)}
            GROUP BY {w_parent}
        ),
        all_deferments AS (
            SELECT d.{d["doc_id"]} doc_id, d.{d["cust_id"]} cust_id,
                   d.{d["reference_no"]} reference_no,
                   d.{d["doc_type"]} doc_type,
                   d.{d["authority_type"]} authority_type,
                   d.{d["deferral_date"]} deferral_date,
                   NVL(d.{d["deferred_amount"]}, 0) deferred,
                   NVL(d.{d["released_amount"]}, 0) released,
                   NVL(w.withdrawn, 0) withdrawn
            FROM {_table(schema, dtab)} d
            LEFT JOIN withdrawal_totals w
              ON w.doc_id = d.{d["doc_id"]}
            WHERE d.{d["cust_id"]} IS NOT NULL
              AND d.{d["reference_no"]} IS NOT NULL
        ),
        no_lms_deferments AS (
            SELECT a.*
            FROM all_deferments a
            WHERE NOT EXISTS (
                SELECT 1 FROM {_table(schema, case_table)} l
                WHERE TRIM(l.{lref}) = TRIM(a.reference_no)
            )
        ),
        latest_no_lms_ranked AS (
            SELECT n.*,
                   ROW_NUMBER() OVER (
                     PARTITION BY n.cust_id
                     ORDER BY n.deferral_date DESC NULLS LAST, n.doc_id DESC
                   ) rn
            FROM no_lms_deferments n
        ),
        latest_global_ranked AS (
            SELECT a.*,
                   ROW_NUMBER() OVER (
                     PARTITION BY a.cust_id
                     ORDER BY a.deferral_date DESC NULLS LAST, a.doc_id DESC
                   ) rn
            FROM all_deferments a
        ),
        candidates AS (
            SELECT 'LATEST_WITHIN_NO_LMS' scope_name, n.*
            FROM latest_no_lms_ranked n
            WHERE n.rn = 1
            UNION ALL
            SELECT 'LATEST_GLOBAL_THEN_NO_LMS' scope_name, g.*
            FROM latest_global_ranked g
            WHERE g.rn = 1
              AND NOT EXISTS (
                SELECT 1 FROM {_table(schema, case_table)} l
                WHERE TRIM(l.{lref}) = TRIM(g.reference_no)
              )
        )
        SELECT scope_name, doc_type, authority_type,
               COUNT(*) consumers,
               SUM(deferred) deferred_total,
               SUM(released) released_total,
               SUM(withdrawn) cumulative_withdrawal,
               SUM(deferred - withdrawn) calculated_outstanding,
               SUM(CASE WHEN deferred - withdrawn > 0 THEN 1 ELSE 0 END)
                 positive_outstanding_consumers,
               SUM(CASE WHEN deferred - withdrawn = 0 THEN 1 ELSE 0 END)
                 zero_outstanding_consumers,
               SUM(CASE WHEN deferred - withdrawn < 0 THEN 1 ELSE 0 END)
                 negative_outstanding_consumers
        FROM candidates
        GROUP BY scope_name, doc_type, authority_type
        ORDER BY scope_name, authority_type, doc_type
    """
    print("\\nLATEST DEFERMENT PER CONSUMER (two scope-order candidates)")
    for row in connection.execute(text(sql)).mappings():
        print("  " + "; ".join(f"{key}={value}" for key, value in row.items()))


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle before running this validator.")
        return 2
    schema = (settings.oracle_schema or "").strip()
    if not schema or not schema.replace("_", "").isalnum():
        print("ERROR: ORACLE_SCHEMA must be configured to a safe schema name.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import (
        enable_read_only_transactions,
        inspect_oracle_schema,
    )

    aggregate_parity_ok = False
    try:
        enable_read_only_transactions(engine)
        with engine.connect() as connection:
            # Oracle's SQLAlchemy dialect may normalize unquoted identifiers to
            # lowercase. Resolve the exact dictionary spelling before quoting
            # names; quoted lowercase identifiers otherwise raise ORA-00942.
            dictionary_rows = connection.execute(
                text(
                    "SELECT table_name FROM all_tables "
                    "WHERE owner = :owner"
                ),
                {"owner": schema.upper()},
            ).scalars()
            available = tuple(dictionary_rows)
            column_rows = connection.execute(
                text(
                    "SELECT table_name, column_name FROM all_tab_columns "
                    "WHERE owner = :owner"
                ),
                {"owner": schema.upper()},
            ).all()
        # Oracle can contain both an unquoted CASES table and a distinct
        # quoted mixed-case "Cases" table. Do not case-fold table names here:
        # doing so merges their column dictionaries and can quote the wrong
        # physical column identifier for one of the tables.
        physical_columns = {}
        for table_name, column_name in column_rows:
            physical_columns.setdefault(table_name, {})[
                column_name.casefold()
            ] = column_name

        by_folded = {name.casefold(): name for name in available}
        tables = {name: by_folded.get(name.casefold()) for name in TABLES}
        case_tables = sorted(
            name for name in available if name.casefold() == "cases"
        )
        selected = tuple(dict.fromkeys(
            [name for name in tables.values() if name] + case_tables
        ))
        metadata = inspect_oracle_schema(engine, schema=schema, table_names=selected)
        metadata_by_folded = {
            item.name.casefold(): item for item in metadata
        }
        columns = {
            item.name.casefold(): {
                column.name.casefold(): column for column in item.columns
            }
            for item in metadata
        }

        with engine.connect() as connection:
            print("LESCO LMS Reconcile Cases / CIBS source audit")
            print(f"Schema: {schema}")
            print("Read-only; aggregate counts only; no customer/case/order/user values printed.")

            print("\nTABLES, KEYS AND RELEVANT COLUMNS")
            for logical, actual in tables.items():
                print(f"\n{logical}: {actual or 'NOT FOUND'}")
                if not actual:
                    continue
                table_ref = _table(schema, actual)
                print(f"  rows: {connection.execute(text(f'SELECT COUNT(*) FROM {table_ref}')).scalar_one()}")
                info = metadata_by_folded.get(actual.casefold())
                if info is None:
                    raise RuntimeError(f"Metadata unavailable for table {actual}.")
                print(f"  primary_key: {', '.join(info.primary_key) or '(none)'}")
                # Print the complete dictionary column inventory. The report
                # population cannot be inferred safely from only the fields
                # already suspected; status/type/validity columns may matter.
                for column in info.columns:
                    print(f"  {column.name}: {column.data_type}")

            for actual in case_tables:
                table_ref = _table(schema, actual)
                print(f"\n{actual}: rows={connection.execute(text(f'SELECT COUNT(*) FROM {table_ref}')).scalar_one()}")
                info = metadata_by_folded.get(actual.casefold())
                if info is None:
                    raise RuntimeError(f"Metadata unavailable for table {actual}.")
                print(f"  primary_key: {', '.join(info.primary_key) or '(none)'}")
                for field in ("CaseId", "CaseNo", "ReferenceNo", "SubdivisionCode"):
                    column = columns[actual.casefold()].get(field.casefold())
                    if column is not None:
                        print(f"  {column.name}: {column.data_type}")

            candidates = [
                ("withdrawals.parent_doc_id -> deferments.doc_id",
                 "TBL_CIBS_DEFER_WITHDRAWALS", "parent_doc_id",
                 "TBL_CIBS_DEFERMENTS", "doc_id"),
            ]
            for case_table in case_tables:
                candidates.extend([
                    (f"deferments.case_no -> {case_table}.CaseNo",
                     "TBL_CIBS_DEFERMENTS", "case_no", case_table, "CaseNo"),
                    (f"deferments.case_id_no -> {case_table}.CaseId",
                     "TBL_CIBS_DEFERMENTS", "case_id_no", case_table, "CaseId"),
                    (f"{case_table}.ReferenceNo -> TBL_CUSTOMERS.ReferenceNo",
                     case_table, "ReferenceNo", "TBL_CUSTOMERS", "referenceno"),
                ])

            print("\nCANDIDATE CASE / DOCUMENT RELATIONSHIPS")
            for label, source_name, source_field, target_name, target_field in candidates:
                source_table = tables.get(source_name, source_name)
                target_table = tables.get(target_name, target_name)
                if not source_table or not target_table:
                    print(f"\n{label}: SKIPPED (table not found)")
                    continue
                source_column = columns.get(source_table.casefold(), {}).get(source_field.casefold())
                target_column = columns.get(target_table.casefold(), {}).get(target_field.casefold())
                if source_column is None or target_column is None:
                    print(f"\n{label}: SKIPPED (candidate column not found)")
                    continue
                metrics = _relationship_metrics(
                    connection, schema, source_table, source_column,
                    target_table, target_column, physical_columns,
                )
                print(f"\n{label}")
                for key, value in metrics.items():
                    print(f"  {key}: {value}")
                print(
                    "  no_fanout_for_matched_source_rows: "
                    f"{metrics['matched_source_rows'] == metrics['joined_rows']}"
                )

            print("\nDISTINCT CIBS CONSUMER SCOPE (aggregate counts only)")
            consumer_metrics = _consumer_scope_metrics(
                connection, schema, tables, physical_columns
            )
            for key, value in consumer_metrics.items():
                print(f"  {key}: {value:,}")

            _cibs_category_profiles(
                connection, schema, tables, physical_columns
            )

            case_table_for_report = next(
                (name for name in case_tables if name == "Cases"), None
            )
            if case_table_for_report:
                print("\nREFERENCE_NO-LEVEL RECONCILIATION CANDIDATE")
                reference_metrics = _reference_no_scope_metrics(
                    connection, schema, tables, physical_columns,
                    case_table_for_report,
                )
                for key, value in reference_metrics.items():
                    print(f"  {key}: {value}")
                _targeted_report_scope_metrics(
                    connection, schema, tables, physical_columns,
                    case_table_for_report,
                )
                _report_scope_crosscheck(
                    connection, schema, tables, physical_columns,
                    case_table_for_report,
                )
                _authority_doc_type_matrix(
                    connection, schema, tables, physical_columns,
                    case_table_for_report,
                )
                _latest_event_balance_audit(
                    connection, schema, tables, physical_columns,
                    case_table_for_report,
                )
                _consumer_release_direction_audit(
                    connection, schema, tables, physical_columns,
                    case_table_for_report,
                )
                _latest_consumer_scope_audit(
                    connection, schema, tables, physical_columns,
                    case_table_for_report,
                )
                _lms_case_key_scope_audit(
                    connection, schema, tables, physical_columns,
                    case_table_for_report,
                )
                _lms_reference_match_partition_audit(
                    connection, schema, tables, physical_columns,
                    case_table_for_report,
                )

                from app.data_access.reconcile_cibs import (
                    build_reconcile_aggregate_sql,
                )

                print("\nCURRENT RECONCILE CASES QUERY AGGREGATE")
                aggregate = connection.execute(
                    build_reconcile_aggregate_sql(),
                    {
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
                    },
                ).mappings().one()
                expected = {
                    "consumer_count": 1_735_204,
                    "deferred_total": decimal.Decimal("145955660682.10"),
                    "outstanding_total": decimal.Decimal("6381501612.71"),
                }
                for field, expected_value in expected.items():
                    actual_value = aggregate[field]
                    if field == "consumer_count":
                        delta = int(actual_value or 0) - expected_value
                    else:
                        delta = decimal.Decimal(str(actual_value or 0)) - expected_value
                    print(
                        f"  {field}: actual={actual_value}; "
                        f"UI snapshot={expected_value}; delta={delta}"
                    )
                aggregate_parity_ok = (
                    int(aggregate["consumer_count"] or 0)
                    == expected["consumer_count"]
                    and decimal.Decimal(str(aggregate["deferred_total"] or 0))
                    == expected["deferred_total"]
                    and decimal.Decimal(str(aggregate["outstanding_total"] or 0))
                    == expected["outstanding_total"]
                )
                print(
                    "  UI aggregate parity: "
                    + ("PASS" if aggregate_parity_ok else "REVIEW REQUIRED")
                )
                print("\nDEFERMENTS NOT IN LMS REPORT CANDIDATE (aggregate only)")
                report_metrics = _deferments_not_in_lms_metrics(
                    connection, schema, tables, physical_columns,
                    case_table_for_report,
                )
                for key, value in report_metrics.items():
                    print(f"  {key}: {value}")

            print("\nFIELD NULL / AMOUNT / DATE PROFILE")
            for logical, actual in tables.items():
                if not actual:
                    continue
                profile = _table_profile(
                    connection, schema, actual, columns[actual.casefold()],
                    physical_columns,
                )
                for field, metrics in profile.items():
                    print(f"\n{actual}.{field}")
                    for key, value in metrics.items():
                        print(f"  {key}: {value}")

            print("\nPREVIOUSLY VALIDATED RELATIONSHIPS (from existing audit)")
            print("  deferments.cust_id -> customers.customerid: 3,897,209 / 3,897,209")
            print("  withdrawals.cust_id -> customers.customerid: 6,005,149 / 6,005,149")
            print("  deferments.ro_user_id -> CIBS_USERS.user_id: 3,897,209 / 3,897,209")
            print("  withdrawals.user_id -> CIBS_USERS.user_id: 6,005,149 / 6,005,149")
            print("  deferments.ou_id -> CIBS_USERS.user_id: 0 / 3,897,209 (not a valid user join)")

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Reconcile CIBS source audit failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("\nAudit complete. Candidate matches do not approve report semantics by themselves.")
    print("Read-only transaction guard was enabled; no writes were attempted.")
    if not aggregate_parity_ok:
        print(
            "FAILED: Reconcile Cases aggregate did not match the captured LMS-Test-DB "
            "UI snapshot, or the exact Cases table was unavailable."
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
