"""Reviewed, fail-closed mappings for the LMS Oracle test schema.

Only explicitly listed columns may be exposed to Smart Search. Physical Oracle
identifiers preserve their exact quoted/mixed-case spelling. This manifest is
metadata only; it does not execute queries or imply that unverified joins are
safe for production.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from app.database.oracle_metadata import OracleColumn, OracleTable


@dataclass(frozen=True, slots=True)
class OracleFieldMapping:
    """Logical search field mapped to one reviewed physical Oracle column."""

    column: str
    label: str
    data_type: str
    displayable: bool = True
    filterable: bool = True
    sortable: bool = False
    virtual: bool = False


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
    right_column_cast: str | None = None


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
    "consumer": OracleEntityMapping(
        entity="consumer",
        table="TBL_CUSTOMERS",
        key_columns=("CUSTOMERID",),
        key_review="candidate_key_not_declared_primary_key",
        fields=_fields(
            customer_id=OracleFieldMapping("CUSTOMERID", "Customer ID", "numeric"),
            customer_name=OracleFieldMapping("CUSTOMERNAME", "Customer Name", "text"),
            address=OracleFieldMapping("ADDRESS", "Address", "text"),
            reference_number=OracleFieldMapping("REFERENCENO", "Reference Number", "text"),
            sanctioned_load=OracleFieldMapping("SANCTIONEDLOAD", "Sanctioned Load", "numeric"),
            tariff=OracleFieldMapping("TARIFF", "Tariff", "text"),
            contact_no=OracleFieldMapping("CONTACTNO", "Contact Number", "text"),
            feeder_code=OracleFieldMapping("FEEDERCODE", "Feeder Code", "numeric"),
            feeder_name=OracleFieldMapping("FEEDERNAME", "Feeder Name", "text"),
            grid_code=OracleFieldMapping("GRIDCODE", "Grid Code", "numeric"),
            grid_name=OracleFieldMapping("GRIDNAME", "Grid Name", "text"),
            subdivision_code=OracleFieldMapping("SUBDIVCODE", "Sub-Division Code", "numeric"),
            subdivision_name=OracleFieldMapping("SUBDIVNAME", "Sub-Division Name", "text"),
            division_code=OracleFieldMapping("DIVCODE", "Division Code", "numeric"),
            division_name=OracleFieldMapping("DIVNAME", "Division Name", "text"),
            circle_code=OracleFieldMapping("CIRCODE", "Circle Code", "numeric"),
            circle_name=OracleFieldMapping("CIRNAME", "Circle Name", "text"),
            region_code=OracleFieldMapping("REGCODE", "Region Code", "numeric"),
            region_name=OracleFieldMapping("REGNAME", "Region Name", "text"),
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
            color_code_label=OracleFieldMapping(
                "CaseId", "Color Code", "text",
                filterable=False, sortable=False, virtual=True,
            ),
            category=OracleFieldMapping("CaseStatusId", "Category", "numeric", displayable=False, filterable=False, sortable=False),
            category_label=OracleFieldMapping(
                "Status", "Category", "text", filterable=False, sortable=False,
                virtual=True,
            ),
            case_type=OracleFieldMapping("CaseType", "Case Type", "text", filterable=False, sortable=False, virtual=True),
            # UI labels retained as NULL placeholders until an approved
            # Cases-to-lookup relationship is validated. Their source IDs
            # remain hidden and are never substituted for the labels.
            office_name=OracleFieldMapping("OfficeId", "Office", "text", filterable=False, sortable=False, virtual=True),
            court_name=OracleFieldMapping("CourtId", "Court", "text", filterable=False, sortable=False, virtual=True),
            party_office_name=OracleFieldMapping("PartyOfficeId", "Party Office", "text", filterable=False, sortable=False, virtual=True),
            counsel_engaged_label=OracleFieldMapping("CaseId", "Counsel Engaged", "text", filterable=False, sortable=False, virtual=True),
            decided_date_label=OracleFieldMapping("DateOfOrder", "Decided Date", "date", filterable=False, sortable=False, virtual=True),
            next_hearing_label=OracleFieldMapping("CaseId", "Next Date", "date", filterable=False, sortable=False, virtual=True),
            age_case_months=OracleFieldMapping("InstitutionDate", "Age of Case (months)", "numeric", filterable=False, sortable=False, virtual=True),
            age_stay_months=OracleFieldMapping("StayOrderDate", "Age of Stay (months)", "numeric", filterable=False, sortable=False, virtual=True),
            total_amount_involved_label=OracleFieldMapping("CaseId", "Total Amount Involved", "numeric", filterable=False, sortable=False, virtual=True),
            total_amount_recoverable_label=OracleFieldMapping("CaseId", "Total Amount Recoverable", "numeric", filterable=False, sortable=False, virtual=True),
            amount_deferred_label=OracleFieldMapping("CaseId", "Amount Deferred", "numeric", filterable=False, sortable=False, virtual=True),
            tariff_label=OracleFieldMapping("CaseId", "Tariff", "text", filterable=False, sortable=False, virtual=True),
            # Reconcile Cases grid labels retained as NULL until their source
            # relationships/aggregations are independently validated.
            consumer_name=OracleFieldMapping("CaseId", "Consumer", "text", filterable=False, sortable=False, virtual=True),
            last_deferred_by=OracleFieldMapping("CaseId", "Last Deferred By", "text", filterable=False, sortable=False, virtual=True),
            reconcile_ro=OracleFieldMapping("CaseId", "RO", "text", filterable=False, sortable=False, virtual=True),
            reconcile_orders=OracleFieldMapping("CaseId", "Orders", "text", filterable=False, sortable=False, virtual=True),
            first_deferred_date=OracleFieldMapping("CaseId", "First Deferred", "date", filterable=False, sortable=False, virtual=True),
            last_deferred_date=OracleFieldMapping("CaseId", "Last Deferred", "date", filterable=False, sortable=False, virtual=True),
            withdrawn_amount=OracleFieldMapping("CaseId", "Withdrawn", "numeric", filterable=False, sortable=False, virtual=True),
            still_deferred_amount=OracleFieldMapping("CaseId", "Still Deferred", "numeric", filterable=False, sortable=False, virtual=True),
            reconcile_deferred_amount=OracleFieldMapping("CaseId", "Deferred", "numeric", filterable=False, sortable=False, virtual=True),
            status=OracleFieldMapping("Status", "Case Status", "numeric", displayable=False, filterable=True, sortable=True),
            filing_date=OracleFieldMapping("InstitutionDate", "Institution Date", "date", sortable=True),
            file_number=OracleFieldMapping("FileNo", "File Number", "text", sortable=True),
            diary_number=OracleFieldMapping("DiaryNo", "Diary Number", "text", sortable=True),
            plaintiff=OracleFieldMapping("Plaintiff", "Plaintiff", "text"),
            defendant=OracleFieldMapping("Defendant", "Defendant", "text"),
            judge_name=OracleFieldMapping("JudgeName", "Judge Name", "text"),
            remarks=OracleFieldMapping("Remarks", "Remarks", "text"),
            engagement_letter_number=OracleFieldMapping("EngagementLetterNo", "Engagement Letter Number", "text"),
            # Fee Bills UI columns retained as explicit NULL placeholders until
            # the report SQL confirms their source tables and row semantics.
            bill_submission_date=OracleFieldMapping(
                "CaseId", "Bill Submission Date", "date",
                filterable=False, sortable=False, virtual=True,
            ),
            fee_bills_file_number=OracleFieldMapping(
                "CaseId", "File No", "text",
                filterable=False, sortable=False, virtual=True,
            ),
            engagement_letter_number_date=OracleFieldMapping(
                "CaseId", "Engagement Letter No. Date", "date",
                filterable=False, sortable=False, virtual=True,
            ),
            amount_involved_if_any=OracleFieldMapping(
                "CaseId", "Amount Involved if Any", "numeric",
                filterable=False, sortable=False, virtual=True,
            ),
            fee_amount=OracleFieldMapping(
                "CaseId", "Fee Amount", "numeric",
                filterable=False, sortable=False, virtual=True,
            ),
            payment_type_label=OracleFieldMapping(
                "CaseId", "Payment Type", "text",
                filterable=False, sortable=False, virtual=True,
            ),
            fee_bills_label=OracleFieldMapping(
                "CaseId", "Fee Bills", "text",
                filterable=False, sortable=False, virtual=True,
            ),
            fee_bill_approved_label=OracleFieldMapping(
                "CaseId", "Fee Bill Approved", "text",
                filterable=False, sortable=False, virtual=True,
            ),
            diary_date=OracleFieldMapping("DiaryDate", "Diary Date", "date"),
            court_id=OracleFieldMapping("CourtId", "Court ID", "numeric", displayable=False),
            date_of_stay=OracleFieldMapping("DateOfStay", "Date of Stay", "date"),
            nature_of_stay=OracleFieldMapping("NatureOfStay", "Nature of Stay", "text"),
            nature_of_case_id=OracleFieldMapping("NatureOfCaseId", "Nature of Case ID", "numeric", displayable=False),
            nature_of_dispute_id=OracleFieldMapping("NatureOfDisputeId", "Nature of Dispute ID", "numeric", displayable=False),
            count_flag=OracleFieldMapping("IscountFlag", "Count Flag", "numeric"),
            case_status_id=OracleFieldMapping("CaseStatusId", "Case Status ID", "numeric", displayable=False),
            case_status_date=OracleFieldMapping("CaseStatusDatetime", "Case Status Date", "date"),
            reference_number=OracleFieldMapping("ReferenceNo", "Reference Number", "text"),
            subdivision_code=OracleFieldMapping("SubdivisionCode", "Subdivision Code", "numeric", displayable=False),
            poa_number=OracleFieldMapping("POANo", "POA Number", "numeric"),
            counsel_fee=OracleFieldMapping("CounselFee", "Counsel Fee", "numeric"),
            computer_number=OracleFieldMapping("ComputerNo", "Computer Number", "text"),
            computer_date=OracleFieldMapping("ComputerDate", "Computer Date", "date"),
            printing_date=OracleFieldMapping("PrintingDate", "Printing Date", "date"),
            office_id=OracleFieldMapping("OfficeId", "Office ID", "numeric", displayable=False),
            party_office_id=OracleFieldMapping("PartyOfficeId", "Party Office ID", "numeric", displayable=False),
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
            added_by=OracleFieldMapping("AddedBy", "Entered By ID", "numeric", displayable=False),
            entered_by_user_id=OracleFieldMapping("AddedBy", "Entered By (User ID)", "numeric", displayable=False),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date"),
            advocate_id=OracleFieldMapping("AdvocateId", "Advocate ID", "numeric", displayable=False),
            billing_verification=OracleFieldMapping("BillingVerification", "Billing Verification", "numeric"),
            billing_verification_date=OracleFieldMapping("BillingVerificationDate", "Billing Verification Date", "date"),
            circle_code=OracleFieldMapping("CircleCode", "Circle Code", "text", displayable=False),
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
            contact_no=OracleFieldMapping("ContactNo", "Advocate Contact", "text"),
            ntn=OracleFieldMapping("NTNNo", "NTN No", "text"),
            city_code=OracleFieldMapping("CityCode", "City / Station Code", "numeric", sortable=True),
            address=OracleFieldMapping("Address", "Advocate Address", "text"),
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
            name_contact=OracleFieldMapping("AdvocateName", "Advocate Name / Contact No", "text", sortable=False),
            station_label=OracleFieldMapping("CityCode", "Station", "text", filterable=False, sortable=False, virtual=True),
            total_cases_label=OracleFieldMapping("AdvocateId", "Total", "numeric", filterable=False, sortable=False, virtual=True),
            win_count_label=OracleFieldMapping("AdvocateId", "Win", "numeric", filterable=False, sortable=False, virtual=True),
            loss_count_label=OracleFieldMapping("AdvocateId", "Loss", "numeric", filterable=False, sortable=False, virtual=True),
            win_percentage_label=OracleFieldMapping("AdvocateId", "Win %", "numeric", filterable=False, sortable=False, virtual=True),
            assigned_in_year_label=OracleFieldMapping("AdvocateId", "Assigned in Year", "numeric", filterable=False, sortable=False, virtual=True),
            activity_label=OracleFieldMapping("AdvocateId", "Activity", "text", filterable=False, sortable=False, virtual=True),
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
            case_status_id=OracleFieldMapping("CaseStatusId", "Case Status ID", "numeric", displayable=False),
            disputed_amount=OracleFieldMapping("DisputedAmount", "Disputed Amount", "numeric"),
            deferred_amount=OracleFieldMapping("DeferredAmount", "Deferred Amount", "numeric"),
            recovered_amount=OracleFieldMapping("RecoveredAmount", "Recoverable Amount", "numeric"),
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
            nature_of_case_label=OracleFieldMapping(
                "DirectionCaseId", "Nature of Case", "text",
                filterable=False, sortable=False, virtual=True,
            ),
            forwarded_on_label=OracleFieldMapping(
                "DirectionCaseId", "Court Order Forwarded By Manager Legal On", "date",
                filterable=False, sortable=False, virtual=True,
            ),
            remarks_label=OracleFieldMapping(
                "DirectionCaseId", "Remarks", "text",
                filterable=False, sortable=False, virtual=True,
            ),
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
            # Monthly Payments Due aliases use the approved payment entity and its
            # PaymentId row grain. Advance/Full Payment remain explicit NULLs:
            # PaymentType values and the LMS split calculation are not evidenced.
            monthly_status=OracleFieldMapping("Status", "Status", "text", sortable=True),
            monthly_added_on=OracleFieldMapping("AddedDatetime", "Added On", "date", sortable=True),
            monthly_payment=OracleFieldMapping("Amount", "Payment", "numeric", sortable=True),
            monthly_dispatch_number=OracleFieldMapping("DispatchNo", "Dispatch No", "text"),
            advance_payment_label=OracleFieldMapping(
                "PaymentId", "Advance Payment", "numeric",
                filterable=False, sortable=False, virtual=True,
            ),
            full_payment_label=OracleFieldMapping(
                "PaymentId", "Full Payment", "numeric",
                filterable=False, sortable=False, virtual=True,
            ),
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
            user_name=OracleFieldMapping("UserIdRef", "User Name", "text", filterable=False, sortable=False, virtual=True),
            office_code=OracleFieldMapping("OfficeAddressId", "Office Code", "text", filterable=False, sortable=False, virtual=True),
            office_name=OracleFieldMapping("OfficeAddressId", "Office Name", "text", filterable=False, sortable=False, virtual=True),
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
            category_label=OracleFieldMapping(
                "CourtId", "Category", "text",
                filterable=False, sortable=False, virtual=True,
            ),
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
    "decision": OracleEntityMapping(
        entity="decision",
        table="Decisions",
        key_columns=("ROWID",),
        key_review="oracle_rowid_pseudocolumn_read_only",
        fields=_fields(
            decision_id=OracleFieldMapping("DecisionId", "Decision ID", "numeric"),
            case_id=OracleFieldMapping("CaseId", "Case ID", "numeric"),
            decision_details=OracleFieldMapping("DecisionDetails", "Decision Details", "text"),
            added_by=OracleFieldMapping("AddedBy", "Added By", "numeric"),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date", sortable=True),
            updated_by=OracleFieldMapping("UpdatedBy", "Updated By", "numeric"),
            updated_datetime=OracleFieldMapping("UpdatedDatetime", "Updated Date/Time", "date", sortable=True),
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
    "subdivision_hierarchy": OracleEntityMapping(
        entity="subdivision_hierarchy",
        table="TBL_SUBDIV_HIERARCHY",
        key_columns=("SUBDIV_CODE",),
        key_review="candidate_key_live_validated_unique",
        fields=_fields(
            subdivision_code=OracleFieldMapping("SUBDIV_CODE", "Subdivision Code", "text", displayable=False, sortable=True),
            subdivision_name=OracleFieldMapping("SUBDIV_NAME", "Subdivision", "text", sortable=True),
            division_code=OracleFieldMapping("DIV_CODE", "Division Code", "text", displayable=False, sortable=True),
            division_name=OracleFieldMapping("DIV_NAME", "Division", "text", sortable=True),
            circle_code=OracleFieldMapping("CIR_CODE", "Circle Code", "text", displayable=False, sortable=True),
            circle_name=OracleFieldMapping("CIR_NAME", "Circle", "text", sortable=True),
            region_code=OracleFieldMapping("REG_CODE", "Region Code", "text", displayable=False, sortable=True),
            region_name=OracleFieldMapping("REG_NAME", "Region", "text", sortable=True),
        ),
    ),
    "lms_user": OracleEntityMapping(
        entity="lms_user",
        table="Users",
        key_columns=("UserId",),
        key_review="candidate_key_live_validated_unique",
        fields=_fields(
            user_id=OracleFieldMapping("UserId", "LMS User ID", "numeric", displayable=False),
            user_name=OracleFieldMapping("UserName", "Entered By", "text", sortable=True),
        ),
    ),
    "case_status": OracleEntityMapping(
        entity="case_status",
        table="CaseStatus",
        key_columns=("CaseStatusId",),
        key_review="candidate_key_live_validated_unique",
        fields=_fields(
            case_status_id=OracleFieldMapping("CaseStatusId", "Case Status ID", "numeric"),
            case_status_name=OracleFieldMapping("CaseStatusName", "Case Status Name", "text", sortable=True),
            status=OracleFieldMapping("Status", "Status", "numeric", sortable=True),
        ),
    ),
    "proceeding_case_status": OracleEntityMapping(
        entity="proceeding_case_status",
        table="CaseStatus",
        key_columns=("CaseStatusId",),
        key_review="candidate_key_live_validated_unique",
        fields=_fields(
            case_status_id=OracleFieldMapping("CaseStatusId", "Proceeding Case Status ID", "numeric", displayable=False),
            case_status_name=OracleFieldMapping("CaseStatusName", "Case Status", "text", sortable=True),
            status=OracleFieldMapping("Status", "Status", "numeric", sortable=True),
        ),
    ),
    "nature_of_case": OracleEntityMapping(
        entity="nature_of_case",
        table="NatureOfCase",
        key_columns=("NatureOfCaseId",),
        key_review="candidate_key_live_validated_unique",
        fields=_fields(
            nature_of_case_id=OracleFieldMapping("NatureOfCaseId", "Nature of Case ID", "numeric"),
            nature_of_case_name=OracleFieldMapping("NatureOfCaseName", "Nature of Case", "text", sortable=True),
            case_type_id=OracleFieldMapping("CaseTypeId", "Case Type ID", "numeric"),
            status=OracleFieldMapping("Status", "Status", "numeric", sortable=True),
        ),
    ),
    "nature_of_dispute": OracleEntityMapping(
        entity="nature_of_dispute",
        table="NatureOfDispute",
        key_columns=("NatureOfDisputeId",),
        key_review="candidate_key_live_validated_unique",
        fields=_fields(
            nature_of_dispute_id=OracleFieldMapping("NatureOfDisputeId", "Nature of Dispute ID", "numeric"),
            nature_of_dispute_name=OracleFieldMapping("NatureOfDisputeName", "Nature of Dispute", "text", sortable=True),
            case_type_id=OracleFieldMapping("CaseTypeId", "Case Type ID", "numeric"),
            status=OracleFieldMapping("Status", "Status", "numeric", sortable=True),
        ),
    ),
    "party_office": OracleEntityMapping(
        entity="party_office",
        table="PARTYOFFICES",
        key_columns=("PARTYOFFICEID",),
        key_review="declared_primary_key",
        fields=_fields(
            party_office_id=OracleFieldMapping("PARTYOFFICEID", "Party Office ID", "numeric"),
            party_office_name=OracleFieldMapping("PARTYOFFICENAME", "Party Office Name", "text", sortable=True),
            source_office_id=OracleFieldMapping("SOURCEOFFICEID", "Source Office ID", "numeric"),
            status=OracleFieldMapping("STATUS", "Party Office Status", "text", sortable=True),
            created_at=OracleFieldMapping("CREATED_AT", "Created At", "date", sortable=True),
            updated_at=OracleFieldMapping("UPDATED_AT", "Updated At", "date", sortable=True),
            circle_code=OracleFieldMapping("CIR_CODE", "Circle Code", "text", sortable=True),
            division_code=OracleFieldMapping("DIV_CODE", "Division Code", "text", sortable=True),
            subdivision_code=OracleFieldMapping("SUBDIV_CODE", "Subdivision Code", "text", sortable=True),
            hierarchy_label=OracleFieldMapping(
                "PARTYOFFICEID", "Circle / Division / Subdivision", "text",
                filterable=False, sortable=False, virtual=True,
            ),
            instructions_label=OracleFieldMapping(
                "PARTYOFFICEID", "Instructions", "text",
                filterable=False, sortable=False, virtual=True,
            ),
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
            instruction_text=OracleFieldMapping("InstructionText", "Instruction Text", "text"),
            status=OracleFieldMapping("Status", "Instruction Status", "numeric", sortable=True),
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
            created_at=OracleFieldMapping("CreatedAt", "Created At", "date", sortable=True),
        ),
    ),
    "case_attachment": OracleEntityMapping(
        entity="case_attachment",
        table="CaseAttachments",
        key_columns=("AttachmentId",),
        key_review="declared_primary_key",
        fields=_fields(
            attachment_id=OracleFieldMapping("AttachmentId", "Attachment ID", "numeric"),
            case_id=OracleFieldMapping("CaseId", "Case ID", "numeric"),
            file_name=OracleFieldMapping("FileName", "File Name", "text"),
            file_path=OracleFieldMapping("FilePath", "File Path", "text"),
            comments=OracleFieldMapping("Comments", "Comments", "text"),
            status=OracleFieldMapping("Status", "Status", "numeric"),
            added_by=OracleFieldMapping("AddedBy", "Added By", "numeric"),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date"),
        ),
    ),
    "document": OracleEntityMapping(
        entity="document",
        table="Documents",
        key_columns=("DocumentId",),
        key_review="candidate_key_live_validated_unique",
        fields=_fields(
            document_id=OracleFieldMapping("DocumentId", "Document ID", "numeric"),
            case_id=OracleFieldMapping("CaseId", "Case ID", "numeric"),
            document_type_id=OracleFieldMapping("DocumentTypeId", "Document Type ID", "text"),
            document_name=OracleFieldMapping("DocumentName", "Document Name", "text"),
            document_path=OracleFieldMapping("DocumentPath", "Document Path", "text"),
            status=OracleFieldMapping("Status", "Status", "numeric"),
            added_by=OracleFieldMapping("AddedBy", "Added By", "numeric"),
            updated_by=OracleFieldMapping("UpdatedBy", "Updated By", "numeric"),
            added_datetime=OracleFieldMapping("AddedDatetime", "Added Date/Time", "date"),
            updated_datetime=OracleFieldMapping("UpdatedDatetime", "Updated Date/Time", "date"),
        ),
    ),
    "document_record": OracleEntityMapping(
        entity="document_record",
        table="DOCUMENTS",
        key_columns=("DOCUMENTID",),
        key_review="declared_primary_key",
        fields=_fields(
            document_id=OracleFieldMapping("DOCUMENTID", "Document ID", "numeric"),
            case_id=OracleFieldMapping("CASEID", "Case ID", "numeric"),
            document_type_id=OracleFieldMapping("DOCUMENTTYPEID", "Document Type ID", "text"),
            document_name=OracleFieldMapping("DOCUMENTNAME", "Document Name", "text"),
            document_path=OracleFieldMapping("DOCUMENTPATH", "Document Path", "text"),
            status=OracleFieldMapping("STATUS", "Status", "text"),
            added_by=OracleFieldMapping("ADDEDBY", "Added By", "numeric"),
            updated_by=OracleFieldMapping("UPDATEDBY", "Updated By", "numeric"),
            added_datetime=OracleFieldMapping("ADDEDDATETIME", "Added Date/Time", "date"),
            updated_datetime=OracleFieldMapping("UPDATEDDATETIME", "Updated Date/Time", "date"),
            created_at=OracleFieldMapping("CREATED_AT", "Created At", "date"),
            updated_at=OracleFieldMapping("UPDATED_AT", "Updated At", "date"),
        ),
    ),
    "legacy_document": OracleEntityMapping(
        entity="legacy_document",
        table="DOCUMENTSOLD",
        key_columns=("ROWID",),
        key_review="oracle_rowid_pseudocolumn_read_only",
        fields=_fields(
            document_id=OracleFieldMapping("DOCUMENTID", "Document ID", "numeric"),
            document_name=OracleFieldMapping("DOCUMENTNAME", "Document Name", "text"),
            document_details=OracleFieldMapping("DOCUMENTDETAILS", "Document Details", "text"),
            plaintiff=OracleFieldMapping("PLAINTIFF", "Plaintiff", "text"),
            written_statement=OracleFieldMapping("WRITTENSTATEMENT", "Written Statement", "text"),
            comments=OracleFieldMapping("COMMENTS", "Comments", "text"),
            reply=OracleFieldMapping("REPLY", "Reply", "text"),
            applicator_of_affidevit=OracleFieldMapping("APPLICATOROFAFFIDEVIT", "Applicator of Affidavit", "text"),
            power_of_atorny=OracleFieldMapping("POWEROFATORNY", "Power of Attorney", "text"),
            engagement_letter=OracleFieldMapping("ENGAGEEMNTLETTER", "Engagement Letter", "text"),
            copy_of_decision=OracleFieldMapping("COPYOFDECISION", "Copy of Decision", "text"),
            noting_sheet=OracleFieldMapping("NOTINGSHEET", "Noting Sheet", "text"),
            appeal=OracleFieldMapping("APPEAL", "Appeal", "text"),
            written_letter=OracleFieldMapping("WRITTENLETTER", "Written Letter", "text"),
            aor=OracleFieldMapping("AOR", "AOR", "text"),
            case_id=OracleFieldMapping("CASEID", "Case ID", "numeric"),
            added_by=OracleFieldMapping("ADDEDBY", "Added By", "numeric"),
            updated_by=OracleFieldMapping("UPDATEDBY", "Updated By", "numeric"),
            added_datetime=OracleFieldMapping("ADDEDDATETIME", "Added Date/Time", "date"),
            updated_datetime=OracleFieldMapping("UPDATEDDATETIME", "Updated Date/Time", "date"),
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
    )
})



# Only original LMS screens/reports may be used as result-table base entities.
# Other registry entities are supporting lookups, relationship targets, or
# unverified physical data sources; they must never become standalone modules.
ORACLE_SEARCHABLE_ENTITIES = frozenset({
    "case",
    "advocate",
    "consumer",
    "case_proceeding",
    "direction_case",
    "court_clerk",
    "court",
    "office",
    "party_office",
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
            "All 51,066 cases have at least one proceeding. A separate live "
            "aggregate audit verified HearingDateStatus: 51,065 rows are marked "
            "1, 104,911 are marked 0, and there are no NULL or other values; all "
            "51,065 marked rows reference existing cases, no case has multiple "
            "marked rows, and exactly one case has no marked current proceeding. "
            "The current-report adapter must therefore retain its LEFT OUTER "
            "semantics so that the one case without a marked current proceeding " 
            "remains in the report with NULL proceeding fields. Approved for "
            "INNER JOIN with parent-key pagination and bounded separate child "
            "retrieval; current-proceeding report semantics remain a separate "
            "screen-level rule."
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
        name="case_status_lookup",
        left_entity="case",
        left_column="CaseStatusId",
        right_entity="case_status",
        right_column="CaseStatusId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Live read-only lookup validation: CaseStatus contains 18 rows; "
            "CaseStatusId is non-null and unique with zero duplicate groups. "
            "All 51,066 non-null Cases.CaseStatusId references matched. "
            "LEFT OUTER JOIN preserves case rows and exposes the verified "
            "CaseStatusName label."
        ),
        production_ready=True,
    ),
    OracleRelationshipMapping(
        name="proceeding_case_status_lookup",
        left_entity="case_proceeding",
        left_column="CaseStatusId",
        right_entity="proceeding_case_status",
        right_column="CaseStatusId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Live read-only lookup validation: CaseStatus contains 18 rows; "
            "CaseStatusId is non-null and unique with zero duplicate groups. "
            "All 155,976 non-null CaseProceeding.CaseStatusId references matched. "
            "LEFT OUTER JOIN preserves proceeding rows and exposes the validated "
            "CaseStatusName label for the latest proceeding."
        ),
        production_ready=True,
    ),
    OracleRelationshipMapping(
        name="case_entered_by_user",
        left_entity="case",
        left_column="AddedBy",
        right_entity="lms_user",
        right_column="UserId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Live read-only validation: Users contains 342 rows; UserId is "
            "non-null and unique with zero duplicate groups. Of 51,066 non-null "
            "Cases.AddedBy references, 51,065 matched and one did not. "
            "UserName is non-null for every matched row and the LEFT OUTER JOIN "
            "has no fan-out; the unmatched case remains with a NULL label."
        ),
        production_ready=True,
    ),
    OracleRelationshipMapping(
        name="case_subdivision_hierarchy",
        left_entity="case",
        left_column="SubdivisionCode",
        right_entity="subdivision_hierarchy",
        right_column="SUBDIV_CODE",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Live read-only validation of TBL_SUBDIV_HIERARCHY: 221 rows; "
            "SUBDIV_CODE is non-null, numeric, unique, and has zero duplicate "
            "groups. All eight hierarchy code/name columns are populated for "
            "all 221 rows. Of 51,065 non-null Cases.SubdivisionCode values, "
            "49,764 match using an explicit numeric comparison; the LEFT OUTER "
            "JOIN returns all 51,066 case rows with no fan-out. The 1,301 "
            "unmatched/non-null references remain preserved with NULL hierarchy "
            "labels. Cases.SubdivisionCode is NUMBER while SUBDIV_CODE is "
            "VARCHAR2, so the adapter explicitly applies TO_NUMBER to the "
            "validated numeric lookup key."
        ),
        right_column_cast="number",
        production_ready=True,
    ),
    OracleRelationshipMapping(
        name="case_nature_of_case_lookup",
        left_entity="case",
        left_column="NatureOfCaseId",
        right_entity="nature_of_case",
        right_column="NatureOfCaseId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Live read-only lookup validation: NatureOfCase contains 29 rows; "
            "NatureOfCaseId is non-null and unique with zero duplicate groups. "
            "All 51,066 non-null Cases.NatureOfCaseId references matched. "
            "LEFT OUTER JOIN preserves case rows and exposes NatureOfCaseName. "
            "CaseTypeId remains an independent lookup attribute; no mapping "
            "to Cases.CaseType is inferred."
        ),
        production_ready=True,
    ),
    OracleRelationshipMapping(
        name="case_nature_of_dispute_lookup",
        left_entity="case",
        left_column="NatureOfDisputeId",
        right_entity="nature_of_dispute",
        right_column="NatureOfDisputeId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence=(
            "Live read-only lookup validation: NatureOfDispute contains 45 rows; "
            "NatureOfDisputeId is non-null and unique with zero duplicate groups. "
            "All 51,066 non-null Cases.NatureOfDisputeId references matched. "
            "LEFT OUTER JOIN preserves case rows and exposes NatureOfDisputeName. "
            "CaseTypeId remains an independent lookup attribute; no mapping "
            "to Cases.CaseType is inferred."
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
        production_ready=True,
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
        production_ready=True,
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
        production_ready=True,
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
        production_ready=True,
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
        production_ready=True,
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
        production_ready=True,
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
        production_ready=True,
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
            "Oracle dictionary metadata: enabled, validated FK "
            "FK_LMS_POI_OFFICE from PartyOfficeInstructions.OfficeAddressId "
            "to OfficeAddress.OfficeAddressId. The instruction table currently "
            "has zero rows; LEFT OUTER JOIN preserves instruction records when populated."
        ),
        production_ready=True,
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
            "Oracle dictionary metadata: enabled, validated FK FK_MOC_Case "
            "from MultiOfcCases.CaseId to Cases.CaseId. The multi-office table "
            "currently has zero rows; LEFT OUTER JOIN preserves its records when populated."
        ),
        production_ready=True,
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
            "Oracle dictionary metadata: enabled, validated FK FK_MOC_Office "
            "from MultiOfcCases.OfficeAddressId to OfficeAddress.OfficeAddressId. "
            "The multi-office table currently has zero rows; LEFT OUTER JOIN "
            "preserves its records when populated."
        ),
        production_ready=True,
    ),
)


# Tables intentionally not enabled for general search. Some contain credentials,
# access-control data, customer PII, historical/deleted records, or unresolved
# semantics/joins. They remain discoverable through metadata inspection only.
EXCLUDED_TABLES: Mapping[str, str] = MappingProxyType({
    "USERS": "Authentication and user personal data.",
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


def _oracle_identifier_matches(expected: str, actual: str) -> bool:
    """Match exact Oracle names, or lowercase names normalized by SQLAlchemy.

    Mixed-case quoted identifiers remain case-sensitive. In particular,
    Documents and DOCUMENTS must not be treated as interchangeable objects.
    """
    return actual == expected or (
        actual == actual.lower() and actual.casefold() == expected.casefold()
    )


def _find_oracle_table(
    tables: tuple[OracleTable, ...], expected_name: str
) -> OracleTable | None:
    """Resolve one reflected table without conflating quoted mixed-case names."""
    exact = [table for table in tables if table.name == expected_name]
    if exact:
        return exact[0]
    normalized_by_name = {
        table.name: table
        for table in tables
        if table.name == table.name.lower()
        and table.name.casefold() == expected_name.casefold()
    }
    return next(iter(normalized_by_name.values())) if len(normalized_by_name) == 1 else None


def _oracle_table_has_column(table: OracleTable, expected: str) -> bool:
    return any(
        _oracle_identifier_matches(expected, column.name)
        for column in table.columns
    )


def _oracle_table_get_column(
    table: OracleTable, expected: str
) -> OracleColumn | None:
    exact = next(
        (column for column in table.columns if column.name == expected), None
    )
    if exact is not None:
        return exact
    matches = [
        column
        for column in table.columns
        if _oracle_identifier_matches(expected, column.name)
    ]
    return matches[0] if len(matches) == 1 else None


def validate_oracle_mappings(
    tables: tuple[OracleTable, ...],
) -> tuple[str, ...]:
    """Return mapping errors against live Oracle metadata; never auto-expand."""
    errors: list[str] = []

    for entity in ORACLE_ENTITIES.values():
        table = _find_oracle_table(tables, entity.table)
        if table is None:
            errors.append(f"Missing mapped table: {entity.table}")
            continue

        for key_column in entity.key_columns:
            if (
                entity.key_review == "oracle_rowid_pseudocolumn_read_only"
                and key_column == "ROWID"
            ):
                continue
            if not _oracle_table_has_column(table, key_column):
                errors.append(f"Missing key column: {entity.table}.{key_column}")

        if entity.key_review == "declared_primary_key":
            actual_pk = tuple(table.primary_key)
            if (
                len(actual_pk) != len(entity.key_columns)
                or any(
                    not _oracle_identifier_matches(expected, actual)
                    for expected, actual in zip(entity.key_columns, actual_pk)
                )
            ):
                errors.append(
                    f"Primary-key mismatch for {entity.table}: "
                    f"expected {entity.key_columns}, found {actual_pk}"
                )

        for logical_name, field in entity.fields.items():
            actual_column = _oracle_table_get_column(table, field.column)
            if actual_column is None:
                errors.append(
                    f"Missing mapped column: {entity.table}.{field.column} "
                    f"(logical field {entity.entity}.{logical_name})"
                )
                continue

            if field.virtual:
                # Virtual screen columns intentionally project NULL until an
                # independently verified source expression or relationship is
                # available. Their logical display type is not the type of the
                # physical anchor column used to retain a stable field entry.
                continue

            actual_type = _logical_oracle_type(actual_column.data_type)
            if actual_type != field.data_type:
                errors.append(
                    f"Data-type mismatch for {entity.table}.{field.column}: "
                    f"expected {field.data_type}, found "
                    f"{actual_type or actual_column.data_type}"
                )

    for relation in ORACLE_RELATIONSHIPS:
        left = ORACLE_ENTITIES[relation.left_entity]
        right = ORACLE_ENTITIES[relation.right_entity]
        left_table = _find_oracle_table(tables, left.table)
        right_table = _find_oracle_table(tables, right.table)
        if left_table is None or right_table is None:
            continue
        if not _oracle_table_has_column(left_table, relation.left_column):
            errors.append(f"Missing join column: {left.table}.{relation.left_column}")
        if not _oracle_table_has_column(right_table, relation.right_column):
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
