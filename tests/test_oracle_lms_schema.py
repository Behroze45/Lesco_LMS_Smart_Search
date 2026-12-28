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
    logical_types = {}
    for entity in ORACLE_ENTITIES.values():
        if entity.table != name:
            continue
        for field in entity.fields.values():
            # Several logical display placeholders intentionally share a
            # physical source column. Preserve the first reviewed physical
            # type rather than allowing a later placeholder to overwrite it.
            if not field.virtual:
                logical_types.setdefault(field.column, field.data_type)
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
        "case": {"case_id", "color_code_label", "ip_address", "port", "engagement_letter_number", "fir_number", "facts_of_case", "trial_status", "accused_status", "accused_status_other", "challan_date", "conviction_date", "conviction_type", "detection_bill_amount", "detection_bill_date", "fine_amount", "imprisonment_term", "investigation_status", "instalment_amount", "instalment_count", "instalments_paid", "payment_status", "probation_fine", "recovery_remarks", "recovery_updated_at", "settled", "settlement_amount", "settlement_date", "stay_vacated_date", "added_by", "added_datetime", "advocate_id", "billing_verification", "billing_verification_date", "circle_code", "customer_id", "document_name", "document_path", "parties_info", "party_office_ids", "recovery_updated_by", "updated_by", "updated_datetime"},
        "advocate": {"father_name", "authority_name", "notification_number", "total_fee", "cnic"},
        "case_proceeding": {"case_proceeding_id", "disputed_amount", "deferred_amount", "recovered_amount", "added_by", "added_datetime", "updated_by", "updated_datetime"},
        "direction_case": {
            "direction_case_id", "time_limit", "action_by", "forwarded_details",
            "compliance_date", "remarks", "added_by", "added_datetime",
            "updated_by", "updated_datetime", "nature_of_case_label",
            "forwarded_on_label", "remarks_label",
        },
        "tariff": {"tariff_code", "tariff_id", "abbreviation", "description", "general_meter_category", "industrial_meter_category"},
        "advocate_payment": {
            "payment_id", "amount", "payment_type", "payment_date", "status",
            "dispatch_number", "dispatch_date", "approved_status",
            "advocate_id", "case_id", "diary_number", "advance_fee",
            "remaining_fee", "total_fee", "remarks", "added_by",
            "added_datetime", "updated_by", "updated_datetime",
            "monthly_status", "monthly_added_on", "monthly_payment",
            "monthly_dispatch_number", "advance_payment_label",
            "full_payment_label",
        },
        "direction_case_action": {
            "action_id", "direction_case_id", "action_type", "compliance_status",
            "action_date", "remarks", "office_id", "added_datetime", "added_by",
        },
        "court_clerk": {"court_clerk_id", "clerk_name", "subdivision_code", "designation_id", "mobile_no", "office_address_id", "user_id_ref"},
        "court_clerk_designation": {"court_clerk_designation_id", "designation_name"},
        "court": {"court_id", "category_label", "court_name", "district_id", "status", "added_by", "added_datetime", "updated_by", "updated_datetime"},
        "office": {"office_id", "office_name", "status", "subdivision_code", "added_by", "added_datetime", "updated_by", "updated_datetime"},
        "office_address": {"office_address_id", "office_name", "office_code", "office_address", "office_phone"},
        "area_of_practice": {"area_of_practice_id", "name", "status"},
        "case_approval": {"case_approval_id", "case_id", "approval_status", "requested_by", "requested_datetime", "reviewed_by", "reviewed_datetime", "review_remarks"},
        "decision": {"decision_id", "case_id", "decision_details", "added_by", "added_datetime", "updated_by", "updated_datetime"},
        "case_attachment": {"attachment_id", "case_id", "file_name", "file_path", "comments", "status", "added_by", "added_datetime"},
        "document": {"document_id", "case_id", "document_type_id", "document_name", "document_path", "status", "added_by", "updated_by", "added_datetime", "updated_datetime"},
        "document_record": {"document_id", "case_id", "document_type_id", "document_name", "document_path", "status", "added_by", "updated_by", "added_datetime", "updated_datetime", "created_at", "updated_at"},
        "legacy_document": {"document_id", "document_name", "document_details", "plaintiff", "written_statement", "comments", "reply", "applicator_of_affidevit", "power_of_atorny", "engagement_letter", "copy_of_decision", "noting_sheet", "appeal", "written_letter", "aor", "case_id", "added_by", "updated_by", "added_datetime", "updated_datetime"},
        "counsel_engagement": {"engagement_id", "case_id", "advocate_id", "engaged_on", "engaged_by", "cancelled_on", "cancelled_by", "cancel_reason", "added_datetime"},
    }
    for entity, fields in expected.items():
        assert fields.issubset(ORACLE_ENTITIES[entity].fields)

    hidden_case_ids = {
        "category", "status", "case_status_id", "nature_of_case_id",
        "nature_of_dispute_id", "subdivision_code", "circle_code",
        "advocate_id", "office_id", "court_id", "party_office_id", "added_by",
        "entered_by_user_id",
    }
    assert all(
        not ORACLE_ENTITIES["case"].fields[name].displayable
        for name in hidden_case_ids
    )
    assert all(
        field.displayable
        for entity_name, entity in ORACLE_ENTITIES.items()
        for field_name, field in entity.fields.items()
        if not (
            entity_name == "case" and field_name in hidden_case_ids
        )
        and not (entity_name == "lms_user" and field_name == "user_id")
        and not (entity_name == "proceeding_case_status" and field_name == "case_status_id")
        and not (
            entity_name == "subdivision_hierarchy"
            and field_name in {
                "subdivision_code", "division_code", "circle_code", "region_code",
            }
        )
        and not (
            entity_name == "case_proceeding" and field_name == "case_status_id"
        )
    )
    assert all(
        field.filterable
        for entity_name, entity in ORACLE_ENTITIES.items()
        if entity_name != "consumer"
        for field_name, field in entity.fields.items()
        if not field.virtual
        and not (
            entity_name == "case" and field_name == "category"
        )
    )
    assert {
        name for name, field in ORACLE_ENTITIES["consumer"].fields.items()
        if field.filterable
    } == set(ORACLE_ENTITIES["consumer"].fields)
    assert not ORACLE_ENTITIES["case"].fields["category"].filterable
    assert ORACLE_ENTITIES["case"].fields["document_path"].displayable
    assert ORACLE_ENTITIES["case"].fields["parties_info"].displayable
    assert ORACLE_ENTITIES["court_clerk"].fields["mobile_no"].displayable
    assert ORACLE_ENTITIES["office_address"].fields["office_phone"].displayable


def test_consumer_profile_mapping_covers_exact_customer_table_columns():
    entity = ORACLE_ENTITIES["consumer"]
    expected_columns = {
        "CUSTOMERID", "CUSTOMERNAME", "ADDRESS", "REFERENCENO",
        "SANCTIONEDLOAD", "TARIFF", "CONTACTNO", "FEEDERCODE",
        "FEEDERNAME", "GRIDCODE", "GRIDNAME", "SUBDIVCODE",
        "SUBDIVNAME", "DIVCODE", "DIVNAME", "CIRCODE", "CIRNAME",
        "REGCODE", "REGNAME",
    }
    assert entity.table == "TBL_CUSTOMERS"
    assert entity.key_columns == ("CUSTOMERID",)
    assert entity.key_review == "candidate_key_not_declared_primary_key"
    assert {field.column for field in entity.fields.values()} == expected_columns
    assert all(field.displayable for field in entity.fields.values())
    assert {
        name for name, field in entity.fields.items() if field.filterable
    } == set(ORACLE_ENTITIES["consumer"].fields)
    assert not any(
        item.left_entity == "consumer" or item.right_entity == "consumer"
        for item in ORACLE_RELATIONSHIPS
    )


def test_unreviewed_oracle_tables_are_explicitly_excluded():
    assert "TBL_CUSTOMERS" not in EXCLUDED_TABLES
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
        "party_office_instruction_address",
        "multi_office_case_case",
        "multi_office_case_address",
        "case_status_lookup",
        "case_nature_of_case_lookup",
        "case_nature_of_dispute_lookup",
        "case_subdivision_hierarchy",
        "case_entered_by_user",
        "proceeding_case_status_lookup",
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
    advocate_relation = next(
        item for item in ORACLE_RELATIONSHIPS if item.name == "case_advocate"
    )
    assert advocate_relation.join_type == "left_outer"
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    for relation_name in (
        "direction_case_court",
        "direction_case_office",
        "direction_case_source_case",
        "direction_case_action_parent",
        "direction_case_action_office",
        "advocate_payment_advocate",
        "advocate_payment_case",
    ):
        relation = next(
            item for item in ORACLE_RELATIONSHIPS if item.name == relation_name
        )
        assert relation.production_ready
        assert relation.join_type == "left_outer"
        assert relation.cardinality == "many_to_one"
        assert ORACLE_SCHEMA_REGISTRY.get_join_path(
            relation.left_entity, relation.right_entity
        )[0].name == relation_name


def test_party_office_mappings_cover_exact_oracle_inventory_columns():
    expected = {
        "party_office": {
            "PARTYOFFICEID", "PARTYOFFICENAME", "SOURCEOFFICEID", "STATUS",
            "CREATED_AT", "UPDATED_AT", "CIR_CODE", "DIV_CODE", "SUBDIV_CODE",
        },
        "party_office_instruction": {
            "InstructionId", "OfficeAddressId", "InstructionText", "Status",
            "AddedBy", "AddedDatetime", "UpdatedBy", "UpdatedDatetime",
        },
        "multi_office_case": {
            "MultiOfcCaseId", "CaseId", "OfficeAddressId", "CreatedAt",
        },
    }
    for entity_name, columns in expected.items():
        mapping = ORACLE_ENTITIES[entity_name]
        assert {field.column for field in mapping.fields.values()} == columns
        assert all(
            field.displayable and (field.filterable or field.virtual)
            for field in mapping.fields.values()
        )

    assert ORACLE_ENTITIES["party_office"].fields["hierarchy_label"].virtual
    assert not ORACLE_ENTITIES["party_office"].fields["hierarchy_label"].filterable
    assert ORACLE_ENTITIES["party_office"].fields["instructions_label"].virtual
    assert not ORACLE_ENTITIES["party_office"].fields["instructions_label"].filterable
    assert ORACLE_ENTITIES["party_office"].fields["status"].data_type == "text"
    assert ORACLE_ENTITIES["party_office"].fields["created_at"].data_type == "date"
    assert ORACLE_ENTITIES["party_office_instruction"].fields[
        "instruction_text"
    ].data_type == "text"
    assert ORACLE_ENTITIES["party_office_instruction"].fields[
        "added_datetime"
    ].data_type == "date"
    assert ORACLE_ENTITIES["multi_office_case"].fields["created_at"].data_type == "date"

    # SOURCEOFFICEID has a unique constraint, but no FK in the supplied
    # dictionary metadata; it must not become an inferred join.
    assert not any(
        item.left_entity == "party_office" or item.right_entity == "party_office"
        for item in ORACLE_RELATIONSHIPS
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
        _table("TBL_CUSTOMERS", ["CUSTOMERID"], ["CUSTOMERID"]),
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
            "PARTYOFFICES",
            [
                "PARTYOFFICEID", "PARTYOFFICENAME", "SOURCEOFFICEID", "STATUS",
                "CREATED_AT", "UPDATED_AT", "CIR_CODE", "DIV_CODE", "SUBDIV_CODE",
            ],
            ["PARTYOFFICEID"],
            {"STATUS": "CHAR", "CREATED_AT": "TIMESTAMP(6)", "UPDATED_AT": "TIMESTAMP(6)"},
        ),
        _table(
            "PartyOfficeInstructions",
            [
                "InstructionId", "OfficeAddressId", "InstructionText", "Status",
                "AddedBy", "AddedDatetime", "UpdatedBy", "UpdatedDatetime",
            ],
            ["InstructionId"],
            {"InstructionText": "NVARCHAR2", "AddedDatetime": "TIMESTAMP(6)", "UpdatedDatetime": "TIMESTAMP(6)"},
        ),
        _table(
            "MultiOfcCases",
            ["MultiOfcCaseId", "CaseId", "OfficeAddressId", "CreatedAt"],
            ["MultiOfcCaseId"],
        ),
        _table(
            "CaseAttachments",
            ["AttachmentId", "CaseId", "FileName", "FilePath", "Comments", "Status", "AddedBy", "AddedDatetime"],
            ["AttachmentId"],
        ),
        _table(
            "Documents",
            ["DocumentId", "CaseId", "DocumentTypeId", "DocumentName", "DocumentPath", "Status", "AddedBy", "AddedDatetime", "UpdatedBy", "UpdatedDatetime"],
        ),
        _table(
            "DOCUMENTS",
            ["DOCUMENTID", "CASEID", "DOCUMENTTYPEID", "DOCUMENTNAME", "DOCUMENTPATH", "STATUS", "ADDEDBY", "ADDEDDATETIME", "UPDATEDBY", "UPDATEDDATETIME", "CREATED_AT", "UPDATED_AT"],
            ["DOCUMENTID"],
            {"DOCUMENTTYPEID": "CHAR", "STATUS": "CHAR", "CREATED_AT": "TIMESTAMP(6)", "UPDATED_AT": "TIMESTAMP(6)"},
        ),
        _table(
            "CounselEngagements",
            ["EngagementId", "CaseId", "AdvocateId", "EngagedOn", "EngagedBy", "CancelledOn", "CancelledBy", "CancelReason", "AddedDatetime"],
            ["EngagementId"],
            {"EngagedOn": "DATE", "CancelledOn": "DATE", "AddedDatetime": "DATE"},
        ),
        _table(
            "DOCUMENTSOLD",
            ["DOCUMENTID", "DOCUMENTNAME", "DOCUMENTDETAILS", "PLAINTIFF", "WRITTENSTATEMENT", "COMMENTS", "REPLY", "APPLICATOROFAFFIDEVIT", "POWEROFATORNY", "ENGAGEEMNTLETTER", "COPYOFDECISION", "NOTINGSHEET", "APPEAL", "WRITTENLETTER", "AOR", "CASEID", "ADDEDBY", "ADDEDDATETIME", "UPDATEDBY", "UPDATEDDATETIME"],
            type_overrides={"DOCUMENTDETAILS": "CLOB", "WRITTENSTATEMENT": "NCLOB", "COMMENTS": "NCLOB", "REPLY": "NCLOB", "APPLICATOROFAFFIDEVIT": "NCLOB", "POWEROFATORNY": "NCLOB", "ENGAGEEMNTLETTER": "NCLOB", "COPYOFDECISION": "NCLOB", "NOTINGSHEET": "NCLOB", "APPEAL": "NCLOB", "WRITTENLETTER": "NCLOB", "AOR": "NCLOB"},
        ),
        _table(
            "AreaOfPractice",
            ["AreaOfPracticeId", "AreaOfPracticeName", "Status"],
        ),
        _table(
            "TBL_SUBDIV_HIERARCHY",
            ["SUBDIV_CODE", "SUBDIV_NAME", "DIV_CODE", "DIV_NAME",
             "CIR_CODE", "CIR_NAME", "REG_CODE", "REG_NAME"],
        ),
        _table("Users", ["UserId", "UserName"], ["UserId"]),
        _table(
            "CaseStatus",
            ["CaseStatusId", "CaseStatusName", "Status"],
            ["CaseStatusId"],
        ),
        _table(
            "NatureOfCase",
            ["NatureOfCaseId", "NatureOfCaseName", "CaseTypeId", "Status"],
            ["NatureOfCaseId"],
        ),
        _table(
            "NatureOfDispute",
            ["NatureOfDisputeId", "NatureOfDisputeName", "CaseTypeId", "Status"],
            ["NatureOfDisputeId"],
        ),
        _table(
            "CaseApproval",
            ["CaseApprovalId", "CaseId", "ApprovalStatus", "RequestedBy", "RequestedDatetime",
             "ReviewedBy", "ReviewedDatetime", "ReviewRemarks"],
            ["CaseApprovalId"],
        ),
        _table(
            "Decisions",
            ["DecisionId", "CaseId", "DecisionDetails", "AddedBy", "AddedDatetime",
             "UpdatedBy", "UpdatedDatetime"],
            type_overrides={"DecisionDetails": "CLOB"},
        ),
    )

    assert validate_oracle_mappings(tables) == ()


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
            {"CaseNo": "NUMBER"},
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
        "Data-type mismatch for Cases.CaseNo" in item for item in errors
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


def test_decisions_mapping_covers_all_verified_columns_and_read_only_rowid_key():
    entity = ORACLE_ENTITIES["decision"]
    assert entity.table == "Decisions"
    assert entity.key_columns == ("ROWID",)
    assert entity.key_review == "oracle_rowid_pseudocolumn_read_only"
    assert {field.column for field in entity.fields.values()} == {
        "DecisionId", "CaseId", "DecisionDetails", "AddedBy",
        "AddedDatetime", "UpdatedBy", "UpdatedDatetime",
    }
    assert entity.fields["decision_details"].data_type == "text"
    assert all(field.displayable and field.filterable for field in entity.fields.values())
    assert entity.fields["added_datetime"].sortable
    assert entity.fields["updated_datetime"].sortable
    assert not any(
        {relationship.left_entity, relationship.right_entity}
        == {"case", "decision"}
        for relationship in ORACLE_RELATIONSHIPS
    )


def test_case_approval_mapping_covers_all_verified_columns_and_declared_key():
    entity = ORACLE_ENTITIES["case_approval"]
    assert entity.table == "CaseApproval"
    assert entity.key_columns == ("CaseApprovalId",)
    assert entity.key_review == "declared_primary_key"
    assert {field.column for field in entity.fields.values()} == {
        "CaseApprovalId", "CaseId", "ApprovalStatus", "RequestedBy",
        "RequestedDatetime", "ReviewedBy", "ReviewedDatetime", "ReviewRemarks",
    }
    assert all(field.displayable and field.filterable for field in entity.fields.values())
    assert entity.fields["approval_status"].sortable
    assert entity.fields["requested_datetime"].sortable
    assert entity.fields["reviewed_datetime"].sortable
    assert not any(
        {relationship.left_entity, relationship.right_entity}
        == {"case", "case_approval"}
        for relationship in ORACLE_RELATIONSHIPS
    )


def test_case_detail_lookup_entities_cover_verified_columns_and_keys():
    expected = {
        "case_status": {
            "table": "CaseStatus",
            "key": ("CaseStatusId",),
            "fields": {"case_status_id", "case_status_name", "status"},
        },
        "nature_of_case": {
            "table": "NatureOfCase",
            "key": ("NatureOfCaseId",),
            "fields": {"nature_of_case_id", "nature_of_case_name", "case_type_id", "status"},
        },
        "nature_of_dispute": {
            "table": "NatureOfDispute",
            "key": ("NatureOfDisputeId",),
            "fields": {"nature_of_dispute_id", "nature_of_dispute_name", "case_type_id", "status"},
        },
    }
    for entity_name, details in expected.items():
        entity = ORACLE_ENTITIES[entity_name]
        assert entity.table == details["table"]
        assert entity.key_columns == details["key"]
        assert entity.key_review == "candidate_key_live_validated_unique"
        assert set(entity.fields) == details["fields"]
        assert all(field.displayable and field.filterable for field in entity.fields.values())


def test_case_detail_lookup_relationships_are_live_approved_left_joins():
    from app.database.oracle_lms_schema import ORACLE_RELATIONSHIPS
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    expected = {
        "case_status_lookup": ("case", "CaseStatusId", "case_status", "CaseStatusId"),
        "case_nature_of_case_lookup": ("case", "NatureOfCaseId", "nature_of_case", "NatureOfCaseId"),
        "case_nature_of_dispute_lookup": ("case", "NatureOfDisputeId", "nature_of_dispute", "NatureOfDisputeId"),
    }
    by_name = {relationship.name: relationship for relationship in ORACLE_RELATIONSHIPS}
    for name, columns in expected.items():
        relationship = by_name[name]
        assert (
            relationship.left_entity,
            relationship.left_column,
            relationship.right_entity,
            relationship.right_column,
        ) == columns
        assert relationship.cardinality == "many_to_one"
        assert relationship.join_type == "left_outer"
        assert relationship.production_ready
        assert ORACLE_SCHEMA_REGISTRY.get_join_path("case", columns[2])[0].name == name


def test_oracle_mapping_validation_accepts_lowercase_driver_normalized_names():
    normalized_tables = []
    for entity_name in ("case", "advocate"):
        entity = ORACLE_ENTITIES[entity_name]
        columns = {}
        for field in entity.fields.values():
            columns.setdefault(field.column.casefold(), field.data_type)
        columns.update({key.casefold(): "numeric" for key in entity.key_columns})
        normalized_tables.append(
            OracleTable(
                name=entity.table.lower(),
                columns=tuple(
                    OracleColumn(
                        name,
                        {"text": "VARCHAR2", "numeric": "NUMBER", "date": "DATE"}[
                            data_type
                        ],
                        True,
                    )
                    for name, data_type in columns.items()
                ),
                primary_key=(
                    tuple(key.lower() for key in entity.key_columns)
                    if entity.key_review == "declared_primary_key" else ()
                ),
                foreign_keys=(),
            )
        )

    errors = validate_oracle_mappings(tuple(normalized_tables))
    expected_prefixes = (
        "Missing mapped table: Cases",
        "Missing mapped table: AdvocateInformation",
        "Primary-key mismatch for Cases",
        "Missing key column: Cases.",
        "Missing join column: Cases.",
        "Missing join column: AdvocateInformation.",
    )
    assert not any(item.startswith(expected_prefixes) for item in errors)


def test_oracle_mapping_validation_does_not_conflate_quoted_mixed_case_tables():
    quoted_documents = _table("Documents", ["DocumentId"])
    errors = validate_oracle_mappings((quoted_documents,))
    assert "Missing mapped table: DOCUMENTS" in errors


def test_consumer_customer_id_is_not_misrepresented_as_declared_primary_key():
    consumer = ORACLE_ENTITIES["consumer"]
    assert consumer.key_columns == ("CUSTOMERID",)
    assert consumer.key_review == "candidate_key_not_declared_primary_key"


def test_court_and_document_status_use_live_oracle_datatypes():
    assert ORACLE_ENTITIES["court"].fields["status"].data_type == "numeric"
    assert ORACLE_ENTITIES["document"].fields["status"].data_type == "numeric"
    assert ORACLE_ENTITIES["document_record"].fields["status"].data_type == "text"


def test_inspect_oracle_schema_prefers_exact_quoted_name_over_uppercase_object(
    monkeypatch,
):
    from types import SimpleNamespace

    from app.database.oracle_metadata import inspect_oracle_schema

    class Inspector:
        def get_table_names(self, schema=None):
            return ["courts", "Courts"]

        def get_columns(self, table_name, schema=None):
            return [
                {"name": "CourtId", "type": "NUMBER", "nullable": False},
                {
                    "name": "Status",
                    "type": "NUMBER" if table_name == "Courts" else "CHAR",
                    "nullable": True,
                },
            ]

        def get_pk_constraint(self, table_name, schema=None):
            return {"constrained_columns": ["CourtId"]}

        def get_foreign_keys(self, table_name, schema=None):
            return []

    monkeypatch.setattr(
        "app.database.oracle_metadata.inspect", lambda _engine: Inspector()
    )
    engine = SimpleNamespace(dialect=SimpleNamespace(name="oracle"))

    tables = inspect_oracle_schema(engine, schema="LMS", table_names=("Courts",))
    assert len(tables) == 1
    assert tables[0].name == "Courts"
    assert next(column for column in tables[0].columns if column.name == "Status").data_type == "NUMBER"


def test_inspect_oracle_schema_resolves_uppercase_unquoted_name_to_lowercase(
    monkeypatch,
):
    from types import SimpleNamespace

    from app.database.oracle_metadata import inspect_oracle_schema

    class Inspector:
        def get_table_names(self, schema=None):
            return ["documents", "Documents"]

        def get_columns(self, table_name, schema=None):
            return [{"name": "DOCUMENTID", "type": "NUMBER", "nullable": False}]

        def get_pk_constraint(self, table_name, schema=None):
            return {"constrained_columns": ["DOCUMENTID"]}

        def get_foreign_keys(self, table_name, schema=None):
            return []

    monkeypatch.setattr(
        "app.database.oracle_metadata.inspect", lambda _engine: Inspector()
    )
    engine = SimpleNamespace(dialect=SimpleNamespace(name="oracle"))

    tables = inspect_oracle_schema(
        engine, schema="LMS", table_names=("DOCUMENTS",)
    )
    assert len(tables) == 1
    assert tables[0].name == "documents"


def test_resolve_oracle_table_name_matches_sqlalchemy_oracle_normalization():
    from app.database.oracle_metadata import resolve_oracle_table_name

    assert resolve_oracle_table_name(
        "TBL_SUBDIV_HIERARCHY", ["tbl_subdiv_hierarchy"]
    ) == "tbl_subdiv_hierarchy"
    assert resolve_oracle_table_name(
        "AdvocateInformation", ["advocateinformation"]
    ) == "advocateinformation"
    assert resolve_oracle_table_name(
        "Courts", ["courts", "Courts"]
    ) == "Courts"
    assert resolve_oracle_table_name(
        "DOCUMENTS", ["documents", "Documents"]
    ) == "documents"


def test_resolve_oracle_table_name_fails_closed_on_ambiguous_mixed_case_names():
    from app.database.oracle_metadata import resolve_oracle_table_name

    assert resolve_oracle_table_name(
        "Documents", ["documents", "DOCUMENTS"]
    ) is None
    assert resolve_oracle_table_name(
        "UNKNOWN_TABLE", ["cases", "advocateinformation"]
    ) is None


def test_every_reviewed_entity_has_a_reflected_name_resolution_path():
    from app.database.oracle_lms_schema import ORACLE_ENTITIES
    from app.database.oracle_metadata import resolve_oracle_table_name

    for entity_name, entity in ORACLE_ENTITIES.items():
        reflected = resolve_oracle_table_name(
            entity.table, [entity.table.lower()]
        )
        assert reflected == entity.table.lower(), entity_name
