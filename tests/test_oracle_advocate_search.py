from datetime import date

import pytest
from sqlalchemy import Column, Date, MetaData, Numeric, String, Table
from sqlalchemy.dialects import oracle

from app.data_access.oracle_adapter import (
    OracleFieldReference,
    OracleFilter,
    OracleQuery,
    OracleReadOnlyDataAccess,
    OracleSort,
)
from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY


def _adapter():
    adapter = object.__new__(OracleReadOnlyDataAccess)
    adapter._registry = ORACLE_SCHEMA_REGISTRY
    return adapter


def _advocate_table():
    metadata = MetaData()
    return Table(
        "AdvocateInformation",
        metadata,
        Column("AdvocateId", Numeric, primary_key=True),
        Column("AdvocateName", String(200)),
        Column("FatherName", String(200)),
        Column("AdvocateType", String(100)),
        Column("AppointmentType", String(100)),
        Column("AppointmentDate", Date),
        Column("ExpiryDate", Date),
        Column("Duration", Numeric),
        Column("AuthorityName", String(100)),
        Column("NotificationNo", String(400)),
        Column("AdvocateFileNo", String(100)),
        Column("Status", Numeric),
    )


def test_advocate_panel_exposes_only_approved_profile_fields():
    advocate = ORACLE_SCHEMA_REGISTRY.get_entity("advocate")
    displayable = {
        name for name, field in advocate.fields.items() if field.displayable
    }

    assert {
        "name",
        "father_name",
        "advocate_type",
        "appointment_type",
        "appointment_date",
        "expiry_date",
        "appointment_duration",
        "authority_name",
        "notification_number",
        "advocate_file_number",
        "status",
    }.issubset(displayable)
    assert {
        "contact_no",
        "email",
        "cnic",
        "ntn",
        "bank_name",
        "bank_account_no",
        "address",
        "document_name",
        "document_path",
        "total_fee",
        "advance_fee",
        "remaining_fee",
    }.issubset(advocate.fields)
    assert all(
        advocate.fields[name].displayable
        for name in (
            "contact_no", "email", "cnic", "ntn", "bank_name",
            "bank_account_no", "address", "document_name", "document_path",
            "total_fee", "advance_fee", "remaining_fee", "city_code", "office_id",
        )
    )
    assert not ORACLE_SCHEMA_REGISTRY.are_related("advocate", "office")


def test_standalone_advocate_panel_query_uses_only_advocate_table_and_bound_filters():
    adapter = _adapter()
    table = _advocate_table()
    request = OracleQuery(
        entity="advocate",
        columns=(
            OracleFieldReference("advocate", "name"),
            OracleFieldReference("advocate", "father_name"),
            OracleFieldReference("advocate", "advocate_type"),
            OracleFieldReference("advocate", "appointment_date"),
            OracleFieldReference("advocate", "expiry_date"),
            OracleFieldReference("advocate", "advocate_file_number"),
        ),
        filters=(
            OracleFilter("name", "contains", "Ahmed"),
            OracleFilter(
                "appointment_date",
                "greater_or_equal",
                date(2025, 1, 1),
            ),
            OracleFilter(
                "expiry_date",
                "less_or_equal",
                date(2026, 12, 31),
            ),
            OracleFilter("advocate_type", "equals", "Panel"),
        ),
        sort_by=(OracleSort("appointment_date", "desc"),),
        limit=50,
    )

    adapter._validate(request)
    statement = adapter._build_statement(table, request)
    compiled = statement.compile(dialect=oracle.dialect())
    sql = str(compiled)

    assert 'FROM "AdvocateInformation"' in sql
    assert "JOIN" not in sql
    assert '"AdvocateInformation"."AdvocateName"' in sql
    assert '"AdvocateInformation"."AppointmentDate"' in sql
    assert '"AdvocateInformation"."ExpiryDate"' in sql
    assert '"AdvocateInformation"."AdvocateFileNo"' in sql
    assert '"AdvocateInformation"."AppointmentDate" DESC' in sql
    assert "%Ahmed%" in compiled.params.values()
    assert "Panel" in compiled.params.values()
    assert date(2025, 1, 1) in compiled.params.values()
    assert date(2026, 12, 31) in compiled.params.values()


def test_advocate_panel_allows_filtering_mapped_personal_fields():
    adapter = _adapter()
    request = OracleQuery(
        entity="advocate",
        columns=(
            OracleFieldReference("advocate", "name"),
            OracleFieldReference("advocate", "contact_no"),
            OracleFieldReference("advocate", "cnic"),
            OracleFieldReference("advocate", "bank_account_no"),
        ),
        filters=(OracleFilter("contact_no", "contains", "0300"),),
    )

    adapter._validate(request)



def test_advocate_registry_maps_all_physical_advocate_information_columns():
    advocate = ORACLE_SCHEMA_REGISTRY.get_entity("advocate")
    expected_physical_columns = {
        "AdvocateId", "AdvocateType", "Title", "AdvocateName", "FatherName",
        "ContactNo", "CNIC", "NTNNo", "CityCode", "Address", "AppointmentType",
        "AppointmentDate", "Duration", "ExpiryDate", "AuthorityName",
        "NotificationNo", "DocumentName", "DocumentPath", "AddedBy",
        "AddedDatetime", "UpdatedBy", "UpdatedDatetime", "AdvocateFileNo",
        "Status", "TotalFee", "AdvanceFee", "RemainingFee", "OfficeId",
        "Email", "UserId", "BankAccountNo", "BankName",
    }
    assert {
        field.physical_column for field in advocate.fields.values()
    } == expected_physical_columns
    assert all(field.displayable for field in advocate.fields.values())
