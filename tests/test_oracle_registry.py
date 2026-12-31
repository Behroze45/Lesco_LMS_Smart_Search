import pytest

from app.schema_registry.oracle_registry import (
    ORACLE_SCHEMA_REGISTRY,
    ORACLE_SEARCHABLE_ENTITIES,
    build_oracle_schema_registry,
)
from app.schema_registry.registry import SCHEMA_REGISTRY
from app.search.schemas import FieldReference, ResultTablePlan
from app.search.validator import validate_result_table


def test_oracle_registry_is_separate_from_development_registry():
    assert set(SCHEMA_REGISTRY.entities) == {"case", "advocate", "consumer"}
    assert set(ORACLE_SCHEMA_REGISTRY.entities) == {
        "case",
        "advocate",
        "consumer",
        "case_proceeding",
        "advocate_payment",
        "direction_case",
        "tariff",
        "direction_case_action",
        "court_clerk",
        "court_clerk_designation",
        "court",
        "office",
        "office_address",
        "area_of_practice",
        "party_office",
        "party_office_instruction",
        "multi_office_case",
        "case_attachment",
        "document",
        "document_record",
        "legacy_document",
        "counsel_engagement",
        "case_approval",
        "decision",
        "case_status",
        "nature_of_case",
        "nature_of_dispute",
        "subdivision_hierarchy",
        "lms_user",
        "proceeding_case_status",
    }



def test_only_original_lms_screens_and_reports_are_searchable_base_entities():
    assert ORACLE_SEARCHABLE_ENTITIES == {
        "case",
        "advocate",
        "consumer",
        "case_proceeding",
        "direction_case",
        "court_clerk",
        "court",
        "office",
        "party_office",
    }
    assert not {
        "case_attachment",
        "document",
        "document_record",
        "legacy_document",
        "party_office_instruction",
        "direction_case_action",
        "office_address",
        "subdivision_hierarchy",
    }.intersection(ORACLE_SEARCHABLE_ENTITIES)



@pytest.mark.parametrize(
    "entity_name",
    (
        "case_attachment",
        "document",
        "document_record",
        "legacy_document",
        "party_office_instruction",
        "direction_case_action",
        "office_address",
        "subdivision_hierarchy",
    ),
)
def test_supporting_oracle_entities_cannot_be_result_table_bases(entity_name):
    entity = ORACLE_SCHEMA_REGISTRY.get_entity(entity_name)
    field_name = next(
        name for name, definition in entity.fields.items() if definition.displayable
    )
    table = ResultTablePlan(
        title="Supporting data",
        base_entity=entity_name,
        columns=[FieldReference(entity=entity_name, field=field_name)],
    )

    with pytest.raises(ValueError, match="supporting data"):
        validate_result_table(table)



def test_oracle_result_base_policy_allows_only_search_screens_and_named_report_grain():
    from app.schema_registry.oracle_registry import is_oracle_search_result_base

    assert is_oracle_search_result_base("case", "Case Search")
    assert is_oracle_search_result_base("case_proceeding", "Daily Diary")
    assert is_oracle_search_result_base("advocate_payment", "Monthly Payments Due")
    assert not is_oracle_search_result_base("advocate_payment", "Advocate Directory")
    assert not is_oracle_search_result_base("tariff", "Tariff")
    assert not is_oracle_search_result_base("counsel_engagement", "Counsel-wise Report")


def test_document_metadata_stays_on_its_original_parent_entities():
    for entity_name in ("case", "advocate"):
        for field_name in ("document_name", "document_path"):
            field = ORACLE_SCHEMA_REGISTRY.get_field(entity_name, field_name)
            assert field.displayable
            assert field.filterable
            assert not field.virtual
    assert "document" not in ORACLE_SEARCHABLE_ENTITIES
    assert "case_attachment" not in ORACLE_SEARCHABLE_ENTITIES


def test_oracle_consumer_registry_uses_reviewed_customer_table_and_fields():
    consumer = ORACLE_SCHEMA_REGISTRY.get_entity("consumer")
    assert consumer.physical_table == "TBL_CUSTOMERS"
    assert consumer.key_columns == ("CUSTOMERID",)
    assert consumer.key_review == "declared_primary_key"
    assert ORACLE_SCHEMA_REGISTRY.get_field(
        "consumer", "reference_number"
    ).physical_column == "REFERENCENO"
    assert ORACLE_SCHEMA_REGISTRY.get_field(
        "consumer", "customer_name"
    ).displayable
    assert ORACLE_SCHEMA_REGISTRY.get_field(
        "consumer", "customer_name"
    ).filterable
    assert not ORACLE_SCHEMA_REGISTRY.are_related("consumer", "case")


def test_oracle_registry_preserves_exact_physical_table_and_key_metadata():
    case = ORACLE_SCHEMA_REGISTRY.get_entity("case")
    advocate = ORACLE_SCHEMA_REGISTRY.get_entity("advocate")
    proceeding = ORACLE_SCHEMA_REGISTRY.get_entity("case_proceeding")

    assert case.physical_table == "Cases"
    assert case.key_columns == ("CaseId",)
    assert case.key_review == "declared_primary_key"
    assert advocate.physical_table == "AdvocateInformation"
    assert advocate.key_columns == ("AdvocateId",)
    assert advocate.key_review == "candidate_key_not_declared_primary_key"
    assert proceeding.physical_table == "CaseProceeding"
    tariff = ORACLE_SCHEMA_REGISTRY.get_entity("tariff")
    assert tariff.physical_table == "TBL_MD_TARIFFS"
    assert tariff.key_columns == ("TRF_CODE",)
    assert tariff.key_review == "candidate_key_live_validated_unique"
    payment = ORACLE_SCHEMA_REGISTRY.get_entity("advocate_payment")
    assert payment.physical_table == "AdvocatePayments"
    assert payment.key_columns == ("PaymentId",)
    assert payment.key_review == "declared_primary_key"
    action = ORACLE_SCHEMA_REGISTRY.get_entity("direction_case_action")
    assert action.physical_table == "DirectionCaseActions"
    assert action.key_columns == ("ActionId",)
    assert action.key_review == "declared_primary_key"
    clerk = ORACLE_SCHEMA_REGISTRY.get_entity("court_clerk")
    assert clerk.physical_table == "TBL_CourtClerk"
    assert clerk.key_columns == ("CourtClerkId",)
    designation = ORACLE_SCHEMA_REGISTRY.get_entity("court_clerk_designation")
    assert designation.physical_table == "TBL_CourtClerkDesignation"
    court = ORACLE_SCHEMA_REGISTRY.get_entity("court")
    assert court.physical_table == "Courts"
    assert court.key_columns == ("CourtId",)
    assert court.key_review == "candidate_key_live_validated_unique"
    office = ORACLE_SCHEMA_REGISTRY.get_entity("office")
    assert office.physical_table == "Offices"
    assert office.key_columns == ("OfficeId",)
    assert office.key_review == "candidate_key_live_validated_unique"
    office_address = ORACLE_SCHEMA_REGISTRY.get_entity("office_address")
    assert office_address.physical_table == "OfficeAddress"
    assert office_address.key_columns == ("OfficeAddressId",)
    assert office_address.key_review == "candidate_key_live_validated_unique"
    attachment = ORACLE_SCHEMA_REGISTRY.get_entity("case_attachment")
    assert attachment.physical_table == "CaseAttachments"
    assert attachment.key_columns == ("AttachmentId",)
    document = ORACLE_SCHEMA_REGISTRY.get_entity("document")
    assert document.physical_table == "Documents"
    assert document.key_columns == ("DocumentId",)
    assert document.key_review == "candidate_key_live_validated_unique"
    document_record = ORACLE_SCHEMA_REGISTRY.get_entity("document_record")
    assert document_record.physical_table == "DOCUMENTS"
    assert document_record.key_columns == ("DOCUMENTID",)
    legacy_document = ORACLE_SCHEMA_REGISTRY.get_entity("legacy_document")
    assert legacy_document.physical_table == "DOCUMENTSOLD"
    assert legacy_document.key_columns == ("ROWID",)
    assert legacy_document.key_review == "oracle_rowid_pseudocolumn_read_only"
    engagement = ORACLE_SCHEMA_REGISTRY.get_entity("counsel_engagement")
    assert engagement.physical_table == "CounselEngagements"
    assert engagement.key_columns == ("EngagementId",)
    assert engagement.key_review == "declared_primary_key"
    practice = ORACLE_SCHEMA_REGISTRY.get_entity("area_of_practice")
    assert practice.physical_table == "AreaOfPractice"
    assert practice.key_columns == ("AreaOfPracticeId",)
    assert practice.key_review == "candidate_key_live_validated_unique"
    decision = ORACLE_SCHEMA_REGISTRY.get_entity("decision")
    assert decision.physical_table == "Decisions"
    assert decision.key_columns == ("ROWID",)
    assert decision.key_review == "oracle_rowid_pseudocolumn_read_only"
    approval = ORACLE_SCHEMA_REGISTRY.get_entity("case_approval")
    assert approval.physical_table == "CaseApproval"
    assert approval.key_columns == ("CaseApprovalId",)
    assert approval.key_review == "declared_primary_key"


def test_oracle_registry_retains_logical_to_physical_column_mapping():
    decision_details = ORACLE_SCHEMA_REGISTRY.get_field(
        "decision", "decision_details"
    )
    assert decision_details.physical_column == "DecisionDetails"
    assert decision_details.displayable and decision_details.filterable
    approval_status = ORACLE_SCHEMA_REGISTRY.get_field(
        "case_approval", "approval_status"
    )
    assert approval_status.physical_column == "ApprovalStatus"
    assert approval_status.displayable and approval_status.filterable
    review_remarks = ORACLE_SCHEMA_REGISTRY.get_field(
        "case_approval", "review_remarks"
    )
    assert review_remarks.physical_column == "ReviewRemarks"
    assert review_remarks.displayable and review_remarks.filterable
    case_number = ORACLE_SCHEMA_REGISTRY.get_field("case", "case_number")

    assert case_number.name == "case_number"
    assert case_number.physical_column == "CaseNo"
    assert case_number.displayable
    assert case_number.filterable
    tariff_code = ORACLE_SCHEMA_REGISTRY.get_field("tariff", "tariff_code")
    assert tariff_code.physical_column == "TRF_CODE"
    assert tariff_code.displayable and tariff_code.filterable
    payment_amount = ORACLE_SCHEMA_REGISTRY.get_field(
        "advocate_payment", "amount"
    )
    assert payment_amount.physical_column == "Amount"
    assert payment_amount.displayable and payment_amount.filterable
    action_type = ORACLE_SCHEMA_REGISTRY.get_field(
        "direction_case_action", "action_type"
    )
    assert action_type.physical_column == "ActionType"
    assert action_type.displayable and action_type.filterable
    direction_case_id = ORACLE_SCHEMA_REGISTRY.get_field(
        "direction_case_action", "direction_case_id"
    )
    assert direction_case_id.physical_column == "DirectionCaseId"
    assert direction_case_id.displayable and direction_case_id.filterable
    action_timestamp = ORACLE_SCHEMA_REGISTRY.get_field(
        "direction_case_action", "added_datetime"
    )
    assert action_timestamp.physical_column == "AddedDatetime"
    assert action_timestamp.displayable and action_timestamp.filterable
    clerk_name = ORACLE_SCHEMA_REGISTRY.get_field("court_clerk", "clerk_name")
    assert clerk_name.physical_column == "CourtClerkName"
    assert clerk_name.displayable and clerk_name.filterable
    designation_name = ORACLE_SCHEMA_REGISTRY.get_field(
        "court_clerk_designation", "designation_name"
    )
    assert designation_name.physical_column == "CourtClerkDesignationName"
    court_name = ORACLE_SCHEMA_REGISTRY.get_field("court", "court_name")
    assert court_name.physical_column == "CourtName"
    assert court_name.displayable and court_name.filterable
    district_id = ORACLE_SCHEMA_REGISTRY.get_field("court", "district_id")
    assert district_id.physical_column == "DistrctId"
    office_name = ORACLE_SCHEMA_REGISTRY.get_field("office", "office_name")
    assert office_name.physical_column == "OfficeName"
    assert office_name.displayable and office_name.filterable
    address_text = ORACLE_SCHEMA_REGISTRY.get_field(
        "office_address", "office_address"
    )
    assert address_text.physical_column == "OfficeAddress"
    assert address_text.displayable and address_text.filterable
    practice_name = ORACLE_SCHEMA_REGISTRY.get_field(
        "area_of_practice", "name"
    )
    assert practice_name.physical_column == "AreaOfPracticeName"
    assert practice_name.displayable and practice_name.filterable
    practice_status = ORACLE_SCHEMA_REGISTRY.get_field(
        "area_of_practice", "status"
    )
    assert practice_status.physical_column == "Status"
    engagement_date = ORACLE_SCHEMA_REGISTRY.get_field(
        "counsel_engagement", "engaged_on"
    )
    assert engagement_date.physical_column == "EngagedOn"
    assert engagement_date.displayable and engagement_date.filterable
    assert engagement_date.sortable
    engaged_by = ORACLE_SCHEMA_REGISTRY.get_field("counsel_engagement", "engaged_by")
    cancelled_by = ORACLE_SCHEMA_REGISTRY.get_field("counsel_engagement", "cancelled_by")
    cancel_reason = ORACLE_SCHEMA_REGISTRY.get_field("counsel_engagement", "cancel_reason")
    assert engaged_by.physical_column == "EngagedBy"
    assert cancelled_by.physical_column == "CancelledBy"
    assert cancel_reason.physical_column == "CancelReason"
    assert all(field.displayable and field.filterable for field in (
        engaged_by, cancelled_by, cancel_reason
    ))
    legacy_clob = ORACLE_SCHEMA_REGISTRY.get_field(
        "legacy_document", "written_statement"
    )
    assert legacy_clob.physical_column == "WRITTENSTATEMENT"
    assert legacy_clob.displayable and legacy_clob.filterable


def test_oracle_registry_activates_only_live_approved_relationships():
    registry = build_oracle_schema_registry()

    assert registry.relationships == frozenset({
        frozenset({"case", "advocate"}),
        frozenset({"case", "case_proceeding"}),
        frozenset({"court_clerk", "court_clerk_designation"}),
        frozenset({"direction_case", "court"}),
        frozenset({"direction_case", "office"}),
        frozenset({"direction_case", "case"}),
        frozenset({"direction_case_action", "direction_case"}),
        frozenset({"direction_case_action", "office"}),
        frozenset({"advocate_payment", "advocate"}),
        frozenset({"advocate_payment", "case"}),
        frozenset({"party_office_instruction", "office_address"}),
        frozenset({"multi_office_case", "case"}),
        frozenset({"multi_office_case", "office_address"}),
        frozenset({"case", "case_status"}),
        frozenset({"case", "nature_of_case"}),
        frozenset({"case", "nature_of_dispute"}),
        frozenset({"case", "subdivision_hierarchy"}),
        frozenset({"case", "lms_user"}),
        frozenset({"case_proceeding", "proceeding_case_status"}),
    })
    for relationship in registry.relationship_definitions.values():
        assert relationship.approved
        assert relationship.evidence
        assert registry.are_related(
            relationship.left_entity, relationship.right_entity
        )


def test_oracle_registry_rejects_unknown_entities_and_fields():
    consumer = ORACLE_SCHEMA_REGISTRY.get_entity("consumer")
    assert consumer.physical_table == "TBL_CUSTOMERS"

    try:
        ORACLE_SCHEMA_REGISTRY.get_entity("unreviewed_entity")
    except ValueError as error:
        assert "Unsupported LMS entity" in str(error)
    else:
        raise AssertionError("Unmapped Oracle entity was accepted")

    try:
        ORACLE_SCHEMA_REGISTRY.get_field("case", "password")
    except ValueError as error:
        assert "Unknown LMS field" in str(error)
    else:
        raise AssertionError("Unknown Oracle field was accepted")


def test_oracle_registry_retains_and_activates_reviewed_relationships():
    registry = build_oracle_schema_registry()

    case_advocate = registry.get_relationship("case_advocate")
    assert case_advocate.left_entity == "case"
    assert case_advocate.left_column == "AdvocateId"
    assert case_advocate.right_entity == "advocate"
    assert case_advocate.right_column == "AdvocateId"
    assert case_advocate.cardinality == "many_to_one"
    assert case_advocate.join_type == "left_outer"
    assert case_advocate.evidence
    assert case_advocate.approved
    assert registry.get_join_path("case", "advocate")[0] == case_advocate

    case_proceedings = registry.get_relationship("case_proceedings")
    assert case_proceedings.left_entity == "case"
    assert case_proceedings.left_column == "CaseId"
    assert case_proceedings.right_entity == "case_proceeding"
    assert case_proceedings.right_column == "CaseId"
    assert case_proceedings.cardinality == "one_to_many"
    assert case_proceedings.join_type == "inner"
    assert case_proceedings.evidence
    assert case_proceedings.approved
    assert registry.get_join_path("case", "case_proceeding")[0] == case_proceedings

    clerk_designation = registry.get_relationship("court_clerk_designation")
    assert clerk_designation.left_entity == "court_clerk"
    assert clerk_designation.left_column == "DesignationId"
    assert clerk_designation.right_entity == "court_clerk_designation"
    assert clerk_designation.right_column == "CourtClerkDesignationId"
    assert clerk_designation.cardinality == "many_to_one"
    assert clerk_designation.join_type == "left_outer"
    assert clerk_designation.evidence
    assert clerk_designation.approved
    assert registry.get_join_path(
        "court_clerk", "court_clerk_designation"
    )[0] == clerk_designation

    assert set(registry.relationship_definitions) == {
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


def test_case_detail_lookup_registry_metadata_and_labels():
    expected = {
        "case_status": ("CaseStatus", "CaseStatusId", "CaseStatusName"),
        "nature_of_case": ("NatureOfCase", "NatureOfCaseId", "NatureOfCaseName"),
        "nature_of_dispute": ("NatureOfDispute", "NatureOfDisputeId", "NatureOfDisputeName"),
    }
    for entity_name, (table, key, label_column) in expected.items():
        entity = ORACLE_SCHEMA_REGISTRY.get_entity(entity_name)
        assert entity.physical_table == table
        assert entity.key_columns == (key,)
        assert entity.key_review == "candidate_key_live_validated_unique"
        label_field = {
            "case_status": "case_status_name",
            "nature_of_case": "nature_of_case_name",
            "nature_of_dispute": "nature_of_dispute_name",
        }[entity_name]
        field = ORACLE_SCHEMA_REGISTRY.get_field(entity_name, label_field)
        assert field.physical_column == label_column
        assert field.displayable and field.filterable
