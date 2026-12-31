from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import Column, Date, MetaData, Numeric, String, Table, select
from sqlalchemy.dialects import oracle

from app.data_access.oracle_adapter import (
    OracleFieldReference,
    OracleFilter,
    OracleQuery,
    OracleReadOnlyDataAccess,
    OracleSort,
    _result_column_label,
)
from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY
from app.schema_registry.registry import RelationshipDefinition, SchemaRegistry


def _adapter(registry=ORACLE_SCHEMA_REGISTRY):
    adapter = object.__new__(OracleReadOnlyDataAccess)
    adapter._registry = registry
    return adapter




def _supported_search_base(entity_name):
    from app.schema_registry.oracle_registry import ORACLE_SEARCHABLE_ENTITIES

    if entity_name in ORACLE_SEARCHABLE_ENTITIES:
        return entity_name
    return next(
        (
            base_entity
            for base_entity in sorted(ORACLE_SEARCHABLE_ENTITIES)
            if ORACLE_SCHEMA_REGISTRY.are_related(base_entity, entity_name)
        ),
        None,
    )


def _case_table():
    metadata = MetaData()
    return Table(
        "Cases",
        metadata,
        Column("CaseNo", String(40)),
        Column("CaseName", String(200)),
        Column("InstitutionDate", Date),
        Column("Status", Numeric),
        Column("CaseId", Numeric, primary_key=True),
    )


def test_consumer_profile_query_uses_indexed_reference_number_and_exact_table_columns():
    adapter = _adapter()
    metadata = MetaData()
    customer_table = Table(
        "TBL_CUSTOMERS",
        metadata,
        Column("CUSTOMERID", Numeric, primary_key=True),
        Column("CUSTOMERNAME", String(30)),
        Column("REFERENCENO", String(76)),
    )
    statement = adapter._build_statement(
        customer_table,
        OracleQuery(
            entity="consumer",
            columns=("customer_id", "customer_name", "reference_number"),
            filters=(OracleFilter("reference_number", "equals", "01-11561-0126100"),),
        ),
    )
    compiled = statement.compile(dialect=oracle.dialect())
    sql = str(compiled)
    assert '"TBL_CUSTOMERS"."CUSTOMERID"' in sql
    assert '"TBL_CUSTOMERS"."CUSTOMERNAME"' in sql
    assert '"TBL_CUSTOMERS"."REFERENCENO"' in sql
    assert "01-11561-0126100" in compiled.params.values()


def test_all_mapped_consumer_profile_fields_accept_typed_query_filters():
    adapter = _adapter()
    fields = ORACLE_SCHEMA_REGISTRY.get_entity("consumer").fields

    for field_name, field in fields.items():
        value = 1 if field.data_type == "numeric" else "sample"
        filters = [OracleFilter(field_name, "equals", value)]
        if field_name not in {"customer_id", "reference_number"}:
            filters.append(OracleFilter("customer_id", "equals", 123))
        adapter._validate(
            OracleQuery(
                entity="consumer",
                columns=("customer_id",),
                filters=tuple(filters),
            )
        )


@pytest.mark.parametrize("value", ["20250101", "2025-W01-1", "2025-1-1"])
def test_oracle_adapter_rejects_non_canonical_date_filter_values(value):
    adapter = _adapter()
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        adapter._validate(
            OracleQuery(
                entity="case",
                columns=("case_number",),
                filters=(OracleFilter("filing_date", "equals", value),),
            )
        )


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), Decimal("NaN"), Decimal("Infinity")],
)
def test_oracle_adapter_rejects_non_finite_numeric_filter_values(value):
    adapter = _adapter()
    with pytest.raises(ValueError, match="must be finite"):
        adapter._validate(
            OracleQuery(
                entity="case",
                columns=("case_number",),
                filters=(OracleFilter("amount_54c", "equals", value),),
            )
        )


def test_every_mapped_physical_module_field_accepts_typed_query_filters():
    from app.database.oracle_lms_schema import ORACLE_ENTITIES

    adapter = _adapter()
    for entity_name, entity in ORACLE_ENTITIES.items():
        display_columns = tuple(
            name for name, field in entity.fields.items()
            if field.displayable and not field.virtual
        )
        assert display_columns, entity_name
        base_entity = _supported_search_base(entity_name)
        if base_entity is None:
            # A mapped supporting table without an approved path cannot be
            # queried from any original search screen yet.
            continue
        for field_name, field in entity.fields.items():
            if field.virtual or not field.filterable:
                continue
            value = (
                1 if field.data_type == "numeric"
                else "2025-01-01" if field.data_type == "date"
                else "sample"
            )
            filters = [
                OracleFilter(
                    field_name, "equals", value,
                    entity=entity_name if entity_name != base_entity else None,
                )
            ]
            if (
                base_entity == "consumer"
                and field_name not in {"customer_id", "reference_number"}
            ):
                filters.append(OracleFilter("customer_id", "equals", 123))
            column = (
                OracleFieldReference(entity_name, display_columns[0])
                if entity_name != base_entity else display_columns[0]
            )
            adapter._validate(
                OracleQuery(
                    entity=base_entity,
                    columns=(column,),
                    filters=tuple(filters),
                )
            )


def test_advocate_name_contact_filter_matches_name_or_contact():
    adapter = _adapter()
    metadata = MetaData()
    advocate_table = Table(
        "AdvocateInformation",
        metadata,
        Column("AdvocateId", Numeric, primary_key=True),
        Column("AdvocateName", String(200)),
        Column("ContactNo", String(40)),
    )
    query = OracleQuery(
        entity="advocate",
        columns=("name_contact",),
        filters=(OracleFilter("name_contact", "contains", "03001234567"),),
    )
    adapter._validate(query)
    statement = adapter._build_statement(advocate_table, query)
    compiled = statement.compile(dialect=oracle.dialect())
    sql = str(compiled)
    assert '"AdvocateInformation"."AdvocateName"' in sql
    assert '"AdvocateInformation"."ContactNo"' in sql
    assert " OR " in sql
    assert any(
        "%03001234567%" in value
        for value in compiled.params.values()
        if isinstance(value, str)
    )


def test_oracle_lob_values_are_read_before_display():
    class FakeLob:
        def read(self):
            return "Parties and case details"

    assert OracleReadOnlyDataAccess._format_value(FakeLob()) == (
        "Parties and case details"
    )
    assert OracleReadOnlyDataAccess._format_value(None) == ""


def test_oracle_query_resolves_normalized_reflected_column_keys():
    adapter = _adapter()
    metadata = MetaData()
    advocate_table = Table(
        "AdvocateInformation",
        metadata,
        Column("AdvocateId", Numeric, primary_key=True),
        # Reflected collection keys may be normalized independently of
        # the physical Oracle column name.
        Column("NTNNo", String(100), key="ntnno"),
    )

    statement = adapter._build_statement(
        advocate_table,
        OracleQuery(
            entity="advocate",
            columns=("ntn",),
            filters=(OracleFilter("ntn", "equals", "1234567-8"),),
        ),
    )
    compiled = statement.compile(dialect=oracle.dialect())

    assert '"AdvocateInformation"."NTNNo"' in str(compiled)
    assert "1234567-8" in compiled.params.values()


def test_oracle_column_resolves_case_normalized_reflection_name():
    adapter = _adapter()
    metadata = MetaData()
    advocate_table = Table(
        "AdvocateInformation",
        metadata,
        Column("NTNNo", String(100), key="ntnno"),
    )

    assert adapter._column(advocate_table, "NTNNo") is advocate_table.c.ntnno


def test_oracle_query_compiles_only_allowlisted_physical_columns():
    adapter = _adapter()
    statement = adapter._build_statement(
        _case_table(),
        OracleQuery(
            entity="case",
            columns=("case_number", "title"),
            filters=(OracleFilter("case_number", "contains", "W.P.%_!"),),
            sort_by=(OracleSort("filing_date", "desc"),),
            limit=25,
            offset=10,
        ),
    )

    compiled = statement.compile(dialect=oracle.dialect())
    sql = str(compiled)

    assert '"Cases"."CaseNo"' in sql
    assert '"Cases"."CaseName"' in sql
    assert '"Cases"."InstitutionDate" DESC' in sql
    assert '"Cases"."CaseId" ASC' in sql
    assert "OFFSET __[POSTCOMPILE_param_1] ROWS" in sql
    assert "FETCH FIRST __[POSTCOMPILE_param_2] ROWS ONLY" in sql
    assert 10 in compiled.params.values()
    assert 25 in compiled.params.values()
    assert "%W.P.!%!_!!%" in compiled.params.values()


def test_oracle_query_accepts_more_than_twenty_approved_case_columns():
    adapter = _adapter()
    columns = tuple(
        name
        for name, field in ORACLE_SCHEMA_REGISTRY.get_entity("case").fields.items()
        if field.displayable
    )
    assert len(columns) > 100
    # Full Case Details includes every displayable mapped field.
    adapter._validate(OracleQuery(entity="case", columns=columns))


def test_oracle_query_uses_bind_parameters_not_user_sql():
    adapter = _adapter()
    statement = adapter._build_statement(
        _case_table(),
        OracleQuery(
            entity="case",
            columns=("case_number",),
            filters=(OracleFilter("case_number", "equals", "' OR 1=1 --"),),
        ),
    )
    compiled = statement.compile(dialect=oracle.dialect())

    assert "' OR 1=1 --" not in str(compiled)
    assert "' OR 1=1 --" in compiled.params.values()


def test_oracle_query_rejects_non_displayable_or_unknown_fields():
    adapter = _adapter()

    adapter._validate(
        OracleQuery(entity="advocate", columns=("name", "office_id"))
    )

    with pytest.raises(ValueError, match="Unknown LMS field"):
        adapter._validate(OracleQuery(entity="case", columns=("password",)))


def test_oracle_query_rejects_unreviewed_entities_and_empty_or_duplicate_columns():
    adapter = _adapter()

    with pytest.raises(ValueError, match="Unsupported LMS entity"):
        adapter._validate(OracleQuery(entity="unreviewed_entity", columns=("consumer_name",)))

    with pytest.raises(ValueError, match="Select between"):
        adapter._validate(OracleQuery(entity="case", columns=()))

    with pytest.raises(ValueError, match="Offset must be"):
        adapter._validate(
            OracleQuery(entity="case", columns=("case_number",), offset=-1)
        )

    with pytest.raises(ValueError, match="Offset must be"):
        adapter._validate(
            OracleQuery(entity="case", columns=("case_number",), offset=100001)
        )

    with pytest.raises(ValueError, match="Offset must be"):
        adapter._validate(
            OracleQuery(entity="case", columns=("case_number",), offset=1.5)
        )

    with pytest.raises(ValueError, match="Duplicate selected"):
        adapter._validate(
            OracleQuery(entity="case", columns=("case_number", "case_number"))
        )


def test_oracle_query_allows_display_filter_and_sort_for_mapped_office_field():
    adapter = _adapter()

    adapter._validate(
        OracleQuery(
            entity="advocate",
            columns=("name",),
            filters=(OracleFilter("office_id", "equals", 3),),
        )
    )

    adapter._validate(
        OracleQuery(
            entity="advocate",
            columns=("name", "office_id"),
            sort_by=(OracleSort("office_id"),),
        )
    )


def test_oracle_query_validates_filter_types_and_limits():
    adapter = _adapter()

    with pytest.raises(TypeError, match="Text filters"):
        adapter._validate(
            OracleQuery(
                entity="case",
                columns=("case_number",),
                filters=(OracleFilter("case_number", "equals", 123),),
            )
        )

    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        adapter._validate(
            OracleQuery(
                entity="case",
                columns=("case_number",),
                filters=(OracleFilter("filing_date", "equals", "2026-99-99"),),
            )
        )

    with pytest.raises(ValueError, match="at most 100"):
        adapter._validate(
            OracleQuery(
                entity="case",
                columns=("case_number",),
                filters=(OracleFilter("status", "in", list(range(101))),),
            )
        )


def test_oracle_query_compiles_multiple_and_conditions_with_or_alternatives():
    adapter = _adapter()
    table = _case_table()
    request = OracleQuery(
        entity="case",
        columns=("case_number",),
        filters=(
            OracleFilter("status", "greater_or_equal", 2),
            OracleFilter("filing_date", "greater_or_equal", date(2025, 1, 1)),
            OracleFilter("filing_date", "less_or_equal", date(2025, 12, 31)),
        ),
        any_of=(
            OracleFilter("case_number", "contains", "W.P."),
            OracleFilter("title", "contains", "LESCO"),
        ),
    )

    adapter._validate(request)
    statement = adapter._build_statement(table, request)
    compiled = statement.compile(dialect=oracle.dialect())
    sql = str(compiled)

    assert sql.count(" AND ") >= 1
    assert " OR " in sql
    assert '"Cases"."InstitutionDate" >=' in sql
    assert '"Cases"."InstitutionDate" <' in sql
    assert '"Cases"."Status" >=' in sql
    assert {"%W.P.%", "%LESCO%"}.issubset(set(compiled.params.values()))


def test_oracle_null_and_empty_text_filters_compile_with_distinct_semantics():
    adapter = _adapter()
    table = _case_table()

    null_sql = str(
        select(table.c.CaseNo)
        .where(adapter._filter_expression(
            table.c.CaseNo, "text", OracleFilter("case_number", "is_null", None)
        ))
        .compile(dialect=oracle.dialect())
    )
    not_null_sql = str(
        select(table.c.CaseNo)
        .where(adapter._filter_expression(
            table.c.CaseNo, "text", OracleFilter("case_number", "is_not_null", None)
        ))
        .compile(dialect=oracle.dialect())
    )
    empty_sql = str(
        select(table.c.CaseNo)
        .where(adapter._filter_expression(
            table.c.CaseNo, "text", OracleFilter("case_number", "is_empty", None)
        ))
        .compile(dialect=oracle.dialect())
    )
    not_empty_sql = str(
        select(table.c.CaseNo)
        .where(adapter._filter_expression(
            table.c.CaseNo, "text", OracleFilter("case_number", "is_not_empty", None)
        ))
        .compile(dialect=oracle.dialect())
    )

    assert "IS NULL" in null_sql
    assert "IS NOT NULL" in not_null_sql
    assert " OR " in empty_sql and "IS NULL" in empty_sql
    assert " AND " in not_empty_sql and "IS NOT NULL" in not_empty_sql


def test_oracle_date_only_comparisons_cover_the_entire_calendar_day():
    adapter = _adapter()
    table = _case_table()
    target = date(2025, 12, 31)

    equals = adapter._filter_expression(
        table.c.InstitutionDate,
        "date",
        OracleFilter("filing_date", "equals", target),
    )
    upper = adapter._filter_expression(
        table.c.InstitutionDate,
        "date",
        OracleFilter("filing_date", "less_or_equal", target),
    )
    lower_exclusive = adapter._filter_expression(
        table.c.InstitutionDate,
        "date",
        OracleFilter("filing_date", "greater_than", target),
    )

    equals_sql = str(select(table.c.CaseNo).where(equals).compile(dialect=oracle.dialect()))
    upper_sql = str(select(table.c.CaseNo).where(upper).compile(dialect=oracle.dialect()))
    lower_sql = str(select(table.c.CaseNo).where(lower_exclusive).compile(dialect=oracle.dialect()))

    assert '"Cases"."InstitutionDate" >=' in equals_sql
    assert '"Cases"."InstitutionDate" <' in equals_sql
    assert '"Cases"."InstitutionDate" <' in upper_sql
    assert '"Cases"."InstitutionDate" >=' in lower_sql
    expected_next_day = datetime(2026, 1, 1, 0, 0)
    assert expected_next_day in upper.compile().params.values()
    assert expected_next_day in lower_exclusive.compile().params.values()


def test_oracle_date_in_values_match_calendar_days_not_midnight_only():
    adapter = _adapter()
    table = _case_table()
    expression = adapter._filter_expression(
        table.c.InstitutionDate,
        "date",
        OracleFilter("filing_date", "in", [date(2025, 12, 31), date(2026, 1, 2)]),
    )
    compiled = select(table.c.CaseNo).where(expression).compile(dialect=oracle.dialect())
    sql = str(compiled)

    assert sql.count(" >= ") == 2
    assert sql.count(" < ") == 2
    assert datetime(2026, 1, 1, 0, 0) in compiled.params.values()
    assert datetime(2026, 1, 3, 0, 0) in compiled.params.values()


def test_oracle_query_supports_numeric_and_date_filters():
    adapter = _adapter()

    adapter._validate(
        OracleQuery(
            entity="case",
            columns=("case_number",),
            filters=(
                OracleFilter("status", "greater_or_equal", Decimal(2)),
                OracleFilter("filing_date", "greater_than", date(2024, 1, 1)),
            ),
        )
    )


def test_oracle_query_rejects_invalid_sort_direction_and_unapproved_join_shape():
    adapter = _adapter()

    with pytest.raises(ValueError, match="Sort direction"):
        adapter._validate(
            OracleQuery(
                entity="case",
                columns=("case_number",),
                sort_by=(OracleSort("filing_date", "sideways"),),
            )
        )

    # This adapter accepts one entity and has no user-controlled join fields.
    with pytest.raises(ValueError, match="Unsupported LMS entity"):
        adapter._validate(
            OracleQuery(entity="case_advocate", columns=("case_number",))
        )


def test_search_plan_translates_to_single_entity_oracle_queries(monkeypatch):
    from types import SimpleNamespace

    adapter = _adapter()
    captured = []

    def fake_execute_search(request):
        captured.append(request)
        return [{"title": request.title, "table": SimpleNamespace(rows=[])}]

    monkeypatch.setattr(adapter, "execute_search", fake_execute_search)
    plan = SimpleNamespace(
        result_tables=[
            SimpleNamespace(
                base_entity="case",
                columns=[SimpleNamespace(entity="case", field="case_number")],
                filters=[
                    SimpleNamespace(
                        entity="case",
                        field="case_number",
                        operator="contains",
                        value="W.P.",
                    )
                ],
                any_of=[],
                sort_by=[SimpleNamespace(
                    entity="case", field="filing_date", direction="desc"
                )],
                limit=25,
                title="Matching cases",
            )
        ]
    )

    results = adapter.execute_search_plan(plan, offsets={0: 25})

    assert len(results) == 1
    assert captured[0].offset == 25
    assert captured[0].entity == "case"
    assert captured[0].columns == (
        OracleFieldReference("case", "case_number"),
    )
    assert captured[0].filters == (
        OracleFilter("case_number", "contains", "W.P."),
    )
    assert captured[0].sort_by == (OracleSort("filing_date", "desc"),)
    assert captured[0].limit == 25
    assert captured[0].title == "Matching cases"


def test_oracle_directory_fetches_all_pages_for_party_office_screen(monkeypatch):
    from types import SimpleNamespace

    adapter = _adapter()
    requests = []

    def fake_execute_search(request):
        requests.append(request)
        row_count = 500 if request.offset in {0, 500} else 17
        rows = [
            {"Party Office Name": f"Party Office {request.offset + index + 1}"}
            for index in range(row_count)
        ]
        return [{"title": request.title, "table": SimpleNamespace(rows=rows)}]

    monkeypatch.setattr(adapter, "execute_search", fake_execute_search)
    plan = SimpleNamespace(
        result_tables=[
            SimpleNamespace(
                base_entity="party_office",
                columns=[
                    SimpleNamespace(entity="party_office", field="party_office_name")
                ],
                filters=[],
                any_of=[],
                sort_by=[],
                limit=500,
                title="Party Office Directory",
            )
        ]
    )

    results = adapter.execute_search_plan(plan, offsets={0: 500})

    assert [request.offset for request in requests] == [500, 1000]
    assert [request.limit for request in requests] == [500, 500]
    assert len(results[0]["table"].rows) == 517
    assert results[0]["table"].rows[0]["Party Office Name"] == "Party Office 501"
    assert results[0]["table"].rows[-1]["Party Office Name"] == "Party Office 1017"


def test_oracle_office_lookup_is_not_treated_as_a_full_directory(monkeypatch):
    from types import SimpleNamespace

    adapter = _adapter()
    requests = []

    def fake_execute_search(request):
        requests.append(request)
        rows = [{"Office Name": f"Office {index + 1}"} for index in range(500)]
        return [{"title": request.title, "table": SimpleNamespace(rows=rows)}]

    monkeypatch.setattr(adapter, "execute_search", fake_execute_search)
    plan = SimpleNamespace(
        result_tables=[
            SimpleNamespace(
                base_entity="office",
                columns=[SimpleNamespace(entity="office", field="office_name")],
                filters=[],
                any_of=[],
                sort_by=[],
                limit=500,
                title="Office Filter Values",
            )
        ]
    )

    results = adapter.execute_search_plan(plan)

    assert [request.offset for request in requests] == [0]
    assert len(results[0]["table"].rows) == 500


def test_search_plan_rejects_unapproved_cross_entity_fields_before_query():
    from types import SimpleNamespace

    approved = ORACLE_SCHEMA_REGISTRY.get_relationship("court_clerk_designation")
    unapproved = RelationshipDefinition(
        name=approved.name,
        left_entity=approved.left_entity,
        left_column=approved.left_column,
        right_entity=approved.right_entity,
        right_column=approved.right_column,
        cardinality=approved.cardinality,
        join_type=approved.join_type,
        evidence=approved.evidence,
        approved=False,
    )
    definitions = dict(ORACLE_SCHEMA_REGISTRY.relationship_definitions)
    definitions[unapproved.name] = unapproved
    registry = SchemaRegistry(
        entities=ORACLE_SCHEMA_REGISTRY.entities,
        relationships={
            frozenset({"case", "advocate"}),
            frozenset({"case", "case_proceeding"}),
        },
        relationship_definitions=definitions,
    )
    adapter = _adapter(registry)
    plan = SimpleNamespace(
        result_tables=[
            SimpleNamespace(
                base_entity="court_clerk",
                columns=[
                    SimpleNamespace(
                        entity="court_clerk_designation",
                        field="designation_name",
                    )
                ],
                filters=[],
                any_of=[],
                sort_by=[],
                limit=10,
                title="Unapproved clerk designation join",
            )
        ]
    )

    with pytest.raises(ValueError, match="No approved join path"):
        adapter.execute_search_plan(plan)



def test_approved_case_advocate_join_compiles_with_explicit_outer_join():
    adapter = _adapter()
    metadata = MetaData()
    case_table = Table(
        "Cases",
        metadata,
        Column("CaseNo", String(40)),
        Column("AdvocateId", Numeric),
        Column("CaseId", Numeric, primary_key=True),
    )
    advocate_table = Table(
        "AdvocateInformation",
        metadata,
        Column("AdvocateId", Numeric),
        Column("AdvocateName", String(200)),
    )
    request = OracleQuery(
        entity="case",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("advocate", "name"),
        ),
        filters=(
            OracleFilter("name", "contains", "Ali", entity="advocate"),
        ),
    )

    adapter._validate(request)
    statement = adapter._build_joined_statement(
        {"case": case_table, "advocate": advocate_table}, request
    )
    compiled = statement.compile(dialect=oracle.dialect())
    sql = str(compiled)

    assert 'LEFT OUTER JOIN "AdvocateInformation"' in sql
    assert '"Cases"."AdvocateId" = "AdvocateInformation"."AdvocateId"' in sql
    assert '"AdvocateInformation"."AdvocateName"' in sql
    assert "LIKE" in sql
    assert "%Ali%" in compiled.params.values()


def test_approved_court_clerk_designation_join_compiles_with_left_outer_semantics():
    adapter = _adapter()
    metadata = MetaData()
    clerk_table = Table(
        "TBL_CourtClerk",
        metadata,
        Column("CourtClerkId", Numeric, primary_key=True),
        Column("CourtClerkName", String(200)),
        Column("DesignationId", Numeric),
    )
    designation_table = Table(
        "TBL_CourtClerkDesignation",
        metadata,
        Column("CourtClerkDesignationId", Numeric, primary_key=True),
        Column("CourtClerkDesignationName", String(200)),
    )
    request = OracleQuery(
        entity="court_clerk",
        columns=(
            OracleFieldReference("court_clerk", "clerk_name"),
            OracleFieldReference(
                "court_clerk_designation", "designation_name"
            ),
        ),
        filters=(
            OracleFilter(
                "designation_name",
                "contains",
                "Senior",
                entity="court_clerk_designation",
            ),
        ),
    )

    adapter._validate(request)
    statement = adapter._build_joined_statement(
        {
            "court_clerk": clerk_table,
            "court_clerk_designation": designation_table,
        },
        request,
    )
    compiled = statement.compile(dialect=oracle.dialect())
    sql = str(compiled)

    assert 'LEFT OUTER JOIN "TBL_CourtClerkDesignation"' in sql
    assert (
        '"TBL_CourtClerk"."DesignationId" = '
        '"TBL_CourtClerkDesignation"."CourtClerkDesignationId"'
    ) in sql
    assert '"TBL_CourtClerkDesignation"."CourtClerkDesignationName"' in sql
    assert "LIKE" in sql
    assert "%Senior%" in compiled.params.values()


def test_joined_oracle_search_rejects_unapproved_relationship():
    approved = ORACLE_SCHEMA_REGISTRY.get_relationship("court_clerk_designation")
    unapproved = RelationshipDefinition(
        name=approved.name,
        left_entity=approved.left_entity,
        left_column=approved.left_column,
        right_entity=approved.right_entity,
        right_column=approved.right_column,
        cardinality=approved.cardinality,
        join_type=approved.join_type,
        evidence=approved.evidence,
        approved=False,
    )
    definitions = dict(ORACLE_SCHEMA_REGISTRY.relationship_definitions)
    definitions[unapproved.name] = unapproved
    registry = SchemaRegistry(
        entities=ORACLE_SCHEMA_REGISTRY.entities,
        relationships={
            frozenset({"case", "advocate"}),
            frozenset({"case", "case_proceeding"}),
        },
        relationship_definitions=definitions,
    )
    adapter = _adapter(registry)
    request = OracleQuery(
        entity="court_clerk",
        columns=(
            OracleFieldReference("court_clerk", "clerk_name"),
            OracleFieldReference("court_clerk_designation", "designation_name"),
        ),
    )

    with pytest.raises(ValueError, match="No approved join path"):
        adapter._validate(request)



def test_one_to_many_join_is_rejected_until_parent_pagination_exists():
    relationship = RelationshipDefinition(
        name="case_proceedings",
        left_entity="case",
        left_column="CaseId",
        right_entity="case_proceeding",
        right_column="CaseId",
        cardinality="one_to_many",
        join_type="inner",
        evidence="Test-only approved relationship.",
        approved=True,
    )
    registry = SchemaRegistry(
        entities=ORACLE_SCHEMA_REGISTRY.entities,
        relationships={frozenset({"case", "case_proceeding"})},
        relationship_definitions={"case_proceedings": relationship},
    )
    adapter = _adapter(registry)
    metadata = MetaData()
    case_table = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
    )
    proceeding_table = Table(
        "CaseProceeding",
        metadata,
        Column("CaseId", Numeric),
        Column("ProceedingId", Numeric, primary_key=True),
    )
    request = OracleQuery(
        entity="case",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("case_proceeding", "proceeding_date"),
        ),
        limit=10,
        offset=10,
    )

    with pytest.raises(ValueError, match="parent-key pagination strategy"):
        adapter._build_joined_statement(
            {"case": case_table, "case_proceeding": proceeding_table}, request
        )


def test_one_to_many_search_paginates_parents_before_fetching_children():
    from datetime import date

    relationship = RelationshipDefinition(
        name="case_proceedings",
        left_entity="case",
        left_column="CaseId",
        right_entity="case_proceeding",
        right_column="CaseId",
        cardinality="one_to_many",
        join_type="inner",
        evidence="Test-only approved relationship.",
        approved=True,
    )
    registry = SchemaRegistry(
        entities=ORACLE_SCHEMA_REGISTRY.entities,
        relationships={frozenset({"case", "case_proceeding"})},
        relationship_definitions={"case_proceedings": relationship},
    )
    adapter = _adapter(registry)
    metadata = MetaData()
    case_table = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
    )
    proceeding_table = Table(
        "CaseProceeding",
        metadata,
        Column("CaseProceedingId", Numeric, primary_key=True),
        Column("CaseId", Numeric),
        Column("DateOfHearing", Date),
    )

    class FakeResult:
        def __init__(self, records):
            self._records = records

        def mappings(self):
            return self

        def all(self):
            return self._records

    class FakeConnection:
        def __init__(self):
            self.statements = []

        def execute(self, statement):
            self.statements.append(statement)
            if len(self.statements) == 1:
                return FakeResult([{
                    "parent_0": "W.P. 123",
                    "__parent_key": 42,
                }])
            return FakeResult([{
                "child_0": date(2026, 12, 15),
                "__parent_key": 42,
            }])

    connection = FakeConnection()
    request = OracleQuery(
        entity="case",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("case_proceeding", "hearing_date"),
        ),
        filters=(
            OracleFilter(
                "hearing_date",
                "equals",
                date(2026, 12, 15),
                entity="case_proceeding",
            ),
        ),
        sort_by=(OracleSort("hearing_date", "desc", entity="case_proceeding"),),
        limit=2,
        offset=10,
        title="Cases and proceedings",
    )

    results = adapter._execute_one_to_many(
        connection,
        {"case": case_table, "case_proceeding": proceeding_table},
        request,
        (relationship,),
    )

    assert len(connection.statements) == 2
    parent_sql = str(connection.statements[0].compile(dialect=oracle.dialect()))
    child_sql = str(connection.statements[1].compile(dialect=oracle.dialect()))
    assert '"Cases"' in parent_sql
    assert "JOIN" not in parent_sql
    assert "OFFSET" in parent_sql
    assert "FETCH FIRST" in parent_sql
    assert "EXISTS" in parent_sql
    assert datetime(2026, 12, 15) in connection.statements[0].compile(
        dialect=oracle.dialect()
    ).params.values()
    assert datetime(2026, 12, 16) in connection.statements[0].compile(
        dialect=oracle.dialect()
    ).params.values()
    assert '"CaseProceeding"' in child_sql
    assert '"CaseProceeding"."DateOfHearing"' in child_sql
    assert datetime(2026, 12, 15) in connection.statements[1].compile(
        dialect=oracle.dialect()
    ).params.values()
    assert datetime(2026, 12, 16) in connection.statements[1].compile(
        dialect=oracle.dialect()
    ).params.values()
    assert "OFFSET" not in child_sql
    assert "FETCH FIRST" in child_sql
    assert [42] in connection.statements[1].compile(
        dialect=oracle.dialect()
    ).params.values()
    assert results[0]["table"].rows == [{"Case Number": "W.P. 123"}]
    assert results[1]["table"].rows == [{
        "Hearing Date": "2026-12-15",
        "Parent Case ID": "42",
    }]


def test_one_to_many_child_result_limit_fails_closed():
    relationship = RelationshipDefinition(
        name="case_proceedings",
        left_entity="case",
        left_column="CaseId",
        right_entity="case_proceeding",
        right_column="CaseId",
        cardinality="one_to_many",
        join_type="inner",
        evidence="Test-only approved relationship.",
        approved=True,
    )
    registry = SchemaRegistry(
        entities=ORACLE_SCHEMA_REGISTRY.entities,
        relationships={frozenset({"case", "case_proceeding"})},
        relationship_definitions={"case_proceedings": relationship},
    )
    adapter = _adapter(registry)
    metadata = MetaData()
    case_table = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
    )
    proceeding_table = Table(
        "CaseProceeding",
        metadata,
        Column("CaseProceedingId", Numeric, primary_key=True),
        Column("CaseId", Numeric),
        Column("DateOfHearing", Date),
    )

    class FakeResult:
        def __init__(self, records):
            self._records = records

        def mappings(self):
            return self

        def all(self):
            return self._records

    class FakeConnection:
        def __init__(self):
            self.calls = 0

        def execute(self, statement):
            self.calls += 1
            if self.calls == 1:
                return FakeResult([{"parent_0": "W.P. 123", "__parent_key": 42}])
            return FakeResult([
                {"child_0": None, "__parent_key": 42}
                for _ in range(5001)
            ])

    request = OracleQuery(
        entity="case",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("case_proceeding", "hearing_date"),
        ),
        limit=1,
    )
    with pytest.raises(ValueError, match="5000-row safety limit"):
        adapter._execute_one_to_many(
            FakeConnection(),
            {"case": case_table, "case_proceeding": proceeding_table},
            request,
            (relationship,),
        )


def test_left_outer_relationship_cannot_be_traversed_from_non_preserved_side():
    relationship = RelationshipDefinition(
        name="case_advocate",
        left_entity="case",
        left_column="AdvocateId",
        right_entity="advocate",
        right_column="AdvocateId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence="Test-only approved relationship.",
        approved=True,
    )
    registry = SchemaRegistry(
        entities=ORACLE_SCHEMA_REGISTRY.entities,
        relationships={frozenset({"case", "advocate"})},
        relationship_definitions={"case_advocate": relationship},
    )
    adapter = _adapter(registry)
    metadata = MetaData()
    case_table = Table(
        "Cases",
        metadata,
        Column("CaseNo", String(40)),
        Column("AdvocateId", Numeric),
        Column("CaseId", Numeric, primary_key=True),
    )
    advocate_table = Table(
        "AdvocateInformation",
        metadata,
        Column("AdvocateId", Numeric),
        Column("AdvocateName", String(200)),
    )
    request = OracleQuery(
        entity="advocate",
        columns=(
            OracleFieldReference("advocate", "name"),
            OracleFieldReference("case", "case_number"),
        ),
    )

    with pytest.raises(ValueError, match="preserved left entity"):
        adapter._build_joined_statement(
            {"case": case_table, "advocate": advocate_table}, request
        )


def test_many_to_one_join_supports_cross_entity_and_or_filters_and_sorting():
    adapter = _adapter()
    metadata = MetaData()
    case_table = Table(
        "Cases",
        metadata,
        Column("CaseNo", String(40)),
        Column("AdvocateId", Numeric),
        Column("Status", Numeric),
        Column("InstitutionDate", Date),
        Column("CaseId", Numeric, primary_key=True),
    )
    advocate_table = Table(
        "AdvocateInformation",
        metadata,
        Column("AdvocateId", Numeric),
        Column("AdvocateName", String(200)),
        Column("AdvocateType", String(80)),
        Column("Status", Numeric),
    )
    request = OracleQuery(
        entity="case",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("advocate", "name"),
        ),
        filters=(
            OracleFilter("status", "equals", 1),
            OracleFilter("status", "equals", 1, entity="advocate"),
        ),
        any_of=(
            OracleFilter("name", "contains", "Ali", entity="advocate"),
            OracleFilter("advocate_type", "equals", "Panel", entity="advocate"),
        ),
        sort_by=(
            OracleSort("name", "desc", entity="advocate"),
            OracleSort("filing_date", "asc"),
        ),
        limit=20,
        offset=5,
    )

    adapter._validate(request)
    statement = adapter._build_joined_statement(
        {"case": case_table, "advocate": advocate_table}, request
    )
    compiled = statement.compile(dialect=oracle.dialect())
    sql = str(compiled)

    assert 'LEFT OUTER JOIN "AdvocateInformation"' in sql
    assert '"Cases"."Status" =' in sql
    assert '"AdvocateInformation"."Status" =' in sql
    assert " OR " in sql
    assert 'lower("advocateinformation"."advocatename") like lower(' in sql.lower()
    assert '"AdvocateInformation"."AdvocateType" =' in sql
    assert '"AdvocateInformation"."AdvocateName" DESC' in sql
    assert '"Cases"."InstitutionDate" ASC' in sql
    assert 1 in compiled.params.values()
    assert "%Ali%" in compiled.params.values()
    assert "Panel" in compiled.params.values()
    assert 5 in compiled.params.values()
    assert 20 in compiled.params.values()


def test_one_to_many_rejects_or_group_spanning_parent_and_child_entities():
    relationship = RelationshipDefinition(
        name="case_proceedings_outer",
        left_entity="case",
        left_column="CaseId",
        right_entity="case_proceeding",
        right_column="CaseId",
        cardinality="one_to_many",
        join_type="left_outer",
        evidence="Test-only approved relationship.",
        approved=True,
    )
    registry = SchemaRegistry(
        entities=ORACLE_SCHEMA_REGISTRY.entities,
        relationships={frozenset({"case", "case_proceeding"})},
        relationship_definitions={relationship.name: relationship},
    )
    adapter = _adapter(registry)
    metadata = MetaData()
    case_table = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
        Column("Status", Numeric),
    )
    proceeding_table = Table(
        "CaseProceeding",
        metadata,
        Column("CaseId", Numeric),
        Column("DateOfHearing", Date),
    )
    request = OracleQuery(
        entity="case",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("case_proceeding", "hearing_date"),
        ),
        any_of=(
            OracleFilter("status", "equals", 1, entity="case"),
            OracleFilter(
                "hearing_date", "equals", date(2026, 12, 15),
                entity="case_proceeding",
            ),
        ),
    )

    adapter._validate(request)
    with pytest.raises(ValueError, match="OR conditions cannot span parent and child"):
        adapter._execute_one_to_many(
            connection=None,
            tables={"case": case_table, "case_proceeding": proceeding_table},
            request=request,
            relationships=(relationship,),
        )




def test_left_outer_one_to_many_child_filter_selects_only_matching_parents():
    relationship = RelationshipDefinition(
        name="case_proceedings_outer",
        left_entity="case",
        left_column="CaseId",
        right_entity="case_proceeding",
        right_column="CaseId",
        cardinality="one_to_many",
        join_type="left_outer",
        evidence="Test-only approved relationship.",
        approved=True,
    )
    registry = SchemaRegistry(
        entities=ORACLE_SCHEMA_REGISTRY.entities,
        relationships={frozenset({"case", "case_proceeding"})},
        relationship_definitions={relationship.name: relationship},
    )
    adapter = _adapter(registry)
    metadata = MetaData()
    case_table = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
    )
    proceeding_table = Table(
        "CaseProceeding",
        metadata,
        Column("CaseProceedingId", Numeric, primary_key=True),
        Column("CaseId", Numeric),
        Column("DateOfHearing", Date),
    )

    class FakeResult:
        def __init__(self, records):
            self._records = records

        def mappings(self):
            return self

        def all(self):
            return self._records

    class FakeConnection:
        def __init__(self):
            self.statements = []

        def execute(self, statement):
            self.statements.append(statement)
            if len(self.statements) == 1:
                return FakeResult([{"parent_0": "W.P. 789", "__parent_key": 91}])
            return FakeResult([
                {"child_0": date(2026, 12, 15), "__parent_key": 91}
            ])

    connection = FakeConnection()
    request = OracleQuery(
        entity="case",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("case_proceeding", "hearing_date"),
        ),
        filters=(
            OracleFilter(
                "hearing_date",
                "equals",
                date(2026, 12, 15),
                entity="case_proceeding",
            ),
        ),
        limit=10,
    )

    results = adapter._execute_one_to_many(
        connection,
        {"case": case_table, "case_proceeding": proceeding_table},
        request,
        (relationship,),
    )

    parent_compiled = connection.statements[0].compile(dialect=oracle.dialect())
    child_compiled = connection.statements[1].compile(dialect=oracle.dialect())
    assert "EXISTS" in str(parent_compiled)
    assert datetime(2026, 12, 15) in parent_compiled.params.values()
    assert datetime(2026, 12, 16) in parent_compiled.params.values()
    assert datetime(2026, 12, 15) in child_compiled.params.values()
    assert datetime(2026, 12, 16) in child_compiled.params.values()
    assert results[0]["table"].rows == [{"Case Number": "W.P. 789"}]
    assert results[1]["table"].rows == [{
        "Hearing Date": "2026-12-15",
        "Parent Case ID": "91",
    }]

def test_left_outer_one_to_many_keeps_parents_without_children():
    relationship = RelationshipDefinition(
        name="case_proceedings_outer",
        left_entity="case",
        left_column="CaseId",
        right_entity="case_proceeding",
        right_column="CaseId",
        cardinality="one_to_many",
        join_type="left_outer",
        evidence="Test-only approved relationship.",
        approved=True,
    )
    registry = SchemaRegistry(
        entities=ORACLE_SCHEMA_REGISTRY.entities,
        relationships={frozenset({"case", "case_proceeding"})},
        relationship_definitions={relationship.name: relationship},
    )
    adapter = _adapter(registry)
    metadata = MetaData()
    case_table = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
    )
    proceeding_table = Table(
        "CaseProceeding",
        metadata,
        Column("CaseProceedingId", Numeric, primary_key=True),
        Column("CaseId", Numeric),
        Column("DateOfHearing", Date),
    )

    class FakeResult:
        def __init__(self, records):
            self._records = records

        def mappings(self):
            return self

        def all(self):
            return self._records

    class FakeConnection:
        def __init__(self):
            self.statements = []

        def execute(self, statement):
            self.statements.append(statement)
            if len(self.statements) == 1:
                return FakeResult([{"parent_0": "W.P. 456", "__parent_key": 84}])
            return FakeResult([])

    connection = FakeConnection()
    request = OracleQuery(
        entity="case",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("case_proceeding", "hearing_date"),
        ),
        limit=10,
    )

    results = adapter._execute_one_to_many(
        connection,
        {"case": case_table, "case_proceeding": proceeding_table},
        request,
        (relationship,),
    )

    parent_sql = str(
        connection.statements[0].compile(dialect=oracle.dialect())
    )
    assert "EXISTS" not in parent_sql
    assert results[0]["table"].rows == [{"Case Number": "W.P. 456"}]
    assert results[1]["table"].rows == []




def test_latest_proceeding_amount_query_compiles_ranked_join_and_amount_bounds():
    adapter = _adapter()
    metadata = MetaData()
    cases = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
        Column("CaseStatusId", Numeric),
    )
    proceedings = Table(
        "CaseProceeding",
        metadata,
        Column("CaseProceedingId", Numeric, primary_key=True),
        Column("CaseId", Numeric),
        Column("DisputedAmount", Numeric),
    )
    request = OracleQuery(
        entity="case",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("case_proceeding", "disputed_amount"),
        ),
        filters=(
            OracleFilter("disputed_amount", "greater_than", 0, entity="case_proceeding"),
            OracleFilter("disputed_amount", "less_or_equal", 100000, entity="case_proceeding"),
        ),
    )

    assert adapter._is_latest_proceeding_amount_query(request)
    statement = adapter._build_latest_proceeding_statement(
        {"case": cases, "case_proceeding": proceedings}, request
    )
    compiled = statement.compile(dialect=oracle.dialect())
    sql = str(compiled)

    assert "row_number() over (partition by" in sql.casefold()
    assert '"CaseProceedingId" DESC' in sql
    assert '"latest_case_proceeding"."__latest_rank" = ' in sql
    assert '"latest_case_proceeding"."DisputedAmount" >' in sql
    assert '"latest_case_proceeding"."DisputedAmount" <=' in sql
    assert 100000 in compiled.params.values()


def test_latest_proceeding_query_supports_archived_case_status_and_entered_by_lookups():
    adapter = _adapter()
    metadata = MetaData()
    cases = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
        Column("CaseStatusId", Numeric),
        Column("AddedBy", Numeric),
    )
    proceedings = Table(
        "CaseProceeding",
        metadata,
        Column("CaseProceedingId", Numeric, primary_key=True),
        Column("CaseId", Numeric),
        Column("CaseStatusId", Numeric),
        Column("DateOfHearing", Date),
    )
    users = Table(
        "Users",
        metadata,
        Column("UserId", Numeric, primary_key=True),
        Column("UserName", String(100)),
    )
    statuses = Table(
        "CaseStatus",
        metadata,
        Column("CaseStatusId", Numeric, primary_key=True),
        Column("CaseStatusName", String(100)),
    )
    request = OracleQuery(
        entity="case",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("case", "category_label"),
            OracleFieldReference("lms_user", "user_name"),
            OracleFieldReference("case_status", "case_status_name"),
            OracleFieldReference("case_proceeding", "hearing_date"),
        ),
    )

    assert adapter._is_latest_proceeding_amount_query(request)
    statement = adapter._build_latest_proceeding_statement(
        {
            "case": cases,
            "case_proceeding": proceedings,
            "lms_user": users,
            "case_status": statuses,
        },
        request,
    )
    sql = str(statement.compile(dialect=oracle.dialect()))

    assert '"latest_case_proceeding"."__latest_rank" = ' in sql
    assert '"Cases"."AddedBy" = "Users"."UserId"' in sql
    assert 'LEFT OUTER JOIN "CaseStatus"' in sql
    assert '"CaseStatus"."CaseStatusName"' in sql


def test_full_case_details_join_tree_compiles_with_hierarchy_and_latest_status():
    adapter = _adapter()
    metadata = MetaData()
    cases = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
        Column("Plaintiff", String(100)),
        Column("Defendant", String(100)),
        Column("CaseName", String(200)),
        Column("CaseStatusId", Numeric),
        Column("NatureOfCaseId", Numeric),
        Column("NatureOfDisputeId", Numeric),
        Column("AdvocateId", Numeric),
        Column("AddedBy", Numeric),
        Column("SubdivisionCode", Numeric),
    )
    proceedings = Table(
        "CaseProceeding",
        metadata,
        Column("CaseProceedingId", Numeric, primary_key=True),
        Column("CaseId", Numeric),
        Column("CaseStatusId", Numeric),
        Column("DateOfHearing", Date),
        Column("DisputedAmount", Numeric),
    )
    advocates = Table(
        "AdvocateInformation",
        metadata,
        Column("AdvocateId", Numeric, primary_key=True),
        Column("AdvocateName", String(100)),
    )
    case_statuses = Table(
        "CaseStatus",
        metadata,
        Column("CaseStatusId", Numeric, primary_key=True),
        Column("CaseStatusName", String(100)),
    )
    nature_cases = Table(
        "NatureOfCase",
        metadata,
        Column("NatureOfCaseId", Numeric, primary_key=True),
        Column("NatureOfCaseName", String(100)),
    )
    nature_disputes = Table(
        "NatureOfDispute",
        metadata,
        Column("NatureOfDisputeId", Numeric, primary_key=True),
        Column("NatureOfDisputeName", String(100)),
    )
    users = Table(
        "Users",
        metadata,
        Column("UserId", Numeric, primary_key=True),
        Column("UserName", String(100)),
    )
    hierarchy = Table(
        "TBL_SUBDIV_HIERARCHY",
        metadata,
        Column("SUBDIV_CODE", String(20)),
        Column("SUBDIV_NAME", String(100)),
        Column("DIV_NAME", String(100)),
        Column("CIR_NAME", String(100)),
    )
    request = OracleQuery(
        entity="case",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("case", "case_type"),
            OracleFieldReference("case", "category_label"),
            OracleFieldReference("case", "office_name"),
            OracleFieldReference("case", "court_name"),
            OracleFieldReference("case", "party_office_name"),
            OracleFieldReference("nature_of_case", "nature_of_case_name"),
            OracleFieldReference("nature_of_dispute", "nature_of_dispute_name"),
            OracleFieldReference("advocate", "name"),
            OracleFieldReference("case_status", "case_status_name"),
            OracleFieldReference("case_proceeding", "hearing_date"),
            OracleFieldReference("case_proceeding", "disputed_amount"),
            OracleFieldReference("lms_user", "user_name"),
            OracleFieldReference("subdivision_hierarchy", "circle_name"),
            OracleFieldReference("subdivision_hierarchy", "division_name"),
            OracleFieldReference("subdivision_hierarchy", "subdivision_name"),
        ),
        filters=(OracleFilter("plaintiff", "contains", "Allah Ditta"),),
        limit=100,
    )
    adapter._validate(request)
    statement = adapter._build_latest_proceeding_statement(
        {
            "case": cases,
            "case_proceeding": proceedings,
            "advocate": advocates,
            "case_status": case_statuses,
            "nature_of_case": nature_cases,
            "nature_of_dispute": nature_disputes,
            "lms_user": users,
            "subdivision_hierarchy": hierarchy,
        },
        request,
    )
    sql = str(statement.compile(dialect=oracle.dialect()))

    assert '"TBL_SUBDIV_HIERARCHY"' in sql
    assert 'LEFT OUTER JOIN "AdvocateInformation"' in sql
    assert 'LEFT OUTER JOIN "NatureOfCase"' in sql
    assert 'LEFT OUTER JOIN "NatureOfDispute"' in sql
    assert 'LEFT OUTER JOIN "Users"' in sql
    assert 'LEFT OUTER JOIN "CaseStatus"' in sql
    assert sql.count("NULL AS result_") == 5
    assert '"Cases"."CaseType"' not in sql
    assert '"Cases"."CourtId"' not in sql
    assert '"Cases"."OfficeId"' not in sql
    assert '"Cases"."PartyOfficeId"' not in sql


def test_case_subdivision_hierarchy_join_explicitly_converts_lookup_code_to_number():
    adapter = _adapter()
    metadata = MetaData()
    case_table = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
        Column("SubdivisionCode", Numeric),
    )
    hierarchy_table = Table(
        "TBL_SUBDIV_HIERARCHY",
        metadata,
        Column("SUBDIV_CODE", String(20)),
        Column("SUBDIV_NAME", String(100)),
        Column("DIV_NAME", String(100)),
        Column("CIR_NAME", String(100)),
        Column("REG_NAME", String(100)),
    )
    request = OracleQuery(
        entity="case",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("subdivision_hierarchy", "subdivision_name"),
            OracleFieldReference("subdivision_hierarchy", "division_name"),
            OracleFieldReference("subdivision_hierarchy", "circle_name"),
            OracleFieldReference("subdivision_hierarchy", "region_name"),
        ),
    )

    adapter._validate(request)
    statement = adapter._build_joined_statement(
        {"case": case_table, "subdivision_hierarchy": hierarchy_table},
        request,
    )
    sql = str(statement.compile(dialect=oracle.dialect()))

    assert 'LEFT OUTER JOIN "TBL_SUBDIV_HIERARCHY"' in sql
    assert '"Cases"."SubdivisionCode"' in sql
    assert (
        'to_number("TBL_SUBDIV_HIERARCHY"."SUBDIV_CODE")'
    ).casefold() in sql.casefold()
    for label in ("SUBDIV_NAME", "DIV_NAME", "CIR_NAME", "REG_NAME"):
        assert f'"TBL_SUBDIV_HIERARCHY"."{label}"' in sql


def test_subdivision_hierarchy_mapping_and_join_cast_are_reviewed_in_registry():
    entity = ORACLE_SCHEMA_REGISTRY.get_entity("subdivision_hierarchy")
    assert entity.physical_table == "TBL_SUBDIV_HIERARCHY"
    assert entity.key_columns == ("SUBDIV_CODE",)
    assert set(entity.fields) == {
        "subdivision_code",
        "subdivision_name",
        "division_code",
        "division_name",
        "circle_code",
        "circle_name",
        "region_code",
        "region_name",
    }
    code_fields = {
        "subdivision_code", "division_code", "circle_code", "region_code",
    }
    assert all(not entity.fields[name].displayable for name in code_fields)
    assert all(
        entity.fields[name].displayable
        for name in (
            "subdivision_name", "division_name", "circle_name", "region_name",
        )
    )

    relationship = ORACLE_SCHEMA_REGISTRY.get_relationship(
        "case_subdivision_hierarchy"
    )
    assert relationship.approved is True
    assert relationship.join_type == "left_outer"
    assert relationship.cardinality == "many_to_one"
    assert relationship.right_column_cast == "number"

def test_latest_proceeding_amount_query_supports_approved_advocate_and_hierarchy_joins():
    adapter = _adapter()
    metadata = MetaData()
    cases = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
        Column("AdvocateId", Numeric),
        Column("SubdivisionCode", Numeric),
        Column("CaseStatusId", Numeric),
    )
    proceedings = Table(
        "CaseProceeding",
        metadata,
        Column("CaseProceedingId", Numeric, primary_key=True),
        Column("CaseId", Numeric),
        Column("DisputedAmount", Numeric),
    )
    advocates = Table(
        "AdvocateInformation",
        metadata,
        Column("AdvocateId", Numeric, primary_key=True),
        Column("AdvocateName", String(100)),
    )
    statuses = Table(
        "CaseStatus",
        metadata,
        Column("CaseStatusId", Numeric, primary_key=True),
        Column("CaseStatusName", String(100)),
    )
    hierarchy = Table(
        "TBL_SUBDIV_HIERARCHY",
        metadata,
        Column("SUBDIV_CODE", String(20)),
        Column("SUBDIV_NAME", String(100)),
        Column("DIV_NAME", String(100)),
        Column("CIR_NAME", String(100)),
    )
    request = OracleQuery(
        entity="case",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("case_proceeding", "disputed_amount"),
            OracleFieldReference("advocate", "name"),
            OracleFieldReference("case_status", "case_status_name"),
            OracleFieldReference("subdivision_hierarchy", "circle_name"),
            OracleFieldReference("subdivision_hierarchy", "division_name"),
            OracleFieldReference("subdivision_hierarchy", "subdivision_name"),
        ),
        filters=(
            OracleFilter("disputed_amount", "greater_than", 0, entity="case_proceeding"),
            OracleFilter("disputed_amount", "less_or_equal", 100000, entity="case_proceeding"),
        ),
    )

    tables = {
        "case": cases,
        "case_proceeding": proceedings,
        "advocate": advocates,
        "case_status": statuses,
        "subdivision_hierarchy": hierarchy,
    }
    adapter._validate(request)
    statement = adapter._build_latest_proceeding_statement(tables, request)
    sql = str(statement.compile(dialect=oracle.dialect()))

    assert "row_number() over (partition by" in sql.casefold()
    assert 'LEFT OUTER JOIN "AdvocateInformation"' in sql
    assert 'LEFT OUTER JOIN "CaseStatus"' in sql
    assert 'LEFT OUTER JOIN "TBL_SUBDIV_HIERARCHY"' in sql
    assert '"latest_case_proceeding"."DisputedAmount" <=' in sql
    assert '"AdvocateInformation"."AdvocateName"' in sql
    assert '"TBL_SUBDIV_HIERARCHY"."CIR_NAME"' in sql


def test_archived_cases_keeps_case_status_distinct_from_category():
    status_request = OracleQuery(
        entity="case",
        columns=(OracleFieldReference("case_status", "case_status_name"),),
        title="Archived Cases",
    )
    category_request = OracleQuery(
        entity="case",
        columns=(OracleFieldReference("case", "category_label"),),
        title="Archived Cases",
    )

    assert (
        _result_column_label(
            status_request, status_request.columns[0], ORACLE_SCHEMA_REGISTRY
        )
        == "Case Status"
    )
    assert (
        _result_column_label(
            category_request, category_request.columns[0], ORACLE_SCHEMA_REGISTRY
        )
        == "Category"
    )


def test_monthly_payments_due_labels_match_captured_lms_grid_headers():
    request = OracleQuery(
        entity="advocate_payment",
        title="Monthly Payments Due",
        columns=tuple(
            OracleFieldReference(entity, field)
            for entity, field in (
                ("case", "case_number"),
                ("case", "file_number"),
                ("case", "title"),
                ("advocate", "name"),
                ("advocate_payment", "monthly_status"),
                ("advocate_payment", "monthly_added_on"),
                ("advocate_payment", "advance_fee"),
                ("advocate_payment", "total_fee"),
                ("advocate_payment", "remaining_fee"),
                ("advocate_payment", "advance_payment_label"),
                ("advocate_payment", "full_payment_label"),
                ("advocate_payment", "monthly_payment"),
                ("advocate_payment", "monthly_dispatch_number"),
                ("advocate_payment", "dispatch_date"),
            )
        ),
    )
    assert [
        _result_column_label(request, item, ORACLE_SCHEMA_REGISTRY)
        for item in request.columns
    ] == [
        "CASE NO.", "FILE NO.", "CASE TITLE", "ADVOCATE", "STATUS",
        "ADDED ON", "ADVANCE FEE", "TOTAL FEE", "REMAINING FEE",
        "ADVANCE PAYMENT", "FULL PAYMENT", "PAYMENT", "DISPATCH NO",
        "DISPATCH DATE",
    ]


def test_fee_bills_labels_match_all_captured_lms_grid_headers():
    request = OracleQuery(
        entity="case",
        title="Fee Bills",
        columns=tuple(
            OracleFieldReference(entity, field)
            for entity, field in (
                ("case", "diary_number"),
                ("case", "bill_submission_date"),
                ("case", "fee_bills_file_number"),
                ("case", "case_number"),
                ("advocate", "name"),
                ("case", "engagement_letter_number"),
                ("case", "engagement_letter_number_date"),
                ("case", "reference_number"),
                ("case", "title"),
                ("case", "amount_involved_if_any"),
                ("case", "court_name"),
                ("subdivision_hierarchy", "circle_name"),
                ("subdivision_hierarchy", "division_name"),
                ("subdivision_hierarchy", "subdivision_name"),
                ("case", "fee_amount"),
                ("case", "payment_type_label"),
                ("case_status", "case_status_name"),
                ("case", "total_fee"),
                ("case", "advance_fee"),
                ("case", "remaining_fee"),
                ("case", "fee_bills_label"),
                ("case", "fee_bill_approved_label"),
            )
        ),
    )
    assert [
        _result_column_label(request, item, ORACLE_SCHEMA_REGISTRY)
        for item in request.columns
    ] == [
        "DIARY NO", "BILL SUBMISSION DATE", "FILE NO", "CASE NO.",
        "COUNSEL'S NAME", "ENGAGEMENT LETTER NO.",
        "ENGAGEMENT LETTER NO. DATE", "REFERENCE NUMBER", "CASE TITLE",
        "AMOUNT INVOLVED IF ANY", "COURT NAME", "CIRCLE", "DIVISION",
        "SUB-DIVISION", "FEE AMOUNT", "PAYMENT TYPE", "CASE STATUS",
        "TOTAL FEE", "ADVANCE FEE", "REMAINING FEE", "FEE BILLS",
        "FEE BILL APPROVED",
    ]


def test_case_status_lookup_keeps_generic_label_outside_archived_cases():
    request = OracleQuery(
        entity="case",
        columns=(OracleFieldReference("case_status", "case_status_name"),),
        title="Search Results",
    )

    assert (
        _result_column_label(request, request.columns[0], ORACLE_SCHEMA_REGISTRY)
        == "Case Status — Case Status Name"
    )


def test_cases_by_reference_uses_null_labels_without_selecting_unverified_ids():
    adapter = _adapter()
    metadata = MetaData()
    cases = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
        Column("CaseType", Numeric),
        Column("OfficeId", Numeric),
        Column("CourtId", Numeric),
        Column("PartyOfficeId", Numeric),
    )
    proceedings = Table(
        "CaseProceeding",
        metadata,
        Column("CaseProceedingId", Numeric, primary_key=True),
        Column("CaseId", Numeric),
        Column("DateOfHearing", Date),
        Column("HearingDateStatus", Numeric),
    )
    request = OracleQuery(
        entity="case",
        title="Cases by Reference",
        columns=(
            OracleFieldReference("case", "case_type"),
            OracleFieldReference("case", "office_name"),
            OracleFieldReference("case", "court_name"),
            OracleFieldReference("case", "party_office_name"),
            OracleFieldReference("case", "counsel_engaged_label"),
            OracleFieldReference("case", "decided_date_label"),
            OracleFieldReference("case_proceeding", "hearing_date"),
        ),
    )

    adapter._validate(request)
    statement = adapter._build_latest_proceeding_statement(
        {"case": cases, "case_proceeding": proceedings},
        request,
    )
    sql = str(statement.compile(dialect=oracle.dialect())).upper()

    # The screen title must activate the current-proceeding marker path.
    assert '"CASEPROCEEDING"."HEARINGDATESTATUS" = ' in sql
    assert "LATEST_CASE_PROCEEDING" in sql
    assert sql.count("NULL AS RESULT_") == 6
    assert '"Cases"."CaseType"' not in sql
    assert '"Cases"."OfficeId"' not in sql
    assert '"Cases"."CourtId"' not in sql
    assert '"Cases"."PartyOfficeId"' not in sql
    assert '"Cases"."DateOfOrder"' not in sql

def test_integrated_report_labels_match_original_lms_headers():
    from types import SimpleNamespace

    diary_request = SimpleNamespace(
        entity="case_proceeding", title="Daily Diary"
    )
    for (entity, field), expected in (
        (("case_proceeding", "hearing_date"), "LAST DATE OF HEARING"),
        (("case", "court_name"), "COURT"),
        (("case_proceeding", "disputed_amount"), "AMOUNT INVOLVED"),
        (("case_proceeding", "comments"), "PROCEEDINGS / ORDERS"),
        (("case", "next_hearing_label"), "NEXT DATE"),
        (("proceeding_case_status", "case_status_name"), "STATUS"),
    ):
        reference = SimpleNamespace(entity=entity, field=field)
        assert _result_column_label(
            diary_request, reference, ORACLE_SCHEMA_REGISTRY
        ) == expected

    cases = {
        "Pending Cases": {
            ("case", "court_name"): "COURT",
            ("case", "filing_date"): "INST. DATE",
            ("subdivision_hierarchy", "region_name"): "REGION",
        },
        "Unattended Cases": {
            ("case", "office_name"): "OFFICE",
            ("advocate", "name_contact"): "ADVOCATE NAME / CONTACT NO",
            ("case_proceeding", "recovered_amount"): "RECOVERABLE AMOUNT",
            ("case", "document_name"): "ATTACHED DOCUMENT",
        },
        "Initiated Cases": {
            ("case", "counsel_engaged_label"): "COUNSEL ENGAGED",
            ("case", "added_datetime"): "ENTRY DATE",
        },
        "Decided Cases": {
            ("case", "decided_date_label"): "DECIDED DATE",
            ("case", "remaining_fee"): "REMAINING FEE",
        },
    }
    for title, labels in cases.items():
        request = SimpleNamespace(entity="case", title=title)
        for (entity, field), expected in labels.items():
            reference = SimpleNamespace(entity=entity, field=field)
            assert _result_column_label(
                request, reference, ORACLE_SCHEMA_REGISTRY
            ) == expected

    efficiency_request = SimpleNamespace(
        entity="advocate", title="Advocate Efficiency Report"
    )
    for field, expected in (
        ("station_label", "STATION"),
        ("total_cases_label", "TOTAL"),
        ("win_count_label", "WIN"),
        ("loss_count_label", "LOSS"),
        ("win_percentage_label", "WIN %"),
        ("assigned_in_year_label", "ASSIGNED IN 2026"),
        ("activity_label", "ACTIVITY"),
    ):
        reference = SimpleNamespace(entity="advocate", field=field)
        assert _result_column_label(
            efficiency_request, reference, ORACLE_SCHEMA_REGISTRY
        ) == expected

    clerk_request = SimpleNamespace(entity="court_clerk", title="Court Clerk Report")
    for field, expected in (
        ("user_name", "USER NAME"),
        ("office_code", "OFFICE CODE"),
        ("office_name", "OFFICE NAME"),
        ("clerk_name", "COURT CLERK NAME"),
        ("mobile_no", "MOBILE"),
    ):
        reference = SimpleNamespace(entity="court_clerk", field=field)
        assert _result_column_label(
            clerk_request, reference, ORACLE_SCHEMA_REGISTRY
        ) == expected


def test_cases_by_reference_labels_match_original_lms_headers():
    request = OracleQuery(
        entity="case",
        title="Cases by Reference",
        columns=(
            OracleFieldReference("case", "office_name"),
            OracleFieldReference("subdivision_hierarchy", "circle_name"),
            OracleFieldReference("subdivision_hierarchy", "division_name"),
            OracleFieldReference("subdivision_hierarchy", "subdivision_name"),
            OracleFieldReference("case", "party_office_name"),
            OracleFieldReference("case", "case_type"),
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("nature_of_case", "nature_of_case_name"),
            OracleFieldReference("nature_of_dispute", "nature_of_dispute_name"),
            OracleFieldReference("advocate", "name"),
            OracleFieldReference("advocate", "advocate_type"),
            OracleFieldReference("advocate", "contact_no"),
            OracleFieldReference("advocate", "address"),
            OracleFieldReference("case", "court_name"),
            OracleFieldReference("case", "judge_name"),
            OracleFieldReference("case_status", "case_status_name"),
            OracleFieldReference("case_proceeding", "recovered_amount"),
            OracleFieldReference("lms_user", "user_name"),
        ),
    )
    assert [
        _result_column_label(request, item, ORACLE_SCHEMA_REGISTRY)
        for item in request.columns
    ] == [
        "Office",
        "Circle",
        "Division",
        "Sub-Division",
        "Party Office",
        "Case Type",
        "Case No",
        "Nature of Case",
        "Nature of Dispute",
        "Advocate",
        "Advocate Type",
        "Advocate Contact",
        "Advocate Address",
        "Court",
        "Judge",
        "Case Status",
        "Recoverable Amount",
        "Entered By",
    ]



def test_reconcile_cases_grid_keeps_all_captured_headings_and_nulls_unverified_fields():
    request = OracleQuery(
        entity="case",
        title="Reconcile Cases",
        columns=tuple(
            OracleFieldReference(entity, field)
            for entity, field in (
                ("case", "reference_number"),
                ("case", "consumer_name"),
                ("subdivision_hierarchy", "circle_name"),
                ("subdivision_hierarchy", "division_name"),
                ("subdivision_hierarchy", "subdivision_name"),
                ("case", "last_deferred_by"),
                ("case", "reconcile_ro"),
                ("case", "reconcile_orders"),
                ("case", "first_deferred_date"),
                ("case", "last_deferred_date"),
                ("case", "reconcile_deferred_amount"),
                ("case", "withdrawn_amount"),
                ("case", "still_deferred_amount"),
            )
        ),
    )
    labels = [
        _result_column_label(request, item, ORACLE_SCHEMA_REGISTRY)
        for item in request.columns
    ]
    assert labels == [
        "REFERENCE NO", "CONSUMER", "CIRCLE", "DIVISION", "SUB DIVISION",
        "LAST DEFERRED BY", "RO", "ORDERS", "FIRST DEFERRED", "LAST DEFERRED",
        "DEFERRED", "WITHDRAWN", "STILL DEFERRED",
    ]

    adapter = _adapter()
    metadata = MetaData()
    cases = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("ReferenceNo", String(40)),
        Column("SubdivisionCode", Numeric),
    )
    proceedings = Table(
        "CaseProceeding",
        metadata,
        Column("CaseProceedingId", Numeric, primary_key=True),
        Column("CaseId", Numeric),
        Column("DeferredAmount", Numeric),
    )
    hierarchy = Table(
        "TBL_SUBDIV_HIERARCHY",
        metadata,
        Column("SUBDIV_CODE", String(20)),
        Column("CIR_NAME", String(100)),
        Column("DIV_NAME", String(100)),
        Column("SUBDIV_NAME", String(100)),
    )
    adapter._validate(request)
    statement = adapter._build_latest_proceeding_statement(
        {
            "case": cases,
            "case_proceeding": proceedings,
            "subdivision_hierarchy": hierarchy,
        },
        request,
    )
    sql = str(statement.compile(dialect=oracle.dialect()))
    assert sql.count("NULL AS result_") == 9
    assert '"Cases"."CaseId" AS result_' not in sql
    assert '"CaseProceeding"."DeferredAmount" AS result_' not in sql


def test_case_details_labels_match_original_lms_grid():
    from types import SimpleNamespace

    request = SimpleNamespace(entity="case", title="Case Details")
    labels = {
        ("case", "case_id"): "Case Id",
        ("case", "case_type"): "Case Type",
        ("nature_of_case", "nature_of_case_name"): "Nature of Case",
        ("nature_of_dispute", "nature_of_dispute_name"): "Nature of Dispute",
        ("case_status", "case_status_name"): "Case Status",
        ("case", "category_label"): "Category",
        ("case_proceeding", "hearing_date"): "Next Hearing",
        ("lms_user", "user_name"): "Entered By",
        ("subdivision_hierarchy", "circle_name"): "Circle",
        ("case", "party_office_name"): "Party Office",
    }
    for (entity, field), expected in labels.items():
        reference = SimpleNamespace(entity=entity, field=field)
        assert _result_column_label(
            request, reference, ORACLE_SCHEMA_REGISTRY
        ) == expected

    detail_request = SimpleNamespace(
        entity="case", title="Cases up to 1 Lac"
    )
    for (entity, field), expected in labels.items():
        reference = SimpleNamespace(entity=entity, field=field)
        assert _result_column_label(
            detail_request, reference, ORACLE_SCHEMA_REGISTRY
        ) == expected

def test_every_displayable_physical_oracle_field_is_query_filterable():
    """Every directly mapped LMS field shown to users must support query filters."""
    from app.database.oracle_lms_schema import ORACLE_ENTITIES

    adapter = _adapter()
    for entity_name, entity in ORACLE_ENTITIES.items():
        base_entity = _supported_search_base(entity_name)
        for field_name, field in entity.fields.items():
            if not field.displayable or field.virtual:
                continue

            assert field.filterable, (
                f"{entity_name}.{field_name} is displayed in LMS results "
                "but cannot be used as a natural-language query filter"
            )
            if base_entity is None:
                continue
            value = (
                1 if field.data_type == "numeric"
                else "2025-01-01" if field.data_type == "date"
                else "sample"
            )
            filters = [
                OracleFilter(
                    field_name, "equals", value,
                    entity=entity_name if entity_name != base_entity else None,
                )
            ]
            if (
                base_entity == "consumer"
                and field_name not in {"customer_id", "reference_number"}
            ):
                filters.append(OracleFilter("customer_id", "equals", 123))
            column = (
                OracleFieldReference(entity_name, field_name)
                if entity_name != base_entity else field_name
            )
            adapter._validate(
                OracleQuery(
                    entity=base_entity,
                    columns=(column,),
                    filters=tuple(filters),
                )
            )


def test_all_case_report_titles_activate_current_proceeding_marker():
    adapter = _adapter()
    metadata = MetaData()
    cases = Table(
        "Cases", metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
    )
    proceedings = Table(
        "CaseProceeding", metadata,
        Column("CaseProceedingId", Numeric, primary_key=True),
        Column("CaseId", Numeric),
        Column("DateOfHearing", Date),
        Column("HearingDateStatus", Numeric),
    )
    titles = (
        "Case Details",
        "Archived Cases",
        "Pending Cases",
        "Unattended Cases",
        "Initiated Cases",
        "Decided Cases",
        "Cases by Reference",
        "Cases up to 1 Lac",
    )
    for title in titles:
        request = OracleQuery(
            entity="case",
            title=title,
            columns=(OracleFieldReference("case", "case_number"),),
        )
        statement = adapter._build_latest_proceeding_statement(
            {"case": cases, "case_proceeding": proceedings}, request
        )
        sql = str(statement.compile(dialect=oracle.dialect())).upper()
        assert '"CASEPROCEEDING"."HEARINGDATESTATUS" = ' in sql, title
        assert "LATEST_CASE_PROCEEDING" in sql, title
        assert "LEFT OUTER JOIN" in sql, title


def test_unattended_report_uses_marked_current_proceeding_and_left_join():
    adapter = _adapter()
    metadata = MetaData()
    cases = Table(
        "Cases",
        metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
        Column("CaseStatusId", Numeric),
        Column("AdvocateId", Numeric),
    )
    proceedings = Table(
        "CaseProceeding",
        metadata,
        Column("CaseProceedingId", Numeric, primary_key=True),
        Column("CaseId", Numeric),
        Column("DateOfHearing", Date),
        Column("HearingDateStatus", Numeric),
    )
    request = OracleQuery(
        entity="case",
        title="Unattended Cases",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("case_proceeding", "hearing_date"),
        ),
        filters=(
            OracleFilter("case_status_id", "not_equals", 10, entity="case"),
            OracleFilter("advocate_id", "is_not_null", None, entity="case"),
        ),
    )

    statement = adapter._build_latest_proceeding_statement(
        {"case": cases, "case_proceeding": proceedings}, request
    )
    sql = str(statement.compile(dialect=oracle.dialect())).upper()

    assert "LEFT OUTER JOIN" in sql
    assert '"CASEPROCEEDING"."HEARINGDATESTATUS" = ' in sql
    assert '"LATEST_CASE_PROCEEDING"."CASEPROCEEDINGID" IS NULL' in sql
    assert '"LATEST_CASE_PROCEEDING"."DATEOFHEARING" IS NULL' in sql
    assert "SYSDATE - " in sql
    assert '"CASES"."CASESTATUSID" != ' in sql
    assert '"CASES"."ADVOCATEID" IS NOT NULL' in sql


def test_case_detail_report_uses_marked_current_proceeding_and_preserves_cases_without_one():
    adapter = _adapter()
    metadata = MetaData()
    cases = Table(
        "Cases", metadata,
        Column("CaseId", Numeric, primary_key=True),
        Column("CaseNo", String(40)),
    )
    proceedings = Table(
        "CaseProceeding", metadata,
        Column("CaseProceedingId", Numeric, primary_key=True),
        Column("CaseId", Numeric),
        Column("DateOfHearing", Date),
        Column("HearingDateStatus", Numeric),
    )
    request = OracleQuery(
        entity="case",
        title="Case Details",
        columns=(
            OracleFieldReference("case", "case_number"),
            OracleFieldReference("case_proceeding", "hearing_date"),
        ),
    )
    statement = adapter._build_latest_proceeding_statement(
        {"case": cases, "case_proceeding": proceedings}, request
    )
    sql = str(
        statement.compile(
            dialect=oracle.dialect(), compile_kwargs={"literal_binds": True}
        )
    ).upper()
    assert "LEFT OUTER JOIN" in sql
    assert '"CASEPROCEEDING"."HEARINGDATESTATUS" = ' in sql
    assert '"LATEST_CASE_PROCEEDING"."CASEPROCEEDINGID" IS NULL' in sql
    assert "LATEST_RANK" in sql
    assert "= 1" in sql




def test_reconcile_cases_uses_requested_offset_for_page_two():
    class FakeResult:
        def mappings(self):
            return self

        def all(self):
            return []

    class FakeConnection:
        def __init__(self):
            self.params = None

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def begin(self):
            return self

        def execute(self, _statement, params):
            self.params = params
            return FakeResult()

    class FakeEngine:
        def __init__(self):
            self.connection = FakeConnection()

        def connect(self):
            return self.connection

    adapter = _adapter()
    engine = FakeEngine()
    adapter._engine = engine
    request = OracleQuery(
        entity="case",
        title="Reconcile Cases",
        columns=("reference_number",),
        limit=25,
        offset=25,
    )

    results = adapter._execute_reconcile_cases(request)

    assert results[0]["table"].rows == []
    assert engine.connection.params["offset"] == 25
    assert engine.connection.params["limit"] == 25


def test_reconcile_cases_projects_only_requested_report_columns():
    class FakeResult:
        def mappings(self):
            return self

        def all(self):
            return [{
                "reference_no": "REF-1",
                "customer_name": "Consumer One",
                "circle": "North",
            }]

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def begin(self):
            return self

        def execute(self, _statement, _params):
            return FakeResult()

    class FakeEngine:
        def connect(self):
            return FakeConnection()

    adapter = _adapter()
    adapter._engine = FakeEngine()
    request = OracleQuery(
        entity="case",
        title="Reconcile Cases",
        columns=(
            OracleFieldReference("case", "reference_number"),
            OracleFieldReference("case", "consumer_name"),
            OracleFieldReference("subdivision_hierarchy", "circle_name"),
        ),
    )

    result = adapter._execute_reconcile_cases(request)[0]["table"]
    assert result.columns == ["REFERENCE NO", "CONSUMER", "CIRCLE"]
    assert result.rows == [{
        "REFERENCE NO": "REF-1",
        "CONSUMER": "Consumer One",
        "CIRCLE": "North",
    }]


def test_reconcile_cases_rejects_unrelated_requested_columns():
    adapter = _adapter()
    request = OracleQuery(
        entity="case",
        title="Reconcile Cases",
        columns=("case_number",),
    )
    with pytest.raises(ValueError, match="captured report columns"):
        adapter._validate(request)


@pytest.mark.parametrize("offsets", [{0: -1}, {0: True}, {0: 100001}, {True: 0}])
def test_oracle_search_plan_rejects_unsafe_result_offsets(offsets):
    from types import SimpleNamespace

    adapter = _adapter()
    plan = SimpleNamespace(result_tables=[SimpleNamespace()])
    with pytest.raises(ValueError, match="Result-table offsets"):
        adapter.execute_search_plan(plan, offsets=offsets)



def test_oracle_adapter_accepts_only_exact_bounded_case_null_scan_over_20_fields():
    adapter = _adapter()
    case = ORACLE_SCHEMA_REGISTRY.get_entity("case")
    displayable = [
        name for name, field in case.fields.items() if field.displayable
    ]
    missing_fields = [
        name
        for name, field in case.fields.items()
        if field.filterable and field.displayable and not field.virtual
    ]
    assert len(displayable) > 100
    assert len(missing_fields) > 20
    request = OracleQuery(
        entity="case",
        columns=tuple(
            OracleFieldReference("case", name) for name in displayable
        ),
        any_of=tuple(OracleFilter(name, "is_null") for name in missing_fields),
        limit=10,
        title="Case with NULL values",
    )
    adapter._validate(request)


def test_oracle_adapter_rejects_generic_plans_over_twenty_filters():
    adapter = _adapter()
    request = OracleQuery(
        entity="case",
        columns=("case_number",),
        any_of=tuple(
            OracleFilter("case_number", "is_null") for _ in range(21)
        ),
        title="Case Search",
    )
    with pytest.raises(ValueError, match="At most 20 filters"):
        adapter._validate(request)


def test_oracle_adapter_rejects_broad_consumer_null_scan():
    adapter = _adapter()
    consumer = ORACLE_SCHEMA_REGISTRY.get_entity("consumer")
    columns = tuple(
        OracleFieldReference("consumer", name)
        for name, field in consumer.fields.items()
        if field.displayable
    )
    missing_fields = tuple(
        OracleFilter(name, "is_null")
        for name, field in consumer.fields.items()
        if field.filterable and field.displayable and not field.virtual
    )
    request = OracleQuery(
        entity="consumer",
        columns=columns,
        any_of=missing_fields,
        title="Consumer with NULL values",
    )
    with pytest.raises(ValueError, match="exact Reference No or Customer ID"):
        adapter._validate(request)



def test_consumer_identity_anchor_in_or_group_does_not_bound_query():
    adapter = _adapter()
    request = OracleQuery(
        entity="consumer",
        columns=("customer_id",),
        any_of=(OracleFilter("customer_id", "equals", 123),),
    )
    with pytest.raises(ValueError, match="mandatory filters"):
        adapter._validate(request)


def test_consumer_identity_anchor_requires_exact_operator():
    adapter = _adapter()
    request = OracleQuery(
        entity="consumer",
        columns=("customer_id",),
        filters=(
            OracleFilter("reference_number", "contains", "01-11561"),
        ),
    )
    with pytest.raises(ValueError, match="exact matching"):
        adapter._validate(request)



def test_oracle_adapter_restricts_base_entities_to_searchable_screens_and_reports():
    adapter = _adapter()

    with pytest.raises(ValueError, match="supporting data"):
        adapter._validate(
            OracleQuery(
                entity="counsel_engagement",
                columns=("engagement_id",),
                title="General Search",
            )
        )

    # AdvocatePayments is a supporting table, but this exact captured report
    # is approved to use payment rows as its result grain.
    adapter._validate(
        OracleQuery(
            entity="advocate_payment",
            columns=(OracleFieldReference("advocate_payment", "monthly_status"),),
            title="Monthly Payments Due",
        )
    )


def test_oracle_adapter_does_not_allow_payment_base_for_other_report_titles():
    adapter = _adapter()
    with pytest.raises(ValueError, match="supporting data"):
        adapter._validate(
            OracleQuery(
                entity="advocate_payment",
                columns=("monthly_status",),
                title="Advocate Directory",
            )
        )


def test_oracle_adapter_restricts_cibs_virtual_fields_to_reconcile_report():
    adapter = _adapter()
    generic = OracleQuery(
        entity="case",
        columns=("reference_number",),
        filters=(
            OracleFilter("cibs_reference_no", "equals", "01-11561-0126100"),
        ),
        title="Case Search",
    )
    with pytest.raises(ValueError, match="only in the Reconcile Cases"):
        adapter._validate(generic)

    report = OracleQuery(
        entity="case",
        columns=("reference_number",),
        filters=(
            OracleFilter("cibs_reference_no", "equals", "01-11561-0126100"),
        ),
        sort_by=(OracleSort("cibs_outstanding_deferred", "desc"),),
        title="Reconcile Cases",
    )
    adapter._validate(report)



def test_reconcile_cases_adapter_route_validates_before_dedicated_query():
    from app.search.schemas import (
        FieldReference,
        FilterCondition,
        ResultTablePlan,
        SearchPlan,
        SortCondition,
    )

    adapter = _adapter()
    captured = []
    adapter._execute_reconcile_cases = lambda request: (
        captured.append(request) or [{"title": request.title}]
    )
    plan = SearchPlan(
        result_tables=[
            ResultTablePlan(
                title="Reconcile Cases",
                base_entity="case",
                columns=[FieldReference(entity="case", field="reference_number")],
                filters=[
                    FilterCondition(
                        entity="case",
                        field="cibs_reference_no",
                        operator="equals",
                        value="01-11561-0126100",
                    )
                ],
                sort_by=[
                    SortCondition(
                        entity="case",
                        field="cibs_outstanding_deferred",
                        direction="desc",
                    )
                ],
            )
        ],
        explanation="Reconcile Cases aggregate search.",
    )
    result = adapter.execute_search_plan(plan)
    assert len(captured) == 1
    assert captured[0].title == "Reconcile Cases"
    assert result == [{"title": "Reconcile Cases"}]
