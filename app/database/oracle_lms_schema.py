"""Reviewed, fail-closed mappings for the LMS Oracle test schema.

Only explicitly listed columns may be exposed to Smart Search. Physical Oracle
identifiers preserve their exact quoted/mixed-case spelling. This manifest is
metadata only; it does not execute queries or imply that unverified joins are
safe for production.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from app.database.oracle_metadata import OracleTable


@dataclass(frozen=True, slots=True)
class OracleFieldMapping:
    """Logical search field mapped to one reviewed physical Oracle column."""

    column: str
    label: str
    data_type: str
    displayable: bool = True
    filterable: bool = True
    sortable: bool = False


@dataclass(frozen=True, slots=True)
class OracleEntityMapping:
    """Reviewed Oracle table mapping for a logical LMS entity."""

    entity: str
    table: str
    key_columns: tuple[str, ...]
    key_review: str
    fields: Mapping[str, OracleFieldMapping]
    schema: str | None = None


@dataclass(frozen=True, slots=True)
class OracleRelationshipMapping:
    """Explicit join mapping; confidence describes the evidence, not a FK."""

    name: str
    left_entity: str
    left_column: str
    right_entity: str
    right_column: str
    cardinality: str
    join_type: str
    evidence: str
    production_ready: bool = False


def _fields(**items: OracleFieldMapping) -> Mapping[str, OracleFieldMapping]:
    return MappingProxyType(dict(items))


# Primary keys remain internal identity columns. Other reviewed business,
# contact, financial, document and audit fields remain available to Smart Search;
# sensitive query values are masked before the LLM and restored only in Python.
ORACLE_ENTITIES: Mapping[str, OracleEntityMapping] = MappingProxyType({
    "tariff": OracleEntityMapping(
        entity="tariff",
        table="TBL_MD_TARIFFS",
        key_columns=("TRF_CODE",),
        key_review="candidate_key_live_validated_unique",
        schema="AMS",
        fields=_fields(
            tariff_code=OracleFieldMapping("TRF_CODE", "Tariff Code", "numeric", sortable=True),
            tariff_id=OracleFieldMapping("TRF_ID", "Tariff ID", "numeric", sortable=True),
            abbreviation=OracleFieldMapping("TRF_ABBREVIATION", "Tariff Abbreviation", "text", sortable=True),
            description=OracleFieldMapping("TRF_DESCRIPTION", "Tariff Description", "text"),
            general_meter_category=OracleFieldMapping(
                "GENERALMETER_CATEGORY", "General Meter Category", "text"
            ),
            industrial_meter_category=OracleFieldMapping(
                "INDUSTRIALMETER_CATEGORY", "Industrial Meter Category", "text"
            ),
        ),
    ),
    "case": OracleEntityMapping(
        entity="case",
        table="Cases",
        key_columns=("CaseId",),
        key_review="declared_primary_key",
        fields=_fields(
            case_id=OracleFieldMapping("CaseId", "Case ID", "numeric"),
            case_number=OracleFieldMapping("CaseNo", "Case Number", "text", sortable=True),
            title=OracleFieldMapping("CaseName", "Case Title", "text", sortable=True),
            category=OracleFieldMapping("CaseType", "Case Type", "numeric", sortable=True),
            status=OracleFieldMapping("Status", "Case Status", "numeric", sortable=True),
            filing_date=OracleFieldMapping("InstitutionDate", "Institution Date", "date", sortable=True),
            file_number=OracleFieldMapping("FileNo", "File Number", "text", sortable=True),
            diary_number=OracleFieldMapping("DiaryNo", "Diary Number", "text", sortable=True),
            plaintiff=OracleFieldMapping("Plaintiff", "Plaintiff", "text"),
            defendant=OracleFieldMapping("Defendant", "Defendant", "text"),
            judge_name=OracleFieldMapping("JudgeName", "Judge Name", "text"),
            remarks=OracleFieldMapping("Remarks", "Remarks", "text"),
            engagement_letter_number=OracleFieldMapping("EngagementLetterNo", "Engagement Letter Number", "text"),
            diary_date=OracleFieldMapping("DiaryDate", "Diary Date", "date"),
            court_id=OracleFieldMapping("CourtId", "Court ID", "numeric"),
            date_of_stay=OracleFieldMapping("DateOfStay", "Date of Stay", "date"),
            nature_of_stay=OracleFieldMapping("NatureOfStay", "Nature of Stay", "text"),
            nature_of_case_id=OracleFieldMapping("NatureOfCaseId", "Nature of Case ID", "numeric"),
            nature_of_dispute_id=OracleFieldMapping("NatureOfDisputeId", "Nature of Dispute ID", "numeric"),
            count_flag=OracleFieldMapping("IscountFlag", "Count Flag", "numeric"),
            case_status_id=OracleFieldMapping("CaseStatusId", "Case Status ID", "numeric"),
            case_status_date=OracleFieldMapping("CaseStatusDatetime", "Case Status Date", "date"),
            reference_number=OracleFieldMapping("ReferenceNo", "Reference Number", "text"),
            subdivision_code=OracleFieldMapping("SubdivisionCode", "Subdivision Code", "numeric"),
            poa_number=OracleFieldMapping("POANo", "POA Number", "numeric"),
            counsel_fee=OracleFieldMapping("CounselFee", "Counsel Fee", "numeric"),
            computer_number=OracleFieldMapping("ComputerNo", "Computer Number", "text"),
            computer_date=OracleFieldMapping("ComputerDate", "Computer Date", "date"),
            printing_date=OracleFieldMapping("PrintingDate", "Printing Date", "date"),
            office_id=OracleFieldMapping("OfficeId", "Office ID", "numeric"),
            party_office_id=OracleFieldMapping("PartyOfficeId", "Party Office ID", "numeric"),
            appeal_filed=OracleFieldMapping("AppealFiled", "Appeal Filed", "numeric"),
            appeal_filed_date=OracleFieldMapping("AppealFiledDate", "Appeal Filed Date", "date"),
            fir_number=OracleFieldMapping("FIRNo", "FIR Number", "text"),
            fir_date=OracleFieldMapping("FIRDate", "FIR Date", "date"),
            police_station=OracleFieldMapping("PoliceStation", "Police Station", "text"),
            facts_of_case=OracleFieldMapping("FactsOfCase", "Facts of Case", "text"),
            stay_status=OracleFieldMapping("StayStatus", "Stay Status", "numeric"),
            stay_order_date=OracleFieldMapping("StayOrderDate", "Stay Order Date", "date"),
            amount_54c=OracleFieldMapping("Amount54C", "Amount 54C", "numeric"),
            connection_status=OracleFieldMapping("ConnectionStatus", "Connection Status", "text"),
            total_fee=OracleFieldMapping("TotalFee", "Total Fee", "numeric"),
            advance_fee=OracleFieldMapping("AdvanceFee", "Advance Fee", "numeric"),
            remaining_fee=OracleFieldMapping("RemainingFee", "Remaining Fee", "numeric"),
            offence_sections=OracleFieldMapping("OffenceSections", "Offence Sections", "text"),
            bail_status=OracleFieldMapping("BailStatus", "Bail Status", "text"),
            trial_status=OracleFieldMapping("TrialStatus", "Trial Status", "text"),
            employee_involved=OracleFieldMapping("EmployeeInvolved", "Employee Involved", "text"),
            fir_amount=OracleFieldMapping("FIRAmount", "FIR Amount", "numeric"),
            entry_number=OracleFieldMapping("EntryNo", "Entry Number", "text"),
            full_fee=OracleFieldMapping("FullFee", "Full Fee", "numeric"),
            order_date=OracleFieldMapping("DateOfOrder", "Order Date", "date"),
            accused_status=OracleFieldMapping("AccusedStatus", "Accused Status", "text"),
            accused_status_other=OracleFieldMapping("AccusedStatusOther", "Other Accused Status", "text"),
            challan_date=OracleFieldMapping("ChallanDate", "Challan Date", "date"),
            conviction_date=OracleFieldMapping("ConvictionDate", "Conviction Date", "date"),
            conviction_type=OracleFieldMapping("ConvictionType", "Conviction Type", "text"),
            detection_bill_amount=OracleFieldMapping("DetectionBillAmount", "Detection Bill Amount", "numeric"),
            detection_bill_date=OracleFieldMapping("DetectionBillDate", "Detection Bill Date", "date"),
            fine_amount=OracleFieldMapping("FineAmount", "Fine Amount", "numeric"),
            imprisonment_term=OracleFieldMapping("ImprisonmentTerm", "Imprisonment Term", "text"),
            investigation_status=OracleFieldMapping("InvestigationStatus", "Investigation Status", "text"),
            ip_address=OracleFieldMapping("IP", "IP Address", "text"),
            port=OracleFieldMapping("PORT", "Port", "text"),
            instalment_amount=OracleFieldMapping("InstalmentAmount", "Instalment Amount", "numeric"),
            instalment_count=OracleFieldMapping("InstalmentCount", "Instalment Count", "numeric"),
            instalments_paid=OracleFieldMapping("InstalmentsPaid", "Instalments Paid", "numeric"),
            payment_status=OracleFieldMapping("PaymentStatus", "Payment Status", "text"),
            probation_fine=OracleFieldMapping("ProbationFine", "Probation Fine", "text"),
            recovery_remarks=OracleFieldMapping("RecoveryRemarks", "Recovery Remarks", "text"),
            recovery_updated_at=OracleFieldMapping("RecoveryUpdatedAt", "Recovery Updated At", "date"),
            settled=OracleFieldMapping("Settled", "Settled", "numeric"),
            settlement_amount=OracleFieldMapping("SettlementAmount", "Settlement Amount", "numeric"),
            settlement_date=OracleFieldMapping("SettlementDate", "Settlement Date", "date"),
            stay_vacated_date=OracleFieldMapping("StayVacatedDate", "Stay Vacated Date", "date"),
            added_by=OracleFieldMapping("AddedBy", "Added By", "numeric"),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date"),
            advocate_id=OracleFieldMapping("AdvocateId", "Advocate ID", "numeric"),
            billing_verification=OracleFieldMapping("BillingVerification", "Billing Verification", "numeric"),
            billing_verification_date=OracleFieldMapping("BillingVerificationDate", "Billing Verification Date", "date"),
            circle_code=OracleFieldMapping("CircleCode", "Circle Code", "text"),
            customer_id=OracleFieldMapping("CustomerId", "Customer ID", "numeric"),
            document_name=OracleFieldMapping("DocumentName", "Document Name", "text"),
            document_path=OracleFieldMapping("DocumentPath", "Document Path", "text"),
            parties_info=OracleFieldMapping("PartiesInfo", "Parties Information", "text"),
            party_office_ids=OracleFieldMapping("PartyOfficeIds", "Party Office IDs", "text"),
            recovery_updated_by=OracleFieldMapping("RecoveryUpdatedBy", "Recovery Updated By", "numeric"),
            updated_by=OracleFieldMapping("UpdatedBy", "Updated By", "numeric"),
            updated_datetime=OracleFieldMapping("UpdatedDatetime", "Updated Date/Time", "date"),
        ),
    ),
    "advocate": OracleEntityMapping(
        entity="advocate",
        table="AdvocateInformation",
        key_columns=("AdvocateId",),
        key_review="candidate_key_not_declared_primary_key",
        fields=_fields(
            advocate_id=OracleFieldMapping("AdvocateId", "Advocate ID", "numeric", sortable=True),
            advocate_type=OracleFieldMapping("AdvocateType", "Advocate Type", "text", sortable=True),
            title=OracleFieldMapping("Title", "Title", "text"),
            name=OracleFieldMapping("AdvocateName", "Advocate Name", "text", sortable=True),
            father_name=OracleFieldMapping("FatherName", "Father Name", "text"),
            contact_no=OracleFieldMapping("ContactNo", "Contact No", "text"),
            ntn=OracleFieldMapping("NTNNo", "NTN No", "text"),
            city_code=OracleFieldMapping("CityCode", "City / Station Code", "numeric", sortable=True),
            address=OracleFieldMapping("Address", "Chamber / Office Detail", "text"),
            appointment_type=OracleFieldMapping("AppointmentType", "Appointment Type", "text"),
            appointment_date=OracleFieldMapping("AppointmentDate", "Appointment Date", "date", sortable=True),
            appointment_duration=OracleFieldMapping("Duration", "Appointment Duration", "numeric"),
            expiry_date=OracleFieldMapping("ExpiryDate", "Expiry Date", "date", sortable=True),
            authority_name=OracleFieldMapping("AuthorityName", "Authority", "text"),
            notification_number=OracleFieldMapping("NotificationNo", "Notification Number", "text"),
            document_name=OracleFieldMapping("DocumentName", "Document Name", "text"),
            document_path=OracleFieldMapping("DocumentPath", "Document Path", "text"),
            added_by=OracleFieldMapping("AddedBy", "Added By", "numeric"),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date", sortable=True),
            updated_by=OracleFieldMapping("UpdatedBy", "Updated By", "numeric"),
            updated_datetime=OracleFieldMapping("UpdatedDatetime", "Updated Date/Time", "date", sortable=True),
            advocate_file_number=OracleFieldMapping("AdvocateFileNo", "Advocate File Number", "text"),
            status=OracleFieldMapping("Status", "Advocate Status", "numeric", sortable=True),
            total_fee=OracleFieldMapping("TotalFee", "Total Fee", "numeric"),
            advance_fee=OracleFieldMapping("AdvanceFee", "Advance Fee", "numeric"),
            remaining_fee=OracleFieldMapping("RemainingFee", "Remaining Fee", "numeric"),
            office_id=OracleFieldMapping("OfficeId", "Office ID", "numeric", sortable=True),
            email=OracleFieldMapping("Email", "Email", "text"),
            user_id=OracleFieldMapping("UserId", "User ID", "numeric"),
            bank_account_no=OracleFieldMapping("BankAccountNo", "Bank Account / IBAN", "text"),
            bank_name=OracleFieldMapping("BankName", "Bank Name", "text"),
            cnic=OracleFieldMapping("CNIC", "CNIC", "text"),
        ),
    ),
    "case_proceeding": OracleEntityMapping(
        entity="case_proceeding",
        table="CaseProceeding",
        key_columns=("CaseProceedingId",),
        key_review="candidate_key_not_declared_primary_key",
        fields=_fields(
            case_proceeding_id=OracleFieldMapping("CaseProceedingId", "Case Proceeding ID", "numeric"),
            case_number=OracleFieldMapping("CaseNo", "Case Number", "text", sortable=True),
            hearing_date=OracleFieldMapping("DateOfHearing", "Hearing Date", "date", sortable=True),
            hearing_status=OracleFieldMapping("HearingDateStatus", "Hearing Status", "numeric", sortable=True),
            comments=OracleFieldMapping("Comments", "Proceeding Comments", "text"),
            case_id=OracleFieldMapping("CaseId", "Case ID", "numeric"),
            case_status_id=OracleFieldMapping("CaseStatusId", "Case Status ID", "numeric"),
            disputed_amount=OracleFieldMapping("DisputedAmount", "Disputed Amount", "numeric"),
            deferred_amount=OracleFieldMapping("DeferredAmount", "Deferred Amount", "numeric"),
            recovered_amount=OracleFieldMapping("RecoveredAmount", "Recovered Amount", "numeric"),
            added_by=OracleFieldMapping("AddedBy", "Added By", "numeric"),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date"),
            updated_by=OracleFieldMapping("UpdatedBy", "Updated By", "numeric"),
            updated_datetime=OracleFieldMapping("UpdatedDatetime", "Updated Date/Time", "date"),
        ),
    ),
    "direction_case": OracleEntityMapping(
        entity="direction_case",
        table="DirectionCases",
        key_columns=("DirectionCaseId",),
        key_review="declared_primary_key",
        fields=_fields(
            direction_case_id=OracleFieldMapping("DirectionCaseId", "Direction Case ID", "numeric"),
            file_number=OracleFieldMapping("FileNo", "File Number", "text", sortable=True),
            writ_petition_number=OracleFieldMapping("WPNo", "Writ Petition Number", "text", sortable=True),
            title=OracleFieldMapping("Title", "Title", "text", sortable=True),
            court_order_date=OracleFieldMapping("CourtOrderDate", "Court Order Date", "date", sortable=True),
            compliance_deadline=OracleFieldMapping("ComplianceDeadline", "Compliance Deadline", "date", sortable=True),
            received_on=OracleFieldMapping("ReceivedOn", "Received On", "date", sortable=True),
            nature_of_case=OracleFieldMapping("NatureOfCase", "Nature of Case", "text"),
            direction_to=OracleFieldMapping("DirectionTo", "Direction To", "text"),
            compliance_status=OracleFieldMapping("ComplianceStatus", "Compliance Status", "text", sortable=True),
            status=OracleFieldMapping("Status", "Status", "numeric", sortable=True),
            court_id=OracleFieldMapping("CourtId", "Court ID", "numeric"),
            time_limit=OracleFieldMapping("TimeLimit", "Time Limit", "text"),
            action_by_office_id=OracleFieldMapping("ActionByOfficeId", "Action By Office ID", "numeric"),
            action_by=OracleFieldMapping("ActionBy", "Action By", "text"),
            forwarded_on=OracleFieldMapping("ForwardedOn", "Forwarded On", "date"),
            forwarded_details=OracleFieldMapping("ForwardedDetails", "Forwarded Details", "text"),
            concerned_office_remarks=OracleFieldMapping("ConcernedOfficeRemarks", "Concerned Office Remarks", "text"),
            connected_file_number=OracleFieldMapping("ConnectedFileNo", "Connected File Number", "text"),
            compliance_date=OracleFieldMapping("ComplianceDate", "Compliance Date", "date"),
            source_case_id=OracleFieldMapping("SourceCaseId", "Source Case ID", "numeric"),
            remarks=OracleFieldMapping("Remarks", "Remarks", "text"),
            added_by=OracleFieldMapping("AddedBy", "Added By", "numeric"),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date"),
            updated_by=OracleFieldMapping("UpdatedBy", "Updated By", "numeric"),
            updated_datetime=OracleFieldMapping("UpdatedDatetime", "Updated Date/Time", "date"),
        ),
    ),
    "advocate_payment": OracleEntityMapping(
        entity="advocate_payment",
        table="AdvocatePayments",
        key_columns=("PaymentId",),
        key_review="declared_primary_key",
        fields=_fields(
            payment_id=OracleFieldMapping("PaymentId", "Payment ID", "numeric"),
            amount=OracleFieldMapping("Amount", "Payment Amount", "numeric", sortable=True),
            payment_type=OracleFieldMapping("PaymentType", "Payment Type", "text", sortable=True),
            payment_date=OracleFieldMapping("PaymentDate", "Payment Date", "date", sortable=True),
            status=OracleFieldMapping("Status", "Payment Status", "text", sortable=True),
            dispatch_number=OracleFieldMapping("DispatchNo", "Dispatch Number", "text"),
            dispatch_date=OracleFieldMapping("DispatchDate", "Dispatch Date", "date", sortable=True),
            approved_status=OracleFieldMapping("ApprovedStatus", "Approval Status", "numeric"),
            advocate_id=OracleFieldMapping("AdvocateId", "Advocate ID", "numeric"),
            case_id=OracleFieldMapping("CaseId", "Case ID", "numeric"),
            diary_number=OracleFieldMapping("DiaryNo", "Diary Number", "text"),
            advance_fee=OracleFieldMapping("AdvanceFee", "Advance Fee", "numeric"),
            remaining_fee=OracleFieldMapping("RemainingFee", "Remaining Fee", "numeric"),
            total_fee=OracleFieldMapping("TotalFee", "Total Fee", "numeric"),
            remarks=OracleFieldMapping("Remarks", "Remarks", "text"),
            added_by=OracleFieldMapping("AddedBy", "Added By", "numeric"),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date"),
            updated_by=OracleFieldMapping("UpdatedBy", "Updated By", "numeric"),
            updated_datetime=OracleFieldMapping("UpdatedDatetime", "Updated Date/Time", "date"),
        ),
    ),
    "direction_case_action": OracleEntityMapping(
        entity="direction_case_action",
        table="DirectionCaseActions",
        key_columns=("ActionId",),
        key_review="declared_primary_key",
        fields=_fields(
            action_id=OracleFieldMapping("ActionId", "Action ID", "numeric"),
            direction_case_id=OracleFieldMapping(
                "DirectionCaseId", "Direction Case ID", "numeric",
                displayable=True, filterable=True,
            ),
            action_type=OracleFieldMapping(
                "ActionType", "Action Type", "text", sortable=True
            ),
            compliance_status=OracleFieldMapping(
                "ComplianceStatus", "Compliance Status", "text", sortable=True
            ),
            action_date=OracleFieldMapping(
                "ActionDate", "Action Date", "date", sortable=True
            ),
            remarks=OracleFieldMapping("Remarks", "Remarks", "text"),
            office_id=OracleFieldMapping(
                "OfficeId", "Office ID", "numeric",
                displayable=True, filterable=True,
            ),
            added_datetime=OracleFieldMapping(
                "AddedDatetime", "Added Date/Time", "date", sortable=True
            ),
            added_by=OracleFieldMapping("AddedBy", "Added By", "numeric"),
        ),
    ),
    "court_clerk": OracleEntityMapping(
        entity="court_clerk",
        table="TBL_CourtClerk",
        key_columns=("CourtClerkId",),
        key_review="candidate_key_live_validated_unique",
        fields=_fields(
            court_clerk_id=OracleFieldMapping("CourtClerkId", "Court Clerk ID", "numeric"),
            clerk_name=OracleFieldMapping(
                "CourtClerkName", "Court Clerk Name", "text", sortable=True
            ),
            subdivision_code=OracleFieldMapping(
                "SubDivisionCode", "Subdivision Code", "numeric", sortable=True
            ),
            designation_id=OracleFieldMapping(
                "DesignationId", "Designation ID", "numeric",
                displayable=True, filterable=True,
            ),
            mobile_no=OracleFieldMapping("MobileNo", "Mobile Number", "text"),
            office_address_id=OracleFieldMapping("OfficeAddressId", "Office Address ID", "numeric"),
            user_id_ref=OracleFieldMapping("UserIdRef", "User ID Reference", "numeric"),
        ),
    ),
    "court_clerk_designation": OracleEntityMapping(
        entity="court_clerk_designation",
        table="TBL_CourtClerkDesignation",
        key_columns=("CourtClerkDesignationId",),
        key_review="candidate_key_not_declared_primary_key",
        fields=_fields(
            court_clerk_designation_id=OracleFieldMapping("CourtClerkDesignationId", "Court Clerk Designation ID", "numeric"),
            designation_name=OracleFieldMapping(
                "CourtClerkDesignationName", "Designation Name", "text",
                sortable=True,
            ),
        ),
    ),
    "office": OracleEntityMapping(
        entity="office",
        table="Offices",
        key_columns=("OfficeId",),
        key_review="candidate_key_live_validated_unique",
        fields=_fields(
            office_id=OracleFieldMapping("OfficeId", "Office ID", "numeric"),
            office_name=OracleFieldMapping(
                "OfficeName", "Office Name", "text", sortable=True
            ),
            status=OracleFieldMapping(
                "Status", "Office Status", "numeric", sortable=True
            ),
            added_by=OracleFieldMapping("AddedBy", "Added By", "numeric"),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date"),
            updated_by=OracleFieldMapping("UpdatedBy", "Updated By", "numeric"),
            updated_datetime=OracleFieldMapping("UpdatedDatetime", "Updated Date/Time", "date"),
            subdivision_code=OracleFieldMapping(
                "SubdivisionCode", "Subdivision Code", "text", sortable=True
            ),

        ),
    ),
    "office_address": OracleEntityMapping(
        entity="office_address",
        table="OfficeAddress",
        key_columns=("OfficeAddressId",),
        key_review="candidate_key_live_validated_unique",
        fields=_fields(
            office_address_id=OracleFieldMapping("OfficeAddressId", "Office Address ID", "numeric"),
            office_name=OracleFieldMapping(
                "OfficeName", "Office Name", "text", sortable=True
            ),
            office_code=OracleFieldMapping(
                "OfficeCode", "Office Code", "numeric", sortable=True
            ),
            office_address=OracleFieldMapping(
                "OfficeAddress", "Office Address", "text"
            ),
            office_phone=OracleFieldMapping("OfficePhone", "Office Phone", "text"),
        ),
    ),
    "court": OracleEntityMapping(
        entity="court",
        table="Courts",
        key_columns=("CourtId",),
        key_review="candidate_key_live_validated_unique",
        fields=_fields(
            court_id=OracleFieldMapping("CourtId", "Court ID", "numeric"),
            court_name=OracleFieldMapping(
                "CourtName", "Court Name", "text", sortable=True
            ),
            district_id=OracleFieldMapping(
                "DistrctId", "District ID", "numeric", sortable=True
            ),
            status=OracleFieldMapping(
                "Status", "Court Status", "numeric", sortable=True
            ),
            added_by=OracleFieldMapping("AddedBy", "Added By", "numeric"),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date"),
            updated_by=OracleFieldMapping("UpdatedBy", "Updated By", "numeric"),
            updated_datetime=OracleFieldMapping("UpdatedDatetime", "Updated Date/Time", "date"),
        ),
    ),
    "area_of_practice": OracleEntityMapping(
        entity="area_of_practice",
        table="AreaOfPractice",
        key_columns=("AreaOfPracticeId",),
        key_review="candidate_key_live_validated_unique",
        fields=_fields(
            area_of_practice_id=OracleFieldMapping("AreaOfPracticeId", "Area of Practice ID", "numeric"),
            name=OracleFieldMapping(
                "AreaOfPracticeName", "Area of Practice", "text", sortable=True
            ),
            added_by=OracleFieldMapping("AddedBy", "Added By", "numeric"),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date"),
            updated_by=OracleFieldMapping("UpdatedBy", "Updated By", "numeric"),
            updated_datetime=OracleFieldMapping("UpdatedDatetime", "Updated Date/Time", "date"),
            status=OracleFieldMapping(
                "Status", "Status", "numeric", sortable=True
            ),

        ),
    ),
    "consumer": OracleEntityMapping(
        entity="consumer",
        table="TBL_CUSTOMERS",
        key_columns=("CUSTOMERID",),
        key_review="declared_primary_key",
        fields=_fields(
            customer_id=OracleFieldMapping("CUSTOMERID", "Customer ID", "numeric"),
            consumer_name=OracleFieldMapping("CUSTOMERNAME", "Consumer Name", "text", sortable=True),
            address=OracleFieldMapping("ADDRESS", "Address", "text"),
            reference_number=OracleFieldMapping("REFERENCENO", "Reference Number", "text", sortable=True),
            sanctioned_load=OracleFieldMapping("SANCTIONEDLOAD", "Sanctioned Load", "numeric", sortable=True),
            tariff=OracleFieldMapping("TARIFF", "Tariff", "text", sortable=True),
            contact_no=OracleFieldMapping("CONTACTNO", "Contact Number", "text"),
            feeder_code=OracleFieldMapping("FEEDERCODE", "Feeder Code", "numeric"),
            feeder_name=OracleFieldMapping("FEEDERNAME", "Feeder Name", "text", sortable=True),
            grid_code=OracleFieldMapping("GRIDCODE", "Grid Code", "numeric"),
            grid_name=OracleFieldMapping("GRIDNAME", "Grid Name", "text", sortable=True),
            subdivision_code=OracleFieldMapping("SUBDIVCODE", "Subdivision Code", "numeric"),
            subdivision_name=OracleFieldMapping("SUBDIVNAME", "Subdivision Name", "text", sortable=True),
            division_code=OracleFieldMapping("DIVCODE", "Division Code", "numeric"),
            division_name=OracleFieldMapping("DIVNAME", "Division Name", "text", sortable=True),
            circle_code=OracleFieldMapping("CIRCODE", "Circle Code", "numeric"),
            circle_name=OracleFieldMapping("CIRNAME", "Circle Name", "text", sortable=True),
            region_code=OracleFieldMapping("REGCODE", "Region Code", "numeric"),
            region_name=OracleFieldMapping("REGNAME", "Region Name", "text", sortable=True),
        ),
    ),
    "party_office": OracleEntityMapping(
        entity="party_office",
        table="PARTYOFFICES",
        key_columns=("PARTYOFFICEID",),
        key_review="declared_primary_key",
        fields=_fields(
            party_office_id=OracleFieldMapping("PARTYOFFICEID", "Party Office ID", "numeric"),
            name=OracleFieldMapping("PARTYOFFICENAME", "Party Office Name", "text", sortable=True),
            source_office_id=OracleFieldMapping("SOURCEOFFICEID", "Source Office ID", "numeric"),
            status=OracleFieldMapping("STATUS", "Status", "text", sortable=True),
            created_at=OracleFieldMapping("CREATED_AT", "Created At", "date", sortable=True),
            updated_at=OracleFieldMapping("UPDATED_AT", "Updated At", "date", sortable=True),
            circle_code=OracleFieldMapping("CIR_CODE", "Circle Code", "text"),
            division_code=OracleFieldMapping("DIV_CODE", "Division Code", "text"),
            subdivision_code=OracleFieldMapping("SUBDIV_CODE", "Subdivision Code", "text"),
        ),
    ),

    "party_office_instruction": OracleEntityMapping(
        entity="party_office_instruction",
        table="PartyOfficeInstructions",
        key_columns=("InstructionId",),
        key_review="declared_primary_key",
        fields=_fields(
            instruction_id=OracleFieldMapping("InstructionId", "Instruction ID", "numeric"),
            office_address_id=OracleFieldMapping("OfficeAddressId", "Office Address ID", "numeric"),
            instruction_text=OracleFieldMapping("InstructionText", "Instruction", "text"),
            status=OracleFieldMapping("Status", "Status", "numeric", sortable=True),
            added_by=OracleFieldMapping("AddedBy", "Added By", "numeric"),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date", sortable=True),
            updated_by=OracleFieldMapping("UpdatedBy", "Updated By", "numeric"),
            updated_datetime=OracleFieldMapping("UpdatedDatetime", "Updated Date/Time", "date", sortable=True),
        ),
    ),

    "multi_office_case": OracleEntityMapping(
        entity="multi_office_case",
        table="MultiOfcCases",
        key_columns=("MultiOfcCaseId",),
        key_review="declared_primary_key",
        fields=_fields(
            multi_office_case_id=OracleFieldMapping("MultiOfcCaseId", "Multi Office Case ID", "numeric"),
            case_id=OracleFieldMapping("CaseId", "Case ID", "numeric"),
            office_address_id=OracleFieldMapping("OfficeAddressId", "Office Address ID", "numeric"),
        ),
    ),

    "cibs_deferment": OracleEntityMapping(
        entity="cibs_deferment",
        table="TBL_CIBS_DEFERMENTS",
        key_columns=("DOC_ID",),
        key_review="declared_primary_key",
        fields=_fields(
            doc_id=OracleFieldMapping("DOC_ID", "Deferment Document ID", "numeric"),
            doc_type=OracleFieldMapping("DOC_TYPE", "Document Type", "numeric"),
            customer_id=OracleFieldMapping("CUST_ID", "Customer ID", "numeric"),
            reference_number=OracleFieldMapping("REFERENCE_NO", "Reference Number", "text"),
            circle_code=OracleFieldMapping("CIR_CODE", "Circle Code", "numeric"),
            division_code=OracleFieldMapping("DIV_CODE", "Division Code", "numeric"),
            subdivision_code=OracleFieldMapping("SUBDIV_CODE", "Subdivision Code", "numeric"),
            bill_cycle_id=OracleFieldMapping("BILLCYC_ID", "Bill Cycle ID", "numeric"),
            deferred_amount=OracleFieldMapping("DEFERRED_AMOUNT", "Deferred Amount", "numeric"),
            deferral_date=OracleFieldMapping("DEFERRAL_DATE", "Deferral Date", "date"),
            decision_date=OracleFieldMapping("DECISION_DATE", "Decision Date", "date"),
            authority_type=OracleFieldMapping("AUTHORITY_TYPE", "Authority Type", "numeric"),
            authority_subtype=OracleFieldMapping("AUTHORITY_SUBTYPE", "Authority Subtype", "numeric"),
            authority_name=OracleFieldMapping("AUTHORITY_NAME", "Authority Name", "text"),
            authority_document_reference=OracleFieldMapping("AUTHORITY_DOCREF", "Authority Document Reference", "text"),
            order_details=OracleFieldMapping("ORDER_DETAILS", "Order Details", "text"),
            case_number=OracleFieldMapping("CASE_NO", "Case Number", "text"),
            case_id_reference=OracleFieldMapping("CASE_ID_NO", "Case ID Reference", "text"),
            title=OracleFieldMapping("TITLE", "Title", "text"),
            next_hearing=OracleFieldMapping("NEXT_HEARING", "Next Hearing", "date"),
            order_status=OracleFieldMapping("ORDER_STATUS", "Order Status", "text"),
            regional_office_user_id=OracleFieldMapping("RO_USER_ID", "Regional Office User ID", "numeric"),
            operation_unit_id=OracleFieldMapping("OU_ID", "Operation Unit ID", "numeric"),
            loaded_at=OracleFieldMapping("LOADED_AT", "Loaded At", "date"),
            released_amount=OracleFieldMapping("RELEASED_AMOUNT", "Released Amount", "numeric"),
            released_consumer=OracleFieldMapping("RELEASED_CONSUMER", "Released Consumer", "numeric"),
            last_release_date=OracleFieldMapping("LAST_RELEASE_DATE", "Last Release Date", "date"),
        ),
    ),
    "cibs_deferment_withdrawal": OracleEntityMapping(
        entity="cibs_deferment_withdrawal",
        table="TBL_CIBS_DEFER_WITHDRAWALS",
        key_columns=("DOC_ID",),
        key_review="declared_primary_key",
        fields=_fields(
            doc_id=OracleFieldMapping("DOC_ID", "Withdrawal Document ID", "numeric"),
            parent_doc_id=OracleFieldMapping("PARENT_DOC_ID", "Parent Deferment Document ID", "numeric"),
            customer_id=OracleFieldMapping("CUST_ID", "Customer ID", "numeric"),
            bill_cycle_id=OracleFieldMapping("BILLCYC_ID", "Bill Cycle ID", "numeric"),
            withdrawal_amount=OracleFieldMapping("WITHDRAWAL_AMOUNT", "Withdrawal Amount", "numeric"),
            balance_amount=OracleFieldMapping("BALANCE_AMOUNT", "Balance Amount", "numeric"),
            in_favour_of=OracleFieldMapping("IN_FAVOUR_OF", "In Favour Of", "numeric"),
            order_details=OracleFieldMapping("ORDER_DETAILS", "Order Details", "text"),
            withdrawal_date=OracleFieldMapping("WITHDRAWAL_DATE", "Withdrawal Date", "date"),
            user_id=OracleFieldMapping("USER_ID", "User ID", "numeric"),
            loaded_at=OracleFieldMapping("LOADED_AT", "Loaded At", "date"),
        ),
    ),
    "cibs_user": OracleEntityMapping(
        entity="cibs_user",
        table="TBL_CIBS_USERS",
        key_columns=("USER_ID",),
        key_review="declared_primary_key",
        fields=_fields(
            user_id=OracleFieldMapping("USER_ID", "CIBS User ID", "numeric"),
            login=OracleFieldMapping("LOGIN", "Login", "text"),
            name=OracleFieldMapping("NAME", "Name", "text", sortable=True),
            erp_number=OracleFieldMapping("ERP_NO", "ERP Number", "numeric"),
            designation=OracleFieldMapping("DESIGNATION", "Designation", "text"),
        ),
    ),

    "counsel_engagement": OracleEntityMapping(
        entity="counsel_engagement",
        table="CounselEngagements",
        key_columns=("EngagementId",),
        key_review="declared_primary_key",
        fields=_fields(
            engagement_id=OracleFieldMapping("EngagementId", "Engagement ID", "numeric"),
            case_id=OracleFieldMapping("CaseId", "Case ID", "numeric"),
            advocate_id=OracleFieldMapping("AdvocateId", "Advocate ID", "numeric"),
            engaged_on=OracleFieldMapping("EngagedOn", "Engaged On", "date", sortable=True),
            engaged_by=OracleFieldMapping("EngagedBy", "Engaged By", "numeric"),
            cancelled_on=OracleFieldMapping("CancelledOn", "Cancelled On", "date", sortable=True),
            cancelled_by=OracleFieldMapping("CancelledBy", "Cancelled By", "numeric"),
            cancel_reason=OracleFieldMapping("CancelReason", "Cancellation Reason", "text"),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date", sortable=True),
        ),
    ),
    "case_approval": OracleEntityMapping(
        entity="case_approval",
        table="CaseApproval",
        key_columns=("CaseApprovalId",),
        key_review="declared_primary_key",
        fields=_fields(
            case_approval_id=OracleFieldMapping("CaseApprovalId", "Case Approval ID", "numeric"),
            case_id=OracleFieldMapping("CaseId", "Case ID", "numeric"),
            approval_status=OracleFieldMapping("ApprovalStatus", "Approval Status", "text", sortable=True),
            requested_by=OracleFieldMapping("RequestedBy", "Requested By", "numeric"),
            requested_datetime=OracleFieldMapping("RequestedDatetime", "Requested Date/Time", "date", sortable=True),
            reviewed_by=OracleFieldMapping("ReviewedBy", "Reviewed By", "numeric"),
            reviewed_datetime=OracleFieldMapping("ReviewedDatetime", "Reviewed Date/Time", "date", sortable=True),
            review_remarks=OracleFieldMapping("ReviewRemarks", "Review Remarks", "text"),
        ),
    ),

    "fir_detection": OracleEntityMapping(
        entity="fir_detection",
        table="TBL_FIR_DETECTION",
        key_columns=("CASE_ID",),
        key_review="declared_primary_key",
        fields=_fields(
            case_id=OracleFieldMapping("CASE_ID", "Case ID", "numeric"),
            customer_id=OracleFieldMapping("CUST_ID", "Customer ID", "numeric"),
            from_date=OracleFieldMapping("FROM_DATE", "From Date", "date"),
            detection_billed=OracleFieldMapping("DETECTION_BILLED", "Detection Billed", "numeric"),
            detection_paid=OracleFieldMapping("DETECTION_PAID", "Detection Paid", "numeric"),
            last_billed_on=OracleFieldMapping("LAST_BILLED_ON", "Last Billed On", "date"),
            last_paid_on=OracleFieldMapping("LAST_PAID_ON", "Last Paid On", "date"),
            loaded_at=OracleFieldMapping("LOADED_AT", "Loaded At", "date"),
        ),
    ),
    "subdivision_hierarchy": OracleEntityMapping(
        entity="subdivision_hierarchy",
        table="SUBDIV_HIERARCHY",
        key_columns=("SUBDIV_ID",),
        key_review="declared_primary_key",
        fields=_fields(
            subdivision_id=OracleFieldMapping("SUBDIV_ID", "Subdivision ID", "numeric"),
            subdivision_code=OracleFieldMapping("SUBDIV_CODE", "Subdivision Code", "text", sortable=True),
            subdivision_name=OracleFieldMapping("SUBDIV_NAME", "Subdivision Name", "text", sortable=True),
            division_id=OracleFieldMapping("DIV_ID", "Division ID", "numeric"),
            division_code=OracleFieldMapping("DIV_CODE", "Division Code", "text", sortable=True),
            division_name=OracleFieldMapping("DIV_NAME", "Division Name", "text", sortable=True),
            circle_id=OracleFieldMapping("CIR_ID", "Circle ID", "numeric"),
            circle_code=OracleFieldMapping("CIR_CODE", "Circle Code", "text", sortable=True),
            circle_name=OracleFieldMapping("CIR_NAME", "Circle Name", "text", sortable=True),
            region_id=OracleFieldMapping("REG_ID", "Region ID", "numeric"),
            region_code=OracleFieldMapping("REG_CODE", "Region Code", "text", sortable=True),
            region_name=OracleFieldMapping("REG_NAME", "Region Name", "text", sortable=True),
            created_at=OracleFieldMapping("CREATED_AT", "Created At", "date"),
            updated_at=OracleFieldMapping("UPDATED_AT", "Updated At", "date"),
        ),
    ),

})


ORACLE_RELATIONSHIPS: tuple[OracleRelationshipMapping, ...] = (
    OracleRelationshipMapping(
        name="case_advocate",
        left_entity="case",
        left_column="AdvocateId",
        right_entity="advocate",
        right_column="AdvocateId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Live read-only test validation: Cases has 51,066 rows and declared "
            "primary key CaseId with zero NULLs; AdvocateInformation has 2,217 rows "
            "and AdvocateId has zero NULLs and zero duplicate groups. Of 22,036 "
            "non-null Cases.AdvocateId references, 21,343 matched and 693 were "
            "unmatched. A live LEFT OUTER JOIN returned exactly 51,066 rows, "
            "preserving every case. Approved for case-to-advocate LEFT OUTER JOIN "
            "only; unmatched advocate details remain NULL."
        ),
        production_ready=True,
    ),
    OracleRelationshipMapping(
        name="case_proceedings",
        left_entity="case",
        left_column="CaseId",
        right_entity="case_proceeding",
        right_column="CaseId",
        cardinality="one_to_many",
        join_type="inner",
        evidence=(
            "Live read-only test validation: Cases has 51,066 rows and CaseId "
            "has zero NULLs; CaseProceeding has 155,976 rows, with zero NULL "
            "CaseProceedingId values and zero duplicate groups. All 155,976 "
            "non-null CaseProceeding.CaseId references matched Cases.CaseId; "
            "an INNER JOIN returned exactly 155,976 rows, one per proceeding. "
            "All 51,066 cases have at least one proceeding. Approved for "
            "case-to-proceeding INNER JOIN with parent-key pagination and "
            "bounded separate child retrieval."
        ),
        production_ready=True,
    ),
    OracleRelationshipMapping(
        name="court_clerk_designation",
        left_entity="court_clerk",
        left_column="DesignationId",
        right_entity="court_clerk_designation",
        right_column="CourtClerkDesignationId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Live read-only test validation: TBL_CourtClerk has 294 rows; "
            "CourtClerkId is non-null and unique (zero duplicate groups), though "
            "no declared primary key exists. TBL_CourtClerkDesignation has no "
            "declared primary key, but CourtClerkDesignationId is non-null and "
            "unique (zero duplicate groups). All 156 non-null clerk DesignationId "
            "references matched; the remaining clerk rows have NULL designation. "
            "A LEFT OUTER JOIN returned exactly 294 rows, preserving every clerk. "
            "Approved for court-clerk-to-designation LEFT OUTER JOIN only."
        ),
        production_ready=True,
    ),
    OracleRelationshipMapping(
        name="direction_case_court",
        left_entity="direction_case",
        left_column="CourtId",
        right_entity="court",
        right_column="CourtId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "The CourtId target candidate key is non-null and unique in the "
            "read-only Courts validation (5 rows). DirectionCases currently "
            "contains zero rows, so reference match rates cannot be measured. "
            "A LEFT OUTER JOIN is used to preserve direction-case rows if the "
            "module is populated; unmatched court details remain NULL."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="direction_case_office",
        left_entity="direction_case",
        left_column="ActionByOfficeId",
        right_entity="office",
        right_column="OfficeId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "The OfficeId target candidate key is non-null and unique in the "
            "read-only Offices validation (5 rows). DirectionCases currently "
            "contains zero rows, so reference match rates cannot be measured. "
            "LEFT OUTER JOIN preserves direction-case rows if populated."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="direction_case_source_case",
        left_entity="direction_case",
        left_column="SourceCaseId",
        right_entity="case",
        right_column="CaseId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Cases.CaseId is a declared primary key. DirectionCases currently "
            "contains zero rows, so source-case reference match rates cannot "
            "be measured. LEFT OUTER JOIN preserves direction-case rows if "
            "populated; unmatched source-case details remain NULL."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="direction_case_action_parent",
        left_entity="direction_case_action",
        left_column="DirectionCaseId",
        right_entity="direction_case",
        right_column="DirectionCaseId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "DirectionCases.DirectionCaseId is a declared primary key. "
            "DirectionCaseActions currently contains zero rows, so reference "
            "match rates cannot be measured. LEFT OUTER JOIN preserves action "
            "rows if populated."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="direction_case_action_office",
        left_entity="direction_case_action",
        left_column="OfficeId",
        right_entity="office",
        right_column="OfficeId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Offices.OfficeId is non-null and unique in the read-only candidate "
            "key validation. DirectionCaseActions currently contains zero rows, "
            "so reference match rates cannot be measured. LEFT OUTER JOIN "
            "preserves action rows if populated."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="advocate_payment_advocate",
        left_entity="advocate_payment",
        left_column="AdvocateId",
        right_entity="advocate",
        right_column="AdvocateId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "AdvocateInformation.AdvocateId is non-null and unique in the live "
            "read-only validation. AdvocatePayments currently contains zero "
            "rows, so payment reference match rates cannot be measured. LEFT "
            "OUTER JOIN preserves payment rows if populated."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="advocate_payment_case",
        left_entity="advocate_payment",
        left_column="CaseId",
        right_entity="case",
        right_column="CaseId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Cases.CaseId is a declared primary key. AdvocatePayments currently "
            "contains zero rows, so payment reference match rates cannot be "
            "measured. LEFT OUTER JOIN preserves payment rows if populated."
        ),
        production_ready=False,
    ),

    OracleRelationshipMapping(
        name="case_consumer",
        left_entity="case",
        left_column="CustomerId",
        right_entity="consumer",
        right_column="CUSTOMERID",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Physical metadata confirms Cases.CustomerId and the declared "
            "TBL_CUSTOMERS.CUSTOMERID primary key. Live reference match rate, "
            "duplicate behavior and row preservation have not yet been validated; "
            "keep this relationship disabled until read-only validation completes."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="case_party_office",
        left_entity="case",
        left_column="PartyOfficeId",
        right_entity="party_office",
        right_column="PARTYOFFICEID",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Physical metadata confirms Cases.PartyOfficeId and the declared "
            "PARTYOFFICES.PARTYOFFICEID primary key. Live reference match rate, "
            "duplicate behavior and row preservation have not yet been validated; "
            "keep this relationship disabled until read-only validation completes."
        ),
        production_ready=False,
    ),


    OracleRelationshipMapping(
        name="party_office_instruction_address",
        left_entity="party_office_instruction",
        left_column="OfficeAddressId",
        right_entity="office_address",
        right_column="OfficeAddressId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Oracle metadata declares an enabled, validated foreign key from "
            "PartyOfficeInstructions.OfficeAddressId to OfficeAddress.OfficeAddressId. "
            "Live row-count, NULL, match-rate and row-preservation checks have not "
            "yet been completed; keep this relationship disabled pending validation."
        ),
        production_ready=False,
    ),


    OracleRelationshipMapping(
        name="multi_office_case_case",
        left_entity="multi_office_case",
        left_column="CaseId",
        right_entity="case",
        right_column="CaseId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Oracle metadata declares a validated foreign key from "
            "MultiOfcCases.CaseId to Cases.CaseId. Live row counts, match rates "
            "and duplicate fan-out have not yet been validated; keep disabled."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="multi_office_case_address",
        left_entity="multi_office_case",
        left_column="OfficeAddressId",
        right_entity="office_address",
        right_column="OfficeAddressId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Oracle metadata declares a validated foreign key from "
            "MultiOfcCases.OfficeAddressId to OfficeAddress.OfficeAddressId. "
            "Live row counts, match rates and duplicate fan-out have not yet "
            "been validated; keep disabled."
        ),
        production_ready=False,
    ),


    OracleRelationshipMapping(
        name="cibs_deferment_consumer",
        left_entity="cibs_deferment",
        left_column="CUST_ID",
        right_entity="consumer",
        right_column="CUSTOMERID",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Candidate customer identifier reference is covered by the read-only "
            "CIBS validation script; live counts and match-rate output must be "
            "reviewed before enabling this relationship."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="cibs_withdrawal_consumer",
        left_entity="cibs_deferment_withdrawal",
        left_column="CUST_ID",
        right_entity="consumer",
        right_column="CUSTOMERID",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Candidate customer identifier reference is covered by the read-only "
            "CIBS validation script; live counts and match-rate output must be "
            "reviewed before enabling this relationship."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="cibs_withdrawal_parent_deferment",
        left_entity="cibs_deferment_withdrawal",
        left_column="PARENT_DOC_ID",
        right_entity="cibs_deferment",
        right_column="DOC_ID",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Candidate parent-document reference is covered by the read-only "
            "CIBS validation script; live counts and match-rate output must be "
            "reviewed before enabling this relationship."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="cibs_deferment_ro_user",
        left_entity="cibs_deferment",
        left_column="RO_USER_ID",
        right_entity="cibs_user",
        right_column="USER_ID",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Candidate regional-office user reference is covered by the read-only "
            "CIBS validation script; live counts and match-rate output must be "
            "reviewed before enabling this relationship."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="cibs_deferment_operation_unit_user",
        left_entity="cibs_deferment",
        left_column="OU_ID",
        right_entity="cibs_user",
        right_column="USER_ID",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Candidate operation-unit user reference is covered by the read-only "
            "CIBS validation script; live counts and match-rate output must be "
            "reviewed before enabling this relationship."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="cibs_withdrawal_user",
        left_entity="cibs_deferment_withdrawal",
        left_column="USER_ID",
        right_entity="cibs_user",
        right_column="USER_ID",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Candidate withdrawal user reference is covered by the read-only "
            "CIBS validation script; live counts and match-rate output must be "
            "reviewed before enabling this relationship."
        ),
        production_ready=False,
    ),


    OracleRelationshipMapping(
        name="counsel_engagement_case",
        left_entity="counsel_engagement",
        left_column="CaseId",
        right_entity="case",
        right_column="CaseId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Candidate CounselEngagements.CaseId to Cases.CaseId reference. "
            "The read-only validation script must be run and its live match-rate, "
            "duplicate and row-preservation results reviewed before enabling."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="counsel_engagement_advocate",
        left_entity="counsel_engagement",
        left_column="AdvocateId",
        right_entity="advocate",
        right_column="AdvocateId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Candidate CounselEngagements.AdvocateId to AdvocateInformation.AdvocateId "
            "reference. The read-only validation script must be run and its live "
            "match-rate, duplicate and row-preservation results reviewed before enabling."
        ),
        production_ready=False,
    ),
    OracleRelationshipMapping(
        name="case_approval_case",
        left_entity="case_approval",
        left_column="CaseId",
        right_entity="case",
        right_column="CaseId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Candidate CaseApproval.CaseId to Cases.CaseId reference. Live match-rate, "
            "duplicate and row-preservation validation is required before enabling."
        ),
        production_ready=False,
    ),


    OracleRelationshipMapping(
        name="fir_detection_case",
        left_entity="fir_detection",
        left_column="CASE_ID",
        right_entity="case",
        right_column="CaseId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "TBL_FIR_DETECTION declares CASE_ID as its primary key and Cases.CaseId "
            "is the parent primary key. Live match-rate, NULL and row-preservation "
            "metrics have not yet been reviewed; keep the relationship disabled."
        ),
        production_ready=False,
    ),

)


# Tables intentionally not enabled for general search. Some contain credentials,
# access-control data, customer PII, historical/deleted records, or unresolved
# semantics/joins. They remain discoverable through metadata inspection only.
EXCLUDED_TABLES: Mapping[str, str] = MappingProxyType({
        "USERS": "Authentication and user personal data.",
    "Users": "Authentication and user personal data.",
    "SESSIONS": "Session payloads and network identifiers.",
    "PERSONAL_ACCESS_TOKENS": "Authentication tokens.",
    "PASSWORD_RESET_TOKENS": "Password-reset credentials.",
    "ACTIVITY_LOGS": "User activity and network metadata; separate audit policy required.",
    "Cases_History": "Historical snapshots are not current case records.",
    "CASES_HISTORY": "Historical snapshots are not current case records.",
    "CASES_DEL_HISTORY": "Deleted case records are excluded from current search.",
    "CaseProceeding_History": "Historical snapshots are not current proceedings.",
    "CASE_PROCEEDING_HISTORY": "Historical snapshots are not current proceedings.",
    "CASEPROCEEDING_DEL_HISTORY": "Deleted proceedings are excluded from current search.",
})


def _logical_oracle_type(data_type: str) -> str | None:
    """Normalize Oracle scalar types to the manifest's logical field types."""
    normalized = data_type.upper().strip()
    if normalized.startswith(("DATE", "TIMESTAMP")):
        return "date"
    if normalized.startswith(("NUMBER", "FLOAT", "INTEGER", "DECIMAL")):
        return "numeric"
    if normalized.startswith(
        ("VARCHAR", "NVARCHAR", "CHAR", "NCHAR", "CLOB", "NCLOB", "LONG")
    ):
        return "text"
    return None


def validate_oracle_mappings(
    tables: tuple[OracleTable, ...],
) -> tuple[str, ...]:
    """Return mapping errors against live Oracle metadata; never auto-expand."""
    discovered = {table.name: table for table in tables}
    errors: list[str] = []

    for entity in ORACLE_ENTITIES.values():
        table = discovered.get(entity.table)
        if table is None:
            errors.append(f"Missing mapped table: {entity.table}")
            continue

        # Oracle drivers may normalize unquoted identifiers (for example CNIC)
        # to lowercase during reflection. Resolve names case-insensitively while
        # preserving the exact physical spelling in the manifest and SQL layer.
        columns_by_name = {column.name.casefold(): column for column in table.columns}
        available_columns = set(columns_by_name)
        for key_column in entity.key_columns:
            if key_column.casefold() not in available_columns:
                errors.append(f"Missing key column: {entity.table}.{key_column}")

        if entity.key_review == "declared_primary_key":
            actual_pk = tuple(table.primary_key)
            if tuple(item.casefold() for item in actual_pk) != tuple(
                item.casefold() for item in entity.key_columns
            ):
                errors.append(
                    f"Primary-key mismatch for {entity.table}: "
                    f"expected {entity.key_columns}, found {actual_pk}"
                )

        for logical_name, field in entity.fields.items():
            if field.column.casefold() not in available_columns:
                errors.append(
                    f"Missing mapped column: {entity.table}.{field.column} "
                    f"(logical field {entity.entity}.{logical_name})"
                )
                continue

            actual_type = _logical_oracle_type(
                columns_by_name[field.column.casefold()].data_type
            )
            if actual_type != field.data_type:
                errors.append(
                    f"Data-type mismatch for {entity.table}.{field.column}: "
                    f"expected {field.data_type}, found "
                    f"{actual_type or columns_by_name[field.column.casefold()].data_type}"
                )

    for relation in ORACLE_RELATIONSHIPS:
        left = ORACLE_ENTITIES[relation.left_entity]
        right = ORACLE_ENTITIES[relation.right_entity]
        left_table = discovered.get(left.table)
        right_table = discovered.get(right.table)
        if left_table is None or right_table is None:
            continue
        left_columns = {column.name.casefold() for column in left_table.columns}
        right_columns = {column.name.casefold() for column in right_table.columns}
        if relation.left_column.casefold() not in left_columns:
            errors.append(f"Missing join column: {left.table}.{relation.left_column}")
        if relation.right_column.casefold() not in right_columns:
            errors.append(f"Missing join column: {right.table}.{relation.right_column}")

    return tuple(errors)


__all__ = [
    "EXCLUDED_TABLES",
    "ORACLE_ENTITIES",
    "ORACLE_RELATIONSHIPS",
    "OracleEntityMapping",
    "OracleFieldMapping",
    "OracleRelationshipMapping",
    "validate_oracle_mappings",
]
