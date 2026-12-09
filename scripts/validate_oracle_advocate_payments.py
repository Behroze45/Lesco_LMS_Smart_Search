"""Validate AdvocatePayments keys, references and fee arithmetic read-only.

Only aggregate counts are printed. No payment values, advocate/case details,
or other business rows are selected for display or persisted.
"""

from sqlalchemy import MetaData, Table, and_, case, func, or_, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings


PAYMENT_TABLE = "AdvocatePayments"
ADVOCATE_TABLE = "AdvocateInformation"
CASE_TABLE = "Cases"
REQUIRED_COLUMNS = (
    "PaymentId",
    "AdvocateId",
    "CaseId",
    "Amount",
    "TotalFee",
    "AdvanceFee",
    "RemainingFee",
)


def _count(connection, statement) -> int:
    return int(connection.execute(statement).scalar_one() or 0)


def _count_where(table: Table, condition) -> int:
    return select(func.count()).select_from(table).where(condition)


def _duplicate_key_metrics(connection, table: Table, key_column: str) -> tuple[int, int]:
    duplicate_groups = (
        select(
            table.c[key_column].label("duplicate_key"),
            (func.count() - 1).label("duplicate_excess"),
        )
        .where(table.c[key_column].is_not(None))
        .group_by(table.c[key_column])
        .having(func.count() > 1)
        .subquery()
    )
    groups = _count(
        connection, select(func.count()).select_from(duplicate_groups)
    )
    excess = _count(
        connection,
        select(func.coalesce(func.sum(duplicate_groups.c.duplicate_excess), 0)),
    )
    return groups, excess


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this validation."
        )
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions
    from sqlalchemy import inspect

    try:
        inspector = inspect(engine)
        available = set(inspector.get_table_names(schema=settings.oracle_schema))
        required_tables = {PAYMENT_TABLE, ADVOCATE_TABLE, CASE_TABLE}
        missing_tables = sorted(required_tables - available)
        if missing_tables:
            print("FAILED: Required Oracle table(s) are missing:")
            for name in missing_tables:
                print(f"  - {name}")
            return 1

        payment_columns = {
            column["name"]
            for column in inspector.get_columns(
                PAYMENT_TABLE, schema=settings.oracle_schema
            )
        }
        missing_columns = sorted(set(REQUIRED_COLUMNS) - payment_columns)
        if missing_columns:
            print("FAILED: AdvocatePayments required column(s) are missing:")
            for name in missing_columns:
                print(f"  - {name}")
            return 1

        primary_key = tuple(
            inspector.get_pk_constraint(
                PAYMENT_TABLE, schema=settings.oracle_schema
            ).get("constrained_columns")
            or ()
        )
        if primary_key != ("PaymentId",):
            print(
                "REVIEW REQUIRED: AdvocatePayments declared primary key "
                f"is {primary_key or '(none)'}, expected ('PaymentId',)."
            )
            return 1

        enable_read_only_transactions(engine)
        metadata = MetaData()
        with engine.connect() as connection, connection.begin():
            payments = Table(
                PAYMENT_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )
            advocates = Table(
                ADVOCATE_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )
            cases = Table(
                CASE_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )

            payment_count = _count(
                connection, select(func.count()).select_from(payments)
            )
            null_payment_ids = _count(
                connection, _count_where(payments, payments.c.PaymentId.is_(None))
            )
            duplicate_groups, duplicate_excess = _duplicate_key_metrics(
                connection, payments, "PaymentId"
            )

            advocate_non_null = _count(
                connection,
                _count_where(payments, payments.c.AdvocateId.is_not(None)),
            )
            advocate_matched = _count(
                connection,
                select(func.count())
                .select_from(
                    payments.join(
                        advocates,
                        payments.c.AdvocateId == advocates.c.AdvocateId,
                    )
                ),
            )
            case_non_null = _count(
                connection,
                _count_where(payments, payments.c.CaseId.is_not(None)),
            )
            case_matched = _count(
                connection,
                select(func.count())
                .select_from(
                    payments.join(cases, payments.c.CaseId == cases.c.CaseId)
                ),
            )

            fee_columns = (
                payments.c.TotalFee,
                payments.c.AdvanceFee,
                payments.c.RemainingFee,
            )
            any_fee_null = or_(*(column.is_(None) for column in fee_columns))
            any_fee_negative = or_(*(column < 0 for column in fee_columns))
            complete_fee_values = and_(*(column.is_not(None) for column in fee_columns))
            fee_inconsistent = and_(
                complete_fee_values,
                func.abs(
                    payments.c.RemainingFee
                    - (payments.c.TotalFee - payments.c.AdvanceFee)
                ) > 0.01,
            )
            missing_fee_components = _count(
                connection, _count_where(payments, any_fee_null)
            )
            negative_fee_components = _count(
                connection, _count_where(payments, any_fee_negative)
            )
            arithmetic_mismatches = _count(
                connection, _count_where(payments, fee_inconsistent)
            )

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: AdvocatePayments read-only validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    advocate_orphans = advocate_non_null - advocate_matched
    case_orphans = case_non_null - case_matched

    print("LESCO LMS AdvocatePayments read-only validation")
    print("Aggregate checks only; no payment or personal values displayed.")
    print(f"Payment rows: {payment_count}")
    print(f"PaymentId NULL rows: {null_payment_ids}")
    print(f"PaymentId duplicate groups: {duplicate_groups}")
    print(f"PaymentId duplicate excess rows: {duplicate_excess}")
    print(
        "AdvocateId: "
        f"non-null={advocate_non_null}, matched={advocate_matched}, "
        f"unmatched={advocate_orphans}"
    )
    print(
        "CaseId: "
        f"non-null={case_non_null}, matched={case_matched}, "
        f"unmatched={case_orphans}"
    )
    print(f"Rows with any NULL fee component: {missing_fee_components}")
    print(f"Rows with any negative fee component: {negative_fee_components}")
    print(
        "Rows where RemainingFee differs from TotalFee - AdvanceFee "
        f"(tolerance 0.01): {arithmetic_mismatches}"
    )
    print("Read-only transaction guard was enabled; no writes were attempted.")
    print(
        "These results are validation evidence only; they do not enable "
        "AdvocatePayments search or joins."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
