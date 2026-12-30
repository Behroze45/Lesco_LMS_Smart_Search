# Report UI-to-Oracle field reconciliation — first five reports

Branch: `party-office-field-integration`

Source evidence:
- `lms_ui_inventory.json` (37 captured pages; exact route headers, filters, controls)
- `lms_ui_oracle_reconciliation_full.csv` (UI element candidates and evidence notes)
- Oracle dictionary inventory `oracle_full_schema_inventory.json` (112 tables, 1,550 columns)
- Current reviewed entity manifest `app/database/oracle_lms_schema.py`
- Current relationship allowlist in `app/schema_registry/oracle_registry.py`

This document maps captured UI labels to exact physical source columns where the schema supports a defensible mapping. It does **not** claim the existing LMS report SQL, filtering predicates, row counts, ordering, or aggregation has been replicated. The CSV's own `mapped_candidate` labels are discovery hints, not final approval.

## 1. Pending Cases — `/app/lms/pending-case`

Captured headers (16): `#`, `CASE NO / CASE ID`, `FIR NO`, `FIR DATE`, `POLICE STATION`, `CASE TITLE`, `PLAINTIFF`, `DEFENDANT`, `ADVOCATE`, `COURT`, `INST. DATE`, `STATUS`, `SUBDIVISION`, `DIVISION`, `CIRCLE`, `REGION`.

Captured filters: Institution Date From/To, Entry Date From/To, Next Hearing From/To, Advocate.

| UI field | Physical source / field | Disposition |
|---|---|---|
| CASE NO / CASE ID | `Cases.CaseNo` (case identity remains `Cases.CaseId`) | Mapped |
| FIR NO / FIR DATE / POLICE STATION | `Cases.FIRNo`, `Cases.FIRDate`, `Cases.PoliceStation` | Mapped |
| CASE TITLE / PLAINTIFF / DEFENDANT | `Cases.CaseName`, `Cases.Plaintiff`, `Cases.Defendant` | Mapped |
| ADVOCATE | `Cases.AdvocateId` → `AdvocateInformation.AdvocateName` | Approved Case–Advocate LEFT OUTER relationship |
| INST. DATE | `Cases.InstitutionDate` | Mapped |
| STATUS | `Cases.CaseStatusId` → `CaseStatus.CaseStatusName` | Verified display lookup; Pending report predicate is separately `CaseStatusId NOT IN (10, 11)` |
| SUBDIVISION | `Cases.SubdivisionCode` → `TBL_SUBDIV_HIERARCHY` | Approved hierarchy LEFT OUTER relationship; label included |
| COURT | `Cases.CourtId` exists, but Cases-to-Courts matching was rejected (only 4 distinct values matched among 94) | Do not join; output label unresolved |
| DIVISION / CIRCLE / REGION | `TBL_SUBDIV_HIERARCHY` via `Cases.SubdivisionCode` | Approved hierarchy LEFT OUTER relationship; labels included |
| `#` | UI row ordinal | Presentation-only, not a database field |
| Institution Date From/To | `Cases.InstitutionDate` | Field candidate; exact inclusive/exclusive boundary not captured |
| Entry Date From/To | `Cases.AddedDatetime` is the candidate timestamp | Exact LMS predicate/timezone semantics not confirmed |
| Next Hearing From/To | `CaseProceeding.DateOfHearing` | Approved case–proceeding relationship exists; report's selection rule across multiple proceedings is unresolved |
| Advocate | `Cases.AdvocateId` / `AdvocateInformation.AdvocateName` | Approved relationship; matching semantics (exact/prefix) not captured |

**Validated report predicate:** live count reconciliation established `Cases.CaseStatusId NOT IN (10, 11)`, matching the LMS total of 34,375. Do not replace this with `CaseStatusId = 13` or `CaseStatusName = 'Pending'`; the latter is only one lookup label. **Still open:** whether date filters apply to case or proceeding dates, exact boundary semantics, next-hearing row selection, and report ordering.

## 2. Unattended Cases — `/app/lms/unattended-cases`

Captured headers (35): `S.NO`, `OFFICE`, `CIRCLE`, `DIVISION`, `SUB DIVISION`, `PARTY OFFICE`, `PLAINTIFF`, `DEFENDANT`, `CASE TYPE`, `CASE NO / CASE ID`, `FIR NO`, `FIR DATE`, `POLICE STATION`, `CASE TITLE`, `NATURE OF CASE`, `NATURE OF DISPUTE`, `ADVOCATE NAME / CONTACT NO`, `COURT`, `JUDGE`, `CASE STATUS`, `INSTITUTION DATE`, `NEXT HEARING DATE`, `DISPUTED AMOUNT`, `DEFERRED AMOUNT`, `RECOVERABLE AMOUNT`, `REFERENCE NO`, `FILE NO`, `COMPUTER NO`, `COMPUTER DATE`, `DIARY NO`, `DIARY DATE`, `PRINTING DATE`, `REMARKS`, `ENTERED BY`, `ATTACHED DOCUMENT`.

Captured filters: Institution Date From/To, Entry Date From/To, Next Hearing From/To, Case No, Reference No, File No, Circle, Division, Sub Division, Case Status. Circle and Case Status selects were captured.

| UI field | Physical source / field | Disposition |
|---|---|---|
| OFFICE | `Cases.OfficeId` → `Offices.OfficeName` candidate | No approved Cases–Offices relationship; retain NULL, do not join |
| SUB DIVISION | `Cases.SubdivisionCode` → `TBL_SUBDIV_HIERARCHY.SUBDIV_NAME` | Approved hierarchy LEFT OUTER relationship; label included |
| PARTY OFFICE | `Cases.PartyOfficeId` / `Cases.PartyOfficeIds`; `PARTYOFFICES` is mapped | Exact scalar-vs-multi-ID semantics and join path need validation |
| PLAINTIFF / DEFENDANT / CASE NO / FIR / POLICE STATION / TITLE / REFERENCE / COMPUTER / DIARY / PRINTING / REMARKS | Corresponding fields in `Cases` (`Plaintiff`, `Defendant`, `CaseNo`, `FIRNo`, `FIRDate`, `PoliceStation`, `CaseName`, `ReferenceNo`, `ComputerNo`, `ComputerDate`, `DiaryNo`, `DiaryDate`, `PrintingDate`, `Remarks`) | Mapped |
| CASE TYPE | `Cases.CaseType` | Field mapped; Civil/Criminal value semantics require validation |
| NATURE OF CASE / NATURE OF DISPUTE | `Cases.NatureOfCaseId` / `Cases.NatureOfDisputeId` | Approved lookup relationships to `NatureOfCase` and `NatureOfDispute` |
| ADVOCATE NAME | `Cases.AdvocateId` → `AdvocateInformation.AdvocateName` | Approved Case–Advocate LEFT OUTER relationship |
| ADVOCATE CONTACT NO | `AdvocateInformation.ContactNo` | Field exists; output exposure must follow sensitive-field masking policy |
| JUDGE | `Cases.JudgeName` | Mapped |
| CASE STATUS | `Cases.CaseStatusId` → `CaseStatus.CaseStatusName` | Approved lookup relationship; confirm report's exact status inclusion rule |
| NEXT HEARING DATE | `CaseProceeding.DateOfHearing` | Approved case–proceeding relationship; latest/next-row selection unresolved |
| DISPUTED / DEFERRED / RECOVERABLE AMOUNT | `CaseProceeding.DisputedAmount`, `DeferredAmount`, `RecoveredAmount` | Approved child source; report aggregation/latest-row behavior unresolved. UI says “RECOVERABLE” while source label is “Recovered”; do not silently rename business semantics |
| FILE NO | `Cases.FileNo` and `DirectionCases.FileNo` both exist | Ambiguous; case report context suggests Cases but requires report parity confirmation |
| ENTERED BY | `Cases.AddedBy` → `Users.UserId` / `Users.UserName` | Approved LEFT OUTER lookup; unresolved user remains NULL |
| ATTACHED DOCUMENT | `Cases.DocumentName` / `Cases.DocumentPath` | Source fields mapped; rendering as one View action is UI behavior, not a scalar field |
| CIRCLE / DIVISION | `Cases.SubdivisionCode` → `TBL_SUBDIV_HIERARCHY` | Approved hierarchy LEFT OUTER relationship; labels included |
| `S.NO` | UI row ordinal | Presentation-only |

**Implemented from the LMS Developer Guide:** Unattended Cases now requires a live case (status not in 10, 11, 14, 18) with an assigned advocate, and includes cases whose current marked proceeding (`HearingDateStatus = 1`) is missing, has no hearing date, or has a hearing date older than three days. The Oracle adapter ranks only explicitly marked current proceedings, uses a LEFT OUTER join so cases without a marked row are retained, and applies the three-day cutoff using Oracle `SYSDATE`. Regression coverage verifies the SQL shape and eligibility filters; CI run 345 at commit `d864aebb0a99e16b911557f438fbd379d7667f6d` passed Ruff and the full suite (**406 passed, 18 subtests passed**). This is Developer Guide implementation evidence, not a live comparison with the original BSS report query.

**Still open:** verify the exact original LMS/BSS predicate and cutoff boundary, whether the current-marker field is unique/authoritative in the target database, office hierarchy/party-office behavior, and aggregation of proceeding amounts. Do not claim report parity until these are checked against the original screen on the same Oracle test dataset.

## 3. Civil & Criminal by Reference — `/app/lms/cases-by-reference`

Captured headers (43): `S.NO`, `OFFICE`, `CIRCLE`, `DIVISION`, `SUB-DIVISION`, `PARTY OFFICE`, `CASE TYPE`, `CASE NO`, `CASE TITLE`, `PLAINTIFF`, `DEFENDANT`, `NATURE OF CASE`, `NATURE OF DISPUTE`, `ADVOCATE`, `ADVOCATE TYPE`, `ADVOCATE CONTACT`, `ADVOCATE ADDRESS`, `COURT`, `JUDGE`, `CASE STATUS`, `INSTITUTION DATE`, `NEXT HEARING`, `DISPUTED AMOUNT`, `DEFERRED AMOUNT`, `RECOVERABLE AMOUNT`, `REFERENCE NO`, `FILE NO`, `COMPUTER NO`, `COMPUTER DATE`, `DIARY NO`, `DIARY DATE`, `PRINTING DATE`, `FIR NO`, `FIR DATE`, `POLICE STATION`, `OFFENCE (SECTIONS)`, `BAIL STATUS`, `TRIAL STATUS`, `EMPLOYEE INVOLVED`, `AMOUNT INVOLVED IN FIR`, `REMARKS`, `ENTERED BY`.

Captured filters: Reference Number, Case Type, Entry Date From/To, Next Hearing From/To. Case Type select options show All Civil & Criminal Cases, Civil, Criminal.

| UI field group | Physical source / field | Disposition |
|---|---|---|
| CASE NO/TITLE/PLAINTIFF/DEFENDANT/REFERENCE/COMPUTER/DIARY/PRINTING/REMARKS | Corresponding `Cases` columns | Mapped |
| CASE TYPE | `Cases.CaseType` | Field mapped; Civil/Criminal code values not established by labels alone |
| NATURE OF CASE / NATURE OF DISPUTE | `Cases.NatureOfCaseId` / `Cases.NatureOfDisputeId` | Approved lookup relationships |
| ADVOCATE / ADVOCATE TYPE / CONTACT / ADDRESS | `AdvocateInformation.AdvocateName`, `AdvocateType`, `ContactNo`, `Address` via `Cases.AdvocateId` | Case–Advocate relationship approved; contact/address output subject to masking/exposure policy |
| JUDGE | `Cases.JudgeName` | Mapped |
| CASE STATUS | `Cases.CaseStatusId` → `CaseStatus.CaseStatusName` | Approved lookup; report-specific status behavior unresolved |
| INSTITUTION DATE / FIR NO / FIR DATE / POLICE STATION / OFFENCE / BAIL / TRIAL / EMPLOYEE / FIR AMOUNT | `Cases.InstitutionDate`, `FIRNo`, `FIRDate`, `PoliceStation`, `OffenceSections`, `BailStatus`, `TrialStatus`, `EmployeeInvolved`, `FIRAmount` | Mapped |
| NEXT HEARING / DISPUTED / DEFERRED / RECOVERABLE | `CaseProceeding.DateOfHearing`, `DisputedAmount`, `DeferredAmount`, `RecoveredAmount` | Approved child source; row-selection and amount aggregation unresolved |
| OFFICE | `Cases.OfficeId` → `Offices.OfficeName` candidate | No approved Cases–Offices relationship; no join |
| PARTY OFFICE | `Cases.PartyOfficeId` / `PartyOfficeIds` | Binding semantics unresolved |
| COURT | `Cases.CourtId` / `Courts.CourtName` candidate | Cases–Courts relationship rejected by live match evidence; no join |
| CIRCLE / DIVISION / SUB-DIVISION | `Cases.CircleCode` / `SubdivisionCode` are available; Division lookup not confirmed | Circle/subdivision codes are not automatically display labels; Division unresolved |
| FILE NO | `Cases.FileNo` and `DirectionCases.FileNo` | Ambiguous source; do not join DirectionCases to this report without evidence |
| ENTERED BY | `Cases.AddedBy` → `Users.UserId` / `Users.UserName` | Approved LEFT OUTER lookup; unresolved user remains NULL |
| S.NO | UI row ordinal | Presentation-only |

**Open report logic:** reference matching mode, Civil/Criminal code mapping, entry-date basis, next-hearing selection and proceeding amount aggregation remain unverified.

## 4. Newly Initiated — `/app/lms/initiated-case`

Captured headers (19): `#`, `FILE NO`, `CASE NO / CASE ID`, `FIR NO`, `FIR DATE`, `POLICE STATION`, `CASE TITLE`, `PLAINTIFF`, `DEFENDANT`, `ADVOCATE`, `COURT`, `INST. DATE`, `ENTRY DATE`, `COUNSEL ENGAGED`, `STATUS`, `SUBDIVISION`, `DIVISION`, `CIRCLE`, `REGION`.

Captured filters: Institution Date From/To, Entry Date From/To, Next Hearing From/To, Advocate, and “Include all stages (cases entered in the period, any status)”.

| UI field | Physical source / field | Disposition |
|---|---|---|
| FILE NO | `Cases.FileNo` / `DirectionCases.FileNo` | Ambiguous; do not select by name similarity |
| CASE NO / FIR / POLICE STATION / TITLE / PLAINTIFF / DEFENDANT | Corresponding `Cases` columns | Mapped |
| ADVOCATE | `Cases.AdvocateId` → `AdvocateInformation.AdvocateName` | Approved relationship |
| INST. DATE | `Cases.InstitutionDate` | Mapped |
| ENTRY DATE | `Cases.AddedDatetime` candidate | Exact LMS meaning/boundary not confirmed |
| COUNSEL ENGAGED | `CounselEngagements.EngagedOn` / `AdvocateId` candidate | Entity mapped, but no approved Case–CounselEngagement relationship; do not join |
| STATUS | `Cases.Status` candidate | Source exists; UI status semantics not established |
| SUBDIVISION / CIRCLE | `Cases.SubdivisionCode` → `TBL_SUBDIV_HIERARCHY` | Approved hierarchy LEFT OUTER relationship; labels included |
| DIVISION / REGION | `TBL_SUBDIV_HIERARCHY` via `Cases.SubdivisionCode` | Approved hierarchy LEFT OUTER relationship; labels included |
| COURT | `Cases.CourtId` / `Courts.CourtName` candidate | Rejected relationship; no join |
| NEXT HEARING filters | `CaseProceeding.DateOfHearing` candidate | Approved child source; report-specific filter behavior and row selection unresolved |
| “Include all stages” | No single physical field | Business predicate; exact meaning must be confirmed |
| `#` | UI row ordinal | Presentation-only |

**Open report logic:** “newly initiated” date basis, whether all case statuses are included by default, counsel engagement meaning, and any next-hearing filter interaction remain unverified.

## 5. Decided Cases — `/app/lms/decided-cases`

Captured headers (33): `#`, `OFFICE`, `CIRCLE`, `DIVISION`, `SUB DIVISION`, `PARTY OFFICE`, `PLAINTIFF`, `DEFENDANT`, `CASE TYPE`, `CASE NO`, `CASE TITLE`, `NATURE OF CASE`, `NATURE OF DISPUTE`, `ADVOCATE`, `COURT NAME`, `JUDGE NAME`, `CASE STATUS`, `INSTITUTION DATE`, `DECIDED DATE`, `NEXT HEARING`, `REFERENCE NO`, `FILE NO`, `COMPUTER NO`, `COMPUTER DATE`, `DIARY NO`, `DIARY DATE`, `PRINTING DATE`, `REMARKS`, `ADVANCE FEE`, `TOTAL FEE`, `FULL FEE`, `REMAINING FEE`, `ACTION`.

Captured filters: Institution Date From/To, Decided Date From/To, Entry Date From/To, Next Hearing From/To, Advocate Name, Office, Decision Status. Office and Decision Status selects were captured.

| UI field | Physical source / field | Disposition |
|---|---|---|
| PLAINTIFF / DEFENDANT / CASE TYPE / CASE NO / TITLE / JUDGE / INSTITUTION DATE / REFERENCE / COMPUTER / DIARY / PRINTING / REMARKS / FEES | Corresponding `Cases` columns (`Plaintiff`, `Defendant`, `CaseType`, `CaseNo`, `CaseName`, `JudgeName`, `InstitutionDate`, `ReferenceNo`, `ComputerNo`, `ComputerDate`, `DiaryNo`, `DiaryDate`, `PrintingDate`, `Remarks`, `AdvanceFee`, `TotalFee`, `FullFee`, `RemainingFee`) | Mapped |
| NATURE OF CASE / NATURE OF DISPUTE | `Cases.NatureOfCaseId` / `NatureOfDisputeId` with approved lookups | Approved |
| ADVOCATE | `Cases.AdvocateId` → `AdvocateInformation.AdvocateName` | Approved relationship |
| OFFICE | `Cases.OfficeId` → `Offices.OfficeName` | No approved Cases–Offices relationship; retain NULL, do not join |
| COURT NAME | `Cases.CourtId` → `Courts.CourtName` candidate | Cases–Courts join rejected; no join |
| CASE STATUS | `Cases.CaseStatusId` → `CaseStatus.CaseStatusName` | Approved lookup; whether this equals “decision status” is not established |
| DECIDED DATE | `Cases.DateOfOrder` candidate; `Decisions.AddedDatetime` is another possible event timestamp | No canonical mapping until LMS business definition is confirmed |
| NEXT HEARING | `CaseProceeding.DateOfHearing` | Approved child source; selection rule unresolved |
| FILE NO | `Cases.FileNo` / `DirectionCases.FileNo` | Ambiguous; do not infer |
| PARTY OFFICE | `Cases.PartyOfficeId` / `PartyOfficeIds` | Binding semantics unresolved; no approved case-to-party-office join |
| ADVANCE/TOTAL/FULL/REMAINING FEE | `Cases.AdvanceFee`, `TotalFee`, `FullFee`, `RemainingFee` | Physical fields mapped; whether report uses these values or payment-derived calculations needs parity check |
| DECISION STATUS filter | UI options include “All Decisions”, “Decision Against”, “Decision In Favour” | No exact physical status field/encoding established; do not substitute `CaseStatus` or `Decisions.DecisionDetails` |
| ACTION | UI action control | Not a scalar database field |
| `#` | UI row ordinal | Presentation-only |

**Implemented from the LMS Developer Guide:** the Decided Cases report now applies `Cases.CaseStatusId IN (10, 11, 18)`; returned status 14 is excluded. The server-authored predicate is independent of LLM-proposed status text and is regression-tested. CI run 339 at commit `82267a76e87e93a0400172c21a544b653653442d` passed Ruff and the full suite (405 passed, 18 subtests passed). This closes the status inclusion predicate only; it is not yet a live Oracle parity result.

**Open report logic:** canonical decided-date source, exact mapping of the UI Decision Status selector (All Decisions / Decision Against / Decision In Favour), whether decisions are stored in `Cases` or `Decisions`, office filter join, fee calculation source, and next-hearing selection remain unverified. `Decisions` has no approved CaseId relationship; no join is enabled.

## Shared filter source candidates across these reports

| UI filter | Physical candidate | Current safe disposition |
|---|---|---|
| Institution Date From/To | `Cases.InstitutionDate` | Exact field mapped; report boundary semantics unknown |
| Entry Date From/To | `Cases.AddedDatetime` | Candidate only; verify whether UI means case creation, record entry or another event |
| Next Hearing From/To | `CaseProceeding.DateOfHearing` | Approved child relation; exact next/upcoming hearing selection unknown |
| Advocate / Advocate Name | `Cases.AdvocateId` → `AdvocateInformation.AdvocateName` | Approved Case–Advocate relationship |
| Case No | `Cases.CaseNo` | Mapped |
| Reference Number | `Cases.ReferenceNo` | Mapped; exact/equivalent/partial matching not captured |
| File No | `Cases.FileNo` and `DirectionCases.FileNo` | Ambiguous; keep scoped to Case only if report parity confirms |
| Case Type | `Cases.CaseType` | Field mapped; Civil/Criminal codes need validation |
| Circle | `Cases.CircleCode` | Code field mapped; lookup/display mapping unresolved |
| Division | No confirmed source | Unresolved |
| Sub Division | `Cases.SubdivisionCode` | Code field mapped; lookup/display mapping unresolved |
| Case Status | `Cases.CaseStatusId` → `CaseStatus.CaseStatusName` | Approved display lookup; report-specific inclusion predicates remain unresolved except Pending Cases |
| Office | `Cases.OfficeId` → `Offices.OfficeName` | No approved relationship |
| Decision Status | No confirmed source/encoding | Unresolved |

## Implementation boundary

- The current Smart Search entity manifest already exposes the underlying `Cases`, `AdvocateInformation`, `CaseProceeding`, `CaseStatus`, `NatureOfCase`, `NatureOfDispute`, `Offices`, `OfficeAddress`, `Courts`, `PARTYOFFICES`, and `Decisions` fields listed above. The existence of a field in a manifest does not prove a report-specific predicate or output join.
- No new joins are authorized by this reconciliation. Keep the existing production-ready relationships only.
- Apply only report predicates supported by reconciled LMS rules: Pending Cases uses its count-verified status exclusion; Decided Cases applies Developer Guide terminal status IDs 10, 11, and 18. Do not infer the UI Decision Status selector encoding, unattended status/date logic, or “latest proceeding” aggregation without source parity evidence.
- Do not discard original LMS-visible fields because a report source currently has no rows.
- The planner's Pydantic `EntityType` contract was found to lag behind the Oracle registry: 13 recently integrated supporting entities were registered but could not be represented in an LLM-generated `SearchPlan`. This has now been corrected by aligning the Literal entity set with the complete reviewed Oracle entity registry (while retaining the development-only consumer entity), and a regression test now constructs a valid result-table plan for every registered Oracle entity. The next safe implementation step is to expose a reusable, metadata-driven report-field alias/selection contract over the existing approved query planner, after its request/plan/result contracts are reviewed and tests define how bounded child records and unsupported joins are represented. The current UI inventory alone is insufficient to assert existing-LMS report parity.


## 6. Monthly Payments Due, Fee Bills, Counsel-wise and Office-wise Tracking

The captured UI inventory adds four report routes. The current implementation projects only fields that are already displayable in the reviewed registry; it does not claim full report parity.

### Monthly Payments Due — `/app/lms/monthly-payment-dues`

Captured grid: `SR.`, `CASE NO.`, `FILE NO.`, `CASE TITLE`, `ADVOCATE`, `STATUS`, `ADDED ON`, `ADVANCE FEE`, `TOTAL FEE`, `REMAINING FEE`, `ADVANCE PAYMENT`, `FULL PAYMENT`, `PAYMENT`, `DISPATCH NO`, `DISPATCH DATE`.

Captured filters: Month, Year, From Date, To Date, Advocate. The captured Month selector contains Jan–Dec; Year contains 2016–2028; Advocate is a type-ahead/select control with an “All Inhouse Advocates” option and named advocates.

| UI filter | Candidate source | Disposition |
|---|---|---|
| Advocate | `AdvocatePayments.AdvocateId` → `AdvocateInformation.AdvocateId/AdvocateName` | Approved payment-to-advocate LEFT OUTER relationship; NL advocate-name filtering is supported. |
| Month / Year | `AdvocatePayments.PaymentDate` | Implemented as the payment-period date. Use selected month/year start inclusive and next period start exclusive. |
| From Date / To Date | `AdvocatePayments.PaymentDate` | Implemented as an inclusive calendar-date range: start inclusive, day after To Date exclusive. The source SQL is absent, so this is the documented report mapping decision rather than a source-query transcription. |

The Oracle dictionary and reviewed registry identify `AdvocatePayments` as the payment-record source: `PaymentId` is its declared primary key, and approved production-ready LEFT OUTER relationships connect `AdvocatePayments.CaseId` to `Cases.CaseId` and `AdvocatePayments.AdvocateId` to `AdvocateInformation.AdvocateId`. The registry's live validation records that `AdvocatePayments` currently has zero rows in the test database. The report projection therefore uses one row per payment record (`PaymentId`); case and advocate labels are optional joined values and cannot drop a payment row.

The report projection retains all 14 scalar data headings in the captured grid (the SR. column is generated presentation numbering): Case Number, File Number, Case Title, Advocate, Status, Added On, Advance Fee, Total Fee, Remaining Fee, Advance Payment, Full Payment, Payment, Dispatch No and Dispatch Date. Sources are `Cases.CaseNo/FileNo/CaseName`, `AdvocateInformation.AdvocateName`, `Cases.AdvanceFee/TotalFee/RemainingFee`, and `AdvocatePayments.Status/AddedDatetime/Amount/DispatchNo/DispatchDate`. Month, Year, From Date and To Date are implemented against `AdvocatePayments.PaymentDate`; calendar ranges use a half-open interval (start inclusive, next period/day exclusive) so records throughout the final date are retained. `Added On` remains a separate `AddedDatetime` output. Advocate filtering uses the approved payment-to-advocate relationship. This mapping is based on the captured payment report and physical payment schema; the original report SQL was not present to independently confirm the predicate. The two Advance Payment / Full Payment display columns remain NULL placeholders because the physical schema has only `PaymentType` and `Amount`, while the LMS split/value rules and PaymentType domain values are not present in the captured evidence. The test database's zero-row payment table prevents runtime value/count reconciliation, but does not invalidate the dictionary mapping, declared payment key, or approved join paths.

### Fee Bills — `/app/lms/fee-bills`

Captured grid: `SR.`, `ACTIONS`, `DIARY NO`, `BILL SUBMISSION DATE`, `FILE NO`, `CASE NO.`, `COUNSEL'S NAME`, `ENGAGEMENT LETTER NO.`, `ENGAGEMENT LETTER NO. DATE`, `REFERENCE NUMBER`, `CASE TITLE`, `AMOUNT INVOLVED IF ANY`, `COURT NAME`, `CIRCLE`, `DIVISION`, `SUB-DIVISION`, `FEE AMOUNT`, `PAYMENT TYPE`, `CASE STATUS`, `TOTAL FEE`, `ADVANCE FEE`, `REMAINING FEE`, `FEE BILLS`, `FEE BILL APPROVED`.

Captured filters: File Number, Engagement Letter Number, Case Number, Case Title, Diary Number, Bill Submission Date From/To, Advocate, Fee Bill Approved.

The approved Case–Advocate filter path is preserved through report routing. Bill Submission Date is fail-closed for explicit calendar and relative-period queries until its actual report SQL source column and boundary semantics are verified; it is not redirected to Case Filing Date or AddedDatetime. `Cases.EngagementLetterNo` is a directly mapped field and is retained as the Engagement Letter Number column; it is not joined through CounselEngagements.

The projection now retains every captured scalar grid heading: Diary No, Bill Submission Date, File No, Case No, Counsel's Name, Engagement Letter No, Engagement Letter No. Date, Reference Number, Case Title, Amount Involved if Any, Court Name, Circle, Division, Sub-Division, Fee Amount, Payment Type, Case Status, Total Fee, Advance Fee, Remaining Fee, Fee Bills and Fee Bill Approved. The File No source remains unresolved between the competing Case/Direction Case candidates, so it is an explicit NULL placeholder rather than an assumed Cases.FileNo. Engagement Letter No. Date and unverified bill workflow, bill submission date, amount-involved, fee amount, payment type, court label, attachment and approval values are also retained as explicit NULL placeholders. Verified values use direct reviewed Case fields, the approved Case–Advocate relationship, the approved Case–Status lookup, and the approved Subdivision Hierarchy relationship. These columns are not silently omitted or substituted with unrelated Case/payment fields. The Actions control and SR. are UI behavior/presentation, not scalar database columns. No CounselEngagements or Courts join is enabled.

### Counsel-wise Report — `/app/lms/counsel-report`

The user supplied the post-search original LMS report and a populated row. This supersedes the earlier empty-grid capture. Verified controls are Counsel (required), Cases (All Cases / Pending (counsel engaged) / Decided / Initiated), Instituted From and Instituted To. The report shows Counsel, Panel phone, and summary cards Total Assigned, Pending, Won, Lost and Initiated. The supplied snapshot for A. Majeed Chaudhry shows 4 assigned, 4 pending, 0 won, 0 lost and 0 initiated.

The exact 28 grid headings and order are now captured:

`Sr. No`, `LMS Number`, `Computer Number`, `Case No.`, `Title of Case`, `Court`, `Name of Judge`, `Date of Institution`, `Age of Case (months)`, `Date of Stay Order`, `Age of Stay (months)`, `Nature of Dispute`, `Nature of the Case`, `Total Amount Involved`, `Amount Deposited u/s 54-C`, `Total Amount Recoverable`, `Amount Deferred`, `Date of Next Hearing`, `Name of Counsel / Lawyer`, `Counsel Number`, `Present Status of Case`, `Reference #`, `Tariff`, `Present Status of Connection`, `Sub Division`, `Division`, `Circle`, `Remarks`.

The Smart Search report projection now includes the 27 data columns in this exact order; `Sr. No` is presentation row numbering, not a database field. Adapter labels preserve the original headings. Direct reviewed mappings include Cases.FileNo (LMS Number), ComputerNo, CaseNo, CaseName, JudgeName, InstitutionDate, StayOrderDate, Amount54C, ReferenceNo, ConnectionStatus and Remarks; AdvocateInformation.AdvocateName/ContactNo through the approved Case–Advocate relationship; CaseStatus.CaseStatusName; NatureOfDispute/NatureOfCase lookup labels; and Sub Division / Division / Circle through the approved subdivision hierarchy. Total Amount Involved is mapped to Cases.DetectionBillAmount, consistent with the supplied populated row (309,680). Court remains an explicit NULL placeholder because the Cases–Courts relationship was rejected by live match validation.

The following remain explicit NULL placeholders, not omitted columns or guessed calculations: Age of Case (months), Age of Stay (months), Total Amount Recoverable, Amount Deferred, Date of Next Hearing (the report's selection among multiple CaseProceeding rows is unverified), and Tariff (no verified case-to-consumer tariff path). The sample's `—` values remain distinct from numeric zero. The provided row is a parity fixture for the visible values: LMS Number D(Legal)/LMS- 36458/25, Case No. 335399025, MUHAMMAD AKHTAR Vs LESCO, CIVIL JUDGE KASUR, judge MUHAMMAD NAEEM, institution date 06-11-2025, age 13 mo, Detection Bill 309,680, Amount Deposited u/s 54-C —, recoverable 0, deferred 0, next hearing 08-09-2026, A. Majeed Chaudhry / 0321-6574340, Evidence of Defendant, reference 08117131663902, tariff A-1a(01), subdivision BULLEY SHAH, division KASUR-CITY and circle KASUR 7TH CIRCLE. Computer Number, Stay Order date/age and Remarks are blank in that sample.

CounselEngagements remains unapproved as a Case join; the report's row source and the Cases dropdown predicates have not been established from source SQL. The existing Case–Advocate LEFT OUTER relationship is used for the displayed counsel fields because it is an approved relationship, not proof that the original report uses that source. The four Cases options and summary-card labels/one snapshot are captured, but exact Pending/Decided/Initiated/Won/Lost predicates, summary formulas, cancellation/multiple-counsel behavior and date-boundary semantics remain unverified. The report must not claim exact summary-card parity or silently classify cases by guessed status rules.
### Office-wise Tracking — `/app/lms/office-wise`

Captured grid: `OFFICE`, `BASIS`, `TOTAL`, `INITIATED`, `PENDING`, `DECIDED`, `UNATTENDED`, `DIRECTIONS AWAITED`.

Captured filters: Office Name/Code and Office Level:
- **All offices**
- **Area (field offices):** field offices count cases in their area, based on Sub-Division.
- **Linked (head office):** head-office departments count cases linked to them as a Party Office.

**Verified Area sample**
- Office: `17-A, Alfalfa Town Sub Division, Badian Road`
- Office code: `OfficeAddress.OfficeCode=11561`; `OfficeAddressId=159`.
- `TBL_SUBDIV_HIERARCHY` maps code 11561 to `AL-FALAH TOWN`, Division `DEFENCE EAST`, Circle `S.E. 5TH CIRCLE`.
- `Cases.SubdivisionCode=11561` returns exactly 67 cases, matching the original LMS sample.
- The mixed-case `CaseStatus` lookup (the lookup matching the mixed-case `Cases` source) gives: ID 12 `Initiated` = 9; IDs 2 `Written Statement` and 13 `Pending` = 1 + 56 = 57; ID 11 `Decision In Favour` = 1. These reconcile exactly with Initiated=9, Pending=57, Decided=1.
- The uppercase legacy `CASE_STATUS` lookup conflicts (it labels ID 2 differently); do not use it for the mixed-case `Cases` source.

**Still unresolved**
- Unattended=57 equals Pending=57 in this sample, but its independent business formula is not established by this one row or the proceeding-status distribution.
- DirectionCases and DirectionCaseActions returned zero rows in the audited test database. The sample's Directions Awaited=0 therefore cannot establish the report's formula.
- `Cases.PartyOfficeId`, `Cases.OfficeId`, and `Cases.PartyOfficeIds` are all unpopulated (51,066 cases). `PartyOffices.SourceOfficeId` is also unpopulated (3 PartyOffice rows). Direct case-to-PartyOffice and source-office joins cannot be used.
- PartyOffices has three populated subdivision codes (11724, 11751, 11752), which match 474, 921 and 293 cases respectively. This proves those subdivision codes occur in Cases, but does not establish the report's Linked head-office join.
- The exact row grain, all-office aggregation, Unattended predicate and Directions Awaited source/formula remain unverified.

**Implementation boundary:** retain the fail-closed Office-wise execution guard. The verified Area sample and its three status buckets are documented as reconciliation evidence, not generalized into a production aggregate. Do not invent Linked counts, Unattended logic or Directions Awaited. The standalone query primitive now emits NULL for Directions Awaited and does not query DirectionCases until its active-status, compliance-state and office-key relationship are verified; the screenshot's zero is not treated as proof that the correct count is zero.


## Audit closeout — four additional reports

The UI-to-Oracle field and filter reconciliation for Monthly Payments Due, Fee Bills, Counsel-wise Report and Office-wise Tracking is complete as an evidence audit. Each captured header/control is classified as mapped, approved relationship-backed, presentation-only, candidate, or unresolved. No report is marked fully replicated: report SQL, unknown predicates, row grain, unresolved joins and aggregate semantics remain explicitly blocked rather than guessed. Implementation and regression work proceeds separately per report; the Office-wise guard remains fail-closed.
