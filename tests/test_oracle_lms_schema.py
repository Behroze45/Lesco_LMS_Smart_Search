from app.database.oracle_lms_schema import (
    EXCLUDED_TABLES,
    ORACLE_ENTITIES,
    ORACLE_RELATIONSHIPS,
    validate_oracle_mappings,
)
from app.database.oracle_metadata import OracleColumn, OracleTable


def _table(name, columns, primary_key=(), type_overrides=None, include_mapped=True):
    if include_mapped:
        mapped_columns = [
            field.column
            for entity in ORACLE_ENTITIES.values()
            if entity.table == name
            for field in entity.fields.values()
        ]
        columns = list(dict.fromkeys([*columns, *mapped_columns]))
    logical_types = {
        field.column: field.data_type
        for entity in ORACLE_ENTITIES.values()
        if entity.table == name
        for field in entity.fields.values()
    }
    oracle_types = {
        "text": "VARCHAR2",
        "numeric": "NUMBER",
        "date": "DATE",
    }
    overrides = type_overrides or {}
    return OracleTable(
        name=name,
        columns=tuple(
            OracleColumn(
                column,
                overrides.get(
                    column,
                    oracle_types.get(logical_types.get(column), "VARCHAR2"),
                ),
                column not in primary_key,
            )
            for column in columns
        ),
        primary_key=tuple(primary_key),
        foreign_keys=(),
    )


def test_oracle_manifest_preserves_exact_physical_names_and_reviewed_keys():
    assert ORACLE_ENTITIES["case"].table == "Cases"
    assert ORACLE_ENTITIES["case"].key_columns == ("CaseId",)
    assert ORACLE_ENTITIES["case"].key_review == "declared_primary_key"
    assert ORACLE_ENTITIES["advocate"].table == "AdvocateInformation"
    assert (
        ORACLE_ENTITIES["advocate"].key_review
        == "candidate_key_not_declared_primary_key"
    )
    assert ORACLE_ENTITIES["case_proceeding"].table == "CaseProceeding"
    assert ORACLE_ENTITIES["tariff"].table == "TBL_MD_TARIFFS"
    assert ORACLE_ENTITIES["tariff"].schema == "AMS"
    assert ORACLE_ENTITIES["tariff"].key_columns == ("TRF_CODE",)
    assert ORACLE_ENTITIES["tariff"].key_review == "candidate_key_live_validated_unique"
    payment = ORACLE_ENTITIES["advocate_payment"]
    assert payment.table == "AdvocatePayments"
    assert payment.key_columns == ("PaymentId",)
    assert payment.key_review == "declared_primary_key"
    action = ORACLE_ENTITIES["direction_case_action"]
    assert action.table == "DirectionCaseActions"
    assert action.key_columns == ("ActionId",)
    assert action.key_review == "declared_primary_key"
    clerk = ORACLE_ENTITIES["court_clerk"]
    assert clerk.table == "TBL_CourtClerk"
    assert clerk.key_columns == ("CourtClerkId",)
    assert clerk.key_review == "candidate_key_live_validated_unique"
    designation = ORACLE_ENTITIES["court_clerk_designation"]
    assert designation.table == "TBL_CourtClerkDesignation"
    assert designation.key_columns == ("CourtClerkDesignationId",)
    court = ORACLE_ENTITIES["court"]
    assert court.table == "Courts"
    assert court.key_columns == ("CourtId",)
    assert court.key_review == "candidate_key_live_validated_unique"
    office = ORACLE_ENTITIES["office"]
    assert office.table == "Offices"
    assert office.key_columns == ("OfficeId",)
    assert office.key_review == "candidate_key_live_validated_unique"
    office_address = ORACLE_ENTITIES["office_address"]
    assert office_address.table == "OfficeAddress"
    assert office_address.key_columns == ("OfficeAddressId",)
    assert office_address.key_review == "candidate_key_live_validated_unique"
    practice = ORACLE_ENTITIES["area_of_practice"]
    assert practice.table == "AreaOfPractice"
    assert practice.key_columns == ("AreaOfPracticeId",)
    assert practice.key_review == "candidate_key_live_validated_unique"
    assert {"name", "status", "added_by", "added_datetime", "updated_by", "updated_datetime"}.issubset(practice.fields)


def test_oracle_manifest_exposes_all_mapped_advocate_fields():
    fields = ORACLE_ENTITIES["advocate"].fields
    physical_columns = {item.column for item in fields.values()}

    assert {
        "NTNNo", "ContactNo", "Email", "Address", "DocumentName",
        "DocumentPath", "BankAccountNo", "BankName",
    }.issubset(physical_columns)
    # Sensitive identifiers remain searchable/displayable; only their query
    # values are masked before the LLM.
    assert "CNIC" in physical_columns
    assert fields["cnic"].displayable
    assert fields["cnic"].filterable
    assert "enrollment_number" not in fields


def test_oracle_manifest_includes_reviewed_business_detail_fields():
    expected = {
        "case": {"case_id", "ip_address", "port", "engagement_letter_number", "fir_number", "facts_of_case", "trial_status", "accused_status", "accused_status_other", "challan_date", "conviction_date", "conviction_type", "detection_bill_amount", "detection_bill_date", "fine_amount", "imprisonment_term", "investigation_status", "instalment_amount", "instalment_count", "instalments_paid", "payment_status", "probation_fine", "recovery_remarks", "recovery_updated_at", "settled", "settlement_amount", "settlement_date", "stay_vacated_date", "added_by", "added_datetime", "advocate_id", "billing_verification", "billing_verification_date", "circle_code", "customer_id", "document_name", "document_path", "parties_info", "party_office_ids", "recovery_updated_by", "updated_by", "updated_datetime"},
        "advocate": {"father_name", "authority_name", "notification_number", "total_fee", "cnic"},
        "case_proceeding": {"case_proceeding_id", "disputed_amount", "deferred_amount", "recovered_amount", "added_by", "added_datetime", "updated_by", "updated_datetime"},
        "direction_case": {"direction_case_id", "time_limit", "action_by", "forwarded_details", "compliance_date", "remarks", "added_by", "added_datetime", "updated_by", "updated_datetime"},
        "tariff": {"tariff_code", "tariff_id", "abbreviation", "description", "general_meter_category", "industrial_meter_category"},
        "advocate_payment": {
            "payment_id", "amount", "payment_type", "payment_date", "status",
            "dispatch_number", "dispatch_date", "approved_status",
            "advocate_id", "case_id", "diary_number", "advance_fee",
            "remaining_fee", "total_fee", "remarks", "added_by",
            "added_datetime", "updated_by", "updated_datetime",
        },
        "direction_case_action": {
            "action_id", "direction_case_id", "action_type", "compliance_status",
            "action_date", "remarks", "office_id", "added_datetime", "added_by",
        },
        "court_clerk": {"court_clerk_id", "clerk_name", "subdivision_code", "designation_id", "mobile_no", "office_address_id", "user_id_ref"},
        "court_clerk_designation": {"court_clerk_designation_id", "designation_name"},
        "court": {"court_id", "court_name", "district_id", "status", "added_by", "added_datetime", "updated_by", "updated_datetime"},
        "office": {"office_id", "office_name", "status", "subdivision_code", "added_by", "added_datetime", "updated_by", "updated_datetime"},
        "office_address": {"office_address_id", "office_name", "office_code", "office_address", "office_phone"},
        "area_of_practice": {"area_of_practice_id", "name", "status"},
        "consumer": {
            "customer_id", "consumer_name", "address", "reference_number",
            "sanctioned_load", "tariff", "contact_no", "feeder_code",
            "feeder_name", "grid_code", "grid_name", "subdivision_code",
            "subdivision_name", "division_code", "division_name", "circle_code",
            "circle_name", "region_code", "region_name",
        },
        "party_office": {
            "party_office_id", "name", "source_office_id", "status",
            "created_at", "updated_at", "circle_code", "division_code",
            "subdivision_code",
        },
        "party_office_instruction": {
            "instruction_id", "office_address_id", "instruction_text", "status",
            "added_by", "added_datetime", "updated_by", "updated_datetime",
        },
        "multi_office_case": {
            "multi_office_case_id", "case_id", "office_address_id",
        },
        "cibs_deferment": {
            "doc_id", "doc_type", "customer_id", "reference_number", "circle_code",
            "division_code", "subdivision_code", "bill_cycle_id", "deferred_amount",
            "deferral_date", "decision_date", "authority_type", "authority_subtype",
            "authority_name", "authority_document_reference", "order_details",
            "case_number", "case_id_reference", "title", "next_hearing",
            "order_status", "regional_office_user_id", "operation_unit_id",
            "loaded_at", "released_amount", "released_consumer", "last_release_date",
        },
        "cibs_deferment_withdrawal": {
            "doc_id", "parent_doc_id", "customer_id", "bill_cycle_id",
            "withdrawal_amount", "balance_amount", "in_favour_of", "order_details",
            "withdrawal_date", "user_id", "loaded_at",
        },
        "cibs_user": {"user_id", "login", "name", "erp_number", "designation"},
        "counsel_engagement": {
            "engagement_id", "case_id", "advocate_id", "engaged_on", "engaged_by",
            "cancelled_on", "cancelled_by", "cancel_reason", "added_datetime",
        },
        "case_approval": {
            "case_approval_id", "case_id", "approval_status", "requested_by",
            "requested_datetime", "reviewed_by", "reviewed_datetime", "review_remarks",
        },
        "fir_detection": {
            "case_id", "customer_id", "from_date", "detection_billed",
            "detection_paid", "last_billed_on", "last_paid_on", "loaded_at",
        },
        "subdivision_hierarchy": {
            "subdivision_id", "subdivision_code", "subdivision_name", "division_id",
            "division_code", "division_name", "circle_id", "circle_code",
            "circle_name", "region_id", "region_code", "region_name",
            "created_at", "updated_at",
        },

    }
    for entity, fields in expected.items():
        assert fields.issubset(ORACLE_ENTITIES[entity].fields)

    assert all(
        field.displayable and field.filterable
        for entity in ORACLE_ENTITIES.values()
        for field in entity.fields.values()
    )
    assert ORACLE_ENTITIES["case"].fields["document_path"].displayable
    assert ORACLE_ENTITIES["case"].fields["parties_info"].displayable
    assert ORACLE_ENTITIES["court_clerk"].fields["mobile_no"].displayable
    assert ORACLE_ENTITIES["office_address"].fields["office_phone"].displayable


def test_unreviewed_oracle_tables_are_explicitly_excluded():
    assert "TBL_CUSTOMERS" not in EXCLUDED_TABLES
    assert "PARTYOFFICES" not in EXCLUDED_TABLES
    assert "USERS" in EXCLUDED_TABLES
    assert "Cases_History" in EXCLUDED_TABLES
    assert "CASES_DEL_HISTORY" in EXCLUDED_TABLES


def test_approved_oracle_relationships_have_safe_join_paths():
    assert {item.name for item in ORACLE_RELATIONSHIPS} == {
        "case_advocate",
        "case_proceedings",
        "court_clerk_designation",
        "direction_case_court",
        "direction_case_office",
        "direction_case_source_case",
        "direction_case_action_parent",
        "direction_case_action_office",
        "advocate_payment_advocate",
        "advocate_payment_case",
        "case_consumer",
        "case_party_office",
        "party_office_instruction_address",
        "multi_office_case_case",
        "multi_office_case_address",
        "cibs_deferment_consumer",
        "cibs_withdrawal_consumer",
        "cibs_withdrawal_parent_deferment",
        "cibs_deferment_ro_user",
        "cibs_deferment_operation_unit_user",
        "cibs_withdrawal_user",
        "counsel_engagement_case",
        "counsel_engagement_advocate",
        "case_approval_case",
        "fir_detection_case",
    }
    advocate_relation = next(
        item for item in ORACLE_RELATIONSHIPS if item.name == "case_advocate"
    )
    assert advocate_relation.production_ready
    assert advocate_relation.join_type == "left_outer"
    assert advocate_relation.cardinality == "many_to_one"

    proceeding_relation = next(
        item for item in ORACLE_RELATIONSHIPS
        if item.name == "case_proceedings"
    )
    assert proceeding_relation.production_ready
    assert proceeding_relation.join_type == "inner"
    assert proceeding_relation.cardinality == "one_to_many"

    clerk_relation = next(
        item for item in ORACLE_RELATIONSHIPS
        if item.name == "court_clerk_designation"
    )
    assert clerk_relation.production_ready
    assert clerk_relation.join_type == "left_outer"
    assert clerk_relation.cardinality == "many_to_one"
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    unvalidated_relations = (
        "case_consumer",
        "case_party_office",
        "party_office_instruction_address",
        "multi_office_case_case",
        "multi_office_case_address",
        "cibs_deferment_consumer",
        "cibs_withdrawal_consumer",
        "cibs_withdrawal_parent_deferment",
        "cibs_deferment_ro_user",
        "cibs_deferment_operation_unit_user",
        "cibs_withdrawal_user",
        "counsel_engagement_case",
        "counsel_engagement_advocate",
        "case_approval_case",
        "fir_detection_case",
        "direction_case_court",
        "direction_case_office",
        "direction_case_source_case",
        "direction_case_action_parent",
        "direction_case_action_office",
        "advocate_payment_advocate",
        "advocate_payment_case",
    )
    for relation_name in unvalidated_relations:
        relation = next(item for item in ORACLE_RELATIONSHIPS if item.name == relation_name)
        assert not relation.production_ready
        assert relation.join_type == "left_outer"
        assert relation.cardinality == "many_to_one"
        assert not ORACLE_SCHEMA_REGISTRY.are_related(
            relation.left_entity, relation.right_entity
        )


def test_validate_oracle_mappings_accepts_matching_metadata():
    tables = (
        _table(
            "Cases",
            ["CaseId", "CaseNo", "CaseName", "CaseType", "Status", "InstitutionDate",
             "FileNo", "DiaryNo", "Plaintiff", "Defendant", "JudgeName", "Remarks",
             "AdvocateId"],
            ["CaseId"],
        ),
        _table(
            "AdvocateInformation",
            ["AdvocateId", "AdvocateName", "AdvocateType", "Status",
             "AppointmentType", "AppointmentDate", "ExpiryDate", "OfficeId",
             "CNIC", "NTNNo", "ContactNo", "Email", "Address"],
        ),
        _table(
            "CaseProceeding",
            ["CaseProceedingId", "CaseId", "CaseNo", "DateOfHearing",
             "HearingDateStatus", "Comments"],
        ),
        _table(
            "TBL_MD_TARIFFS", ["TRF_CODE", "TRF_ABBREVIATION", "TRF_DESCRIPTION"]
        ),
        _table(
            "DirectionCases",
            ["DirectionCaseId", "FileNo", "WPNo", "Title", "CourtOrderDate",
             "ComplianceDeadline", "ReceivedOn", "NatureOfCase", "DirectionTo",
             "ComplianceStatus", "Status"],
            ["DirectionCaseId"],
        ),
        _table(
            "AdvocatePayments",
            ["PaymentId", "AdvocateId", "CaseId", "Amount", "PaymentType",
             "PaymentDate", "Status", "DispatchNo", "DispatchDate",
             "ApprovedStatus"],
            ["PaymentId"],
        ),
        _table(
            "DirectionCaseActions",
            ["ActionId", "DirectionCaseId", "ActionType", "ComplianceStatus",
             "ActionDate", "Remarks", "OfficeId"],
            ["ActionId"],
        ),
        _table(
            "TBL_CourtClerk",
            ["CourtClerkId", "CourtClerkName", "SubDivisionCode", "DesignationId",
             "UserIdRef", "MobileNo", "OfficeAddressId"],
        ),
        _table(
            "TBL_CourtClerkDesignation",
            ["CourtClerkDesignationId", "CourtClerkDesignationName"],
        ),
        _table(
            "Courts",
            ["CourtId", "CourtName", "DistrctId", "Status",
             "AddedBy", "AddedDatetime", "UpdatedBy", "UpdatedDatetime"],
        ),
        _table(
            "Offices",
            ["OfficeId", "OfficeName", "Status", "AddedBy", "AddedDatetime",
             "UpdatedBy", "UpdatedDatetime", "SubdivisionCode"],
        ),
        _table(
            "OfficeAddress",
            ["OfficeAddressId", "OfficeName", "OfficeCode", "OfficeAddress",
             "OfficePhone"],
        ),
        _table(
            "AreaOfPractice",
            ["AreaOfPracticeId", "AreaOfPracticeName", "Status"],
        ),
        _table("TBL_CUSTOMERS", ["CUSTOMERID"], ["CUSTOMERID"]),
        _table("PARTYOFFICES", ["PARTYOFFICEID"], ["PARTYOFFICEID"]),
        _table("PartyOfficeInstructions", ["InstructionId"], ["InstructionId"]),
        _table("MultiOfcCases", ["MultiOfcCaseId"], ["MultiOfcCaseId"]),
        _table("TBL_CIBS_DEFERMENTS", ["DOC_ID"], ["DOC_ID"]),
        _table("TBL_CIBS_DEFER_WITHDRAWALS", ["DOC_ID"], ["DOC_ID"]),
        _table("TBL_CIBS_USERS", ["USER_ID"], ["USER_ID"]),
        _table("CounselEngagements", ["EngagementId"], ["EngagementId"]),
        _table("CaseApproval", ["CaseApprovalId"], ["CaseApprovalId"]),
        _table("TBL_FIR_DETECTION", ["CASE_ID"], ["CASE_ID"]),
        _table("SUBDIV_HIERARCHY", ["SUBDIV_ID"], ["SUBDIV_ID"]),
    )

    assert validate_oracle_mappings(tables) == ()


def test_oracle_mapping_validation_accepts_lowercase_customer_and_party_office_metadata():
    normalized_tables = []
    for table_name, primary_key in (
        ("TBL_CUSTOMERS", ("CUSTOMERID",)),
        ("PARTYOFFICES", ("PARTYOFFICEID",)),
    ):
        table = _table(table_name, list(primary_key), list(primary_key))
        normalized_tables.append(
            OracleTable(
                name=table.name,
                columns=tuple(
                    OracleColumn(
                        column.name.lower(),
                        column.data_type,
                        column.nullable,
                    )
                    for column in table.columns
                ),
                primary_key=tuple(column.lower() for column in table.primary_key),
                foreign_keys=table.foreign_keys,
            )
        )

    errors = validate_oracle_mappings(tuple(normalized_tables))
    assert not any("TBL_CUSTOMERS" in error for error in errors)
    assert not any("PARTYOFFICES" in error for error in errors)


def test_oracle_mapping_validation_accepts_driver_normalized_cnic_name():
    table = _table("AdvocateInformation", ["AdvocateId"])
    columns = tuple(
        OracleColumn(
            "cnic" if column.name == "CNIC" else column.name,
            column.data_type,
            column.nullable,
        )
        for column in table.columns
    )
    normalized = OracleTable(
        name=table.name,
        columns=columns,
        primary_key=table.primary_key,
        foreign_keys=table.foreign_keys,
    )

    errors = validate_oracle_mappings((normalized,))
    assert not any("AdvocateInformation.CNIC" in error for error in errors)


def test_validate_oracle_mappings_rejects_physical_type_mismatch():
    tables = (
        _table(
            "Cases",
            [
                "CaseId", "CaseNo", "CaseName", "CaseType", "Status",
                "InstitutionDate", "FileNo", "DiaryNo", "Plaintiff",
                "Defendant", "JudgeName", "Remarks", "AdvocateId",
            ],
            ["CaseId"],
            {"CaseType": "VARCHAR2"},
        ),
        _table(
            "AdvocateInformation",
            [
                "AdvocateId", "AdvocateName", "AdvocateType", "Status",
                "AppointmentType", "AppointmentDate", "ExpiryDate", "OfficeId",
            ],
        ),
        _table(
            "CaseProceeding",
            [
                "CaseProceedingId", "CaseId", "CaseNo", "DateOfHearing",
                "HearingDateStatus", "Comments",
            ],
        ),
        _table(
            "DirectionCases",
            [
                "DirectionCaseId", "FileNo", "WPNo", "Title", "CourtOrderDate",
                "ComplianceDeadline", "ReceivedOn", "NatureOfCase",
                "DirectionTo", "ComplianceStatus", "Status",
            ],
            ["DirectionCaseId"],
        ),
    )

    errors = validate_oracle_mappings(tables)

    assert any(
        "Data-type mismatch for Cases.CaseType" in item for item in errors
    )


def test_validate_oracle_mappings_fails_closed_on_missing_column_and_wrong_pk():
    tables = (
        _table("Cases", ["CaseId", "CaseNo"], ["WrongId"], include_mapped=False),
        _table("AdvocateInformation", ["AdvocateId", "AdvocateName"], include_mapped=False),
        _table("CaseProceeding", ["CaseProceedingId", "CaseId"], include_mapped=False),
        _table("TBL_MD_TARIFFS", ["TRF_CODE"], include_mapped=False),
        _table(
            "DirectionCases", ["DirectionCaseId"], ["DirectionCaseId"],
            include_mapped=False,
        ),
    )

    errors = validate_oracle_mappings(tables)

    assert any("Primary-key mismatch for Cases" in item for item in errors)
    assert any("Missing mapped column: Cases.CaseName" in item for item in errors)
