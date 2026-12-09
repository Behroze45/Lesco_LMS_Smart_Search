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

    from app.data_access.oracle_adapter import (
        OracleFilter,
        OracleQuery,
        OracleReadOnlyDataAccess,
        OracleSort,
    )
    from app.data_access.sqlalchemy_adapter import SQLAlchemyDataAccess
    from app.database.connection import engine
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY
    from app.search.schemas import (
        FieldReference,
        FilterCondition,
        ResultTablePlan,
        SearchPlan,
    )

    checks = 0
    try:
        adapter = OracleReadOnlyDataAccess(
            engine,
            registry=ORACLE_SCHEMA_REGISTRY,
            schema=settings.oracle_schema,
        )
        runtime_data_access = SQLAlchemyDataAccess()
        print("LESCO LMS Oracle read-only SELECT smoke test")
        print("Each query is limited to one row; only row counts are displayed.")
        print("Includes direct adapter and configured SearchPlan runtime checks.")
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

            # Exercise the same SearchPlan -> configured adapter path used by
            # the CLI and Streamlit UI, still with one bounded row only.
            plan = SearchPlan(
                operation="search",
                result_tables=[
                    ResultTablePlan(
                        title=f"{entity_name} runtime smoke test",
                        base_entity=entity_name,
                        columns=[FieldReference(entity=entity_name, field=field_name)],
                        filters=[
                            FilterCondition(
                                entity=entity_name,
                                field=field_name,
                                operator="is_not_null",
                                value=None,
                            )
                        ],
                        limit=1,
                    )
                ],
                explanation="Bounded Oracle runtime smoke test.",
            )
            runtime_result = runtime_data_access.execute_search(plan)
            runtime_rows = len(runtime_result[0]["table"].rows)
            print(
                f"  PASS  {entity_name}: configured SearchPlan runtime; "
                f"rows returned={runtime_rows}"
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
