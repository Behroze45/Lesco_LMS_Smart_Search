"""Read-only SQLAlchemy Core adapter for the reviewed LMS Oracle schema.

Only explicitly mapped columns are queryable. Do not add mappings until the
source column, business meaning, sensitivity, and allowed operations are reviewed.
"""

from datetime import date
from typing import Any

from sqlalchemy import MetaData, Table, and_, or_, select

from app.core.config import settings
from app.database.connection import engine
from app.schema_registry.registry import SCHEMA_REGISTRY
from app.search.schemas import SearchPlan, SearchResultTable

# Logical search fields -> exact, reviewed Oracle identifiers.
# Sensitive fields (CNIC, NTN, contact details) are intentionally excluded.
_ORACLE_TABLES = {
    "case": "Cases",
    "advocate": "AdvocateInformation",
}
_ORACLE_COLUMNS = {
    ("case", "case_number"): "CaseNo",
    ("case", "title"): "CaseName",
    ("case", "filing_date"): "InstitutionDate",
    ("advocate", "name"): "AdvocateName",
}
_PRIMARY_KEYS = {"case": "CaseId", "advocate": "AdvocateId"}
_CASE_ADVOCATE_KEYS = ("AdvocateId", "AdvocateId")


class OracleSchemaError(RuntimeError):
    """Raised when the live Oracle schema differs from reviewed mappings."""


class OracleDataAccess:
    """Execute validated LMS plans using read-only Oracle SELECT statements."""

    def __init__(self, oracle_engine=engine) -> None:
        if oracle_engine.dialect.name != "oracle":
            raise ValueError("OracleDataAccess requires an Oracle engine.")
        self._engine = oracle_engine
        self._metadata = MetaData()
        self._tables: dict[str, Table] = {}

    def _table(self, entity: str) -> Table:
        if entity not in _ORACLE_TABLES:
            raise ValueError(f"Oracle search does not support entity: {entity}")
        if entity not in self._tables:
            table = Table(
                _ORACLE_TABLES[entity],
                self._metadata,
                schema=settings.oracle_schema,
                autoload_with=self._engine,
            )
            required = {_PRIMARY_KEYS[entity]}
            required.update(
                column_name
                for (mapped_entity, _), column_name in _ORACLE_COLUMNS.items()
                if mapped_entity == entity
            )
            missing = required.difference(table.c.keys())
            if missing:
                raise OracleSchemaError(
                    f"Reviewed Oracle mapping for {entity} is missing columns: "
                    + ", ".join(sorted(missing))
                )
            self._tables[entity] = table
        return self._tables[entity]

    def _column(self, entity: str, field: str):
        try:
            oracle_name = _ORACLE_COLUMNS[(entity, field)]
        except KeyError:
            raise ValueError(
                f"Field is not approved for Oracle search: {entity}.{field}"
            ) from None
        table = self._table(entity)
        if oracle_name not in table.c:
            raise OracleSchemaError(
                f"Reviewed Oracle column is unavailable: {entity}.{field}"
            )
        return table.c[oracle_name]

    @staticmethod
    def _filter_expression(condition):
        column = OracleDataAccess._column_for_condition(condition)
        operator = condition.operator
        value = condition.value

        if operator in {"is_null", "is_empty"}:
            return column.is_(None)
        if operator in {"is_not_null", "is_not_empty"}:
            return column.is_not(None)
        if operator == "in":
            return column.in_(value)
        if operator == "equals":
            return column == value
        if operator == "not_equals":
            return column != value
        if operator in {"contains", "starts_with"}:
            escaped = value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
            pattern = f"%{escaped}%" if operator == "contains" else f"{escaped}%"
            return column.ilike(pattern, escape="!")
        if operator == "greater_than":
            return column > value
        if operator == "less_than":
            return column < value
        if operator == "greater_or_equal":
            return column >= value
        if operator == "less_or_equal":
            return column <= value
        raise ValueError(f"Unsupported filter operator: {operator}")

    def _column_for_condition(self, condition):
        column = self._column(condition.entity, condition.field)
        if condition.field == "filing_date":
            value = condition.value
            if isinstance(value, list):
                condition.value = [date.fromisoformat(item) for item in value]
            elif isinstance(value, str):
                condition.value = date.fromisoformat(value)
        return column

    def _build_table_query(self, plan, table_plan):
        base_entity = table_plan.base_entity
        if base_entity not in _ORACLE_TABLES:
            raise ValueError(f"Oracle search does not support entity: {base_entity}")

        required_entities = {item.entity for item in table_plan.columns}
        required_entities.update(
            item.entity for item in [*table_plan.filters, *table_plan.any_of]
        )
        required_entities.update(item.entity for item in table_plan.sort_by)
        if not required_entities.issubset(_ORACLE_TABLES):
            raise ValueError("Search plan contains an entity not mapped to Oracle.")

        base = self._table(base_entity)
        from_clause = base
        if required_entities - {base_entity}:
            case = self._table("case")
            advocate = self._table("advocate")
            case_key, advocate_key = _CASE_ADVOCATE_KEYS
            if base_entity == "case":
                from_clause = base.outerjoin(
                    advocate, case.c[case_key] == advocate.c[advocate_key]
                )
            else:
                from_clause = base.join(
                    case, advocate.c[advocate_key] == case.c[case_key]
                )

        selected = [self._column(item.entity, item.field) for item in table_plan.columns]
        statement = select(base.c[_PRIMARY_KEYS[base_entity]], *selected).select_from(
            from_clause
        )

        predicates = [
            self._filter_expression(item) for item in table_plan.filters
        ]
        if table_plan.any_of:
            predicates.append(or_(*[
                self._filter_expression(item) for item in table_plan.any_of
            ]))
        if predicates:
            statement = statement.where(and_(*predicates))

        for sort in table_plan.sort_by:
            column = self._column(sort.entity, sort.field)
            statement = statement.order_by(
                column.desc() if sort.direction == "desc" else column.asc()
            )

        statement = statement.distinct().limit(
            min(table_plan.limit, settings.query_max_limit)
        )
        return statement

    def execute_search(self, plan: SearchPlan) -> list[dict[str, Any]]:
        """Run only bounded SELECT statements inside read-only transactions."""
        results = []
        with self._engine.connect() as connection:
            for table_plan in plan.result_tables:
                statement = self._build_table_query(plan, table_plan)
                rows = connection.execute(statement).all()
                headers = [
                    SCHEMA_REGISTRY.get_field(item.entity, item.field).label
                    for item in table_plan.columns
                ]
                # Qualify duplicate labels without changing the logical field order.
                for index, item in enumerate(table_plan.columns):
                    if sum(
                        other.field == item.field
                        for other in table_plan.columns
                    ) > 1:
                        headers[index] = (
                            f"{item.entity.title()} {headers[index]}"
                        )
                formatted_rows = []
                for row in rows:
                    formatted_rows.append({
                        header: (
                            value.isoformat()
                            if hasattr(value, "isoformat")
                            else "" if value is None else str(value)
                        )
                        for header, value in zip(headers, row[1:])
                    })
                results.append({
                    "title": table_plan.title,
                    "table": SearchResultTable(
                        columns=headers,
                        rows=formatted_rows,
                    ),
                })
        return results
