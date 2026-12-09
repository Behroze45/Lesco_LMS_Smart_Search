"""Run bounded, read-only Oracle SELECT smoke tests for reviewed LMS entities.

The command returns only row counts and never prints or persists business data.
It exercises allowlisted fields, sorting, NULL predicates, LIMIT and OFFSET.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before running "
            "the Oracle read-only smoke test."
        )
        return 2

    from app.core.config import settings as runtime_settings
    from app.data_access.oracle_adapter import (
        OracleFilter,
        OracleQuery,
        OracleReadOnlyDataAccess,
        OracleSort,
    )
    from app.database.connection import engine
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    adapter = OracleReadOnlyDataAccess(
        engine,
        registry=ORACLE_SCHEMA_REGISTRY,
        schema=runtime_settings.oracle_schema,
    )
    print("LESCO LMS Oracle read-only SELECT smoke test")
    print("Each query is limited to one row; only row counts are displayed.")

    checks = 0
    try:
        for entity_name, entity in ORACLE_SCHEMA_REGISTRY.entities.items():
            safe_fields = [
                field_name
                for field_name, field in entity.fields.items()
                if field.displayable and field.filterable and field.sortable
            ]
            if not safe_fields:
                raise ValueError(
                    f"No reviewed display/filter/sort field for {entity_name}."
                )

            field_name = safe_fields[0]
            for label, operator, offset in (
                ("not-null first page", "is_not_null", 0),
                ("not-null second page", "is_not_null", 1),
                ("null predicate", "is_null", 0),
            ):
                request = OracleQuery(
                    entity=entity_name,
                    columns=(field_name,),
                    filters=(OracleFilter(field_name, operator),),
                    sort_by=(OracleSort(field_name, "asc"),),
                    limit=1,
                    offset=offset,
                    title="Oracle Read-only Smoke Test",
                )
                result = adapter.execute_search(request)
                row_count = len(result[0]["table"].rows)
                print(
                    f"  PASS  {entity_name}: {label}; "
                    f"rows returned={row_count}"
                )
                checks += 1
    except (SQLAlchemyError, ValueError, TypeError) as error:
        print(
            "FAILED: Oracle read-only query validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print(f"PASS: {checks} bounded SELECT checks completed.")
    print("Read-only transaction guard was enabled; no writes were attempted.")
    print("Business values were not printed or stored.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
