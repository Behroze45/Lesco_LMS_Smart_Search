"""Office-wise case tracking report query primitives.

The report is deliberately implemented as deterministic SQLAlchemy expressions:
the LLM is not involved in classification or aggregation. All queries are
read-only and aggregate by stable case/direction keys before joining to office
rows, preventing one-to-many joins from inflating counts.
"""

from __future__ import annotations  # noqa: I001

from dataclasses import dataclass
from typing import Any

from sqlalchemy import and_, case, func, literal, or_, select


# Screenshot-confirmed LMS business rules.
DECIDED_OR_RETURNED_STATUS_IDS = (10, 11, 14, 18)
DECIDED_STATUS_IDS = (10, 11, 18)
RETURNED_STATUS_IDS = (14,)
DEFAULT_UNATTENDED_DAYS = 3
ACTIVE_DIRECTION_STATUS = 1
COMPLIED_LABEL = "COMPLIED"


@dataclass(frozen=True, slots=True)
class OfficeWiseCounts:
    """Aggregate values for one office row."""

    total: int
    initiated: int
    pending: int
    decided: int
    unattended: int
    directions_awaited: int


def case_classification_predicates(cases: Any) -> tuple[Any, Any, Any]:
    """Return initiated, pending and decided predicates from the UI rules."""
    active_case = ~cases.c.CaseStatusId.in_(DECIDED_OR_RETURNED_STATUS_IDS)
    initiated = and_(active_case, cases.c.AdvocateId.is_(None))
    pending = and_(active_case, cases.c.AdvocateId.is_not(None))
    decided = cases.c.CaseStatusId.in_(DECIDED_STATUS_IDS)
    return initiated, pending, decided


def latest_proceeding_subquery(proceedings: Any):
    """Select the LMS-marked current proceeding, ranked defensively per case."""
    return (
        select(
            proceedings.c.CaseId.label("CaseId"),
            proceedings.c.DateOfHearing.label("DateOfHearing"),
            func.row_number()
            .over(
                partition_by=proceedings.c.CaseId,
                order_by=proceedings.c.CaseProceedingId.desc(),
            )
            .label("latest_rank"),
        )
        .where(
            proceedings.c.CaseId.is_not(None),
            proceedings.c.HearingDateStatus == 1,
        )
        .subquery("office_latest_proceeding")
    )


def unattended_case_predicate(
    cases: Any,
    latest_proceedings: Any,
    *,
    days: int = DEFAULT_UNATTENDED_DAYS,
):
    """Pending case with no latest hearing date or a hearing date older than N days."""
    if isinstance(days, bool) or not isinstance(days, int) or days < 0:
        raise ValueError("Unattended days must be a non-negative integer.")
    _, pending, _ = case_classification_predicates(cases)
    # The LEFT OUTER JOIN produces a NULL rank when a case has no row
    # marked HearingDateStatus=1. That is also a missing current hearing and
    # must qualify as unattended; requiring rank=1 here would drop it.
    stale_hearing = or_(
        latest_proceedings.c.latest_rank.is_(None),
        and_(
            latest_proceedings.c.latest_rank == 1,
            or_(
                latest_proceedings.c.DateOfHearing.is_(None),
                latest_proceedings.c.DateOfHearing < (func.sysdate() - days),
            ),
        ),
    )
    return and_(pending, stale_hearing)


def directions_awaited_predicate(
    direction_cases: Any,
    *,
    active_status: int = ACTIVE_DIRECTION_STATUS,
):
    """Active office-assigned directions not yet marked Complied.

    DirectionCases.ActionByOfficeId is compared with OfficeAddress.OfficeAddressId
    by the report query. A NULL compliance status remains awaited; only an
    explicit Complied value is excluded.
    """
    return and_(
        direction_cases.c.Status == active_status,
        or_(
            direction_cases.c.ComplianceStatus.is_(None),
            func.upper(func.trim(direction_cases.c.ComplianceStatus))
            != COMPLIED_LABEL,
        ),
    )


def build_area_office_tracking_statement(
    offices: Any,
    cases: Any,
    proceedings: Any,
    direction_cases: Any,
    *,
    unattended_days: int = DEFAULT_UNATTENDED_DAYS,
    office_code: int | None = None,
):
    """Build one aggregate row per OfficeAddress using SubdivisionCode.

    DirectionCases is independently pre-aggregated by ActionByOfficeId before
    joining, so multiple directions cannot multiply case counts.
    """
    initiated, pending, decided = case_classification_predicates(cases)
    latest = latest_proceeding_subquery(proceedings)
    unattended = unattended_case_predicate(cases, latest, days=unattended_days)

    case_rows = (
        select(
            cases.c.SubdivisionCode.label("office_code"),
            func.count(func.distinct(cases.c.CaseId)).label("total"),
            func.count(func.distinct(case((initiated, cases.c.CaseId)))).label(
                "initiated"
            ),
            func.count(func.distinct(case((pending, cases.c.CaseId)))).label(
                "pending"
            ),
            func.count(func.distinct(case((decided, cases.c.CaseId)))).label(
                "decided"
            ),
            func.count(
                func.distinct(
                    case((unattended, cases.c.CaseId))
                )
            ).label("unattended"),
        )
        .select_from(
            cases.outerjoin(latest, cases.c.CaseId == latest.c.CaseId)
        )
        .group_by(cases.c.SubdivisionCode)
        .subquery("office_case_counts")
    )

    direction_rows = (
        select(
            direction_cases.c.ActionByOfficeId.label("office_address_id"),
            func.count(func.distinct(direction_cases.c.DirectionCaseId)).label(
                "directions_awaited"
            ),
        )
        .where(directions_awaited_predicate(direction_cases))
        .group_by(direction_cases.c.ActionByOfficeId)
        .subquery("office_direction_counts")
    )

    statement = (
        select(
            offices.c.OfficeName.label("office"),
            offices.c.OfficeCode.label("office_code"),
            literal("Area").label("basis"),
            func.coalesce(case_rows.c.total, 0).label("total"),
            func.coalesce(case_rows.c.initiated, 0).label("initiated"),
            func.coalesce(case_rows.c.pending, 0).label("pending"),
            func.coalesce(case_rows.c.decided, 0).label("decided"),
            func.coalesce(case_rows.c.unattended, 0).label("unattended"),
            func.coalesce(direction_rows.c.directions_awaited, 0).label(
                "directions_awaited"
            ),
        )
        .select_from(
            offices.outerjoin(
                case_rows, offices.c.OfficeCode == case_rows.c.office_code
            ).outerjoin(
                direction_rows,
                offices.c.OfficeAddressId == direction_rows.c.office_address_id,
            )
        )
    )
    if office_code is not None:
        statement = statement.where(offices.c.OfficeCode == office_code)
    return statement.order_by(offices.c.OfficeName.asc())


def normalize_office_tracking_row(row: Any) -> dict[str, Any]:
    """Normalize a SQLAlchemy row/mapping into stable report output keys."""
    data = dict(row._mapping if hasattr(row, "_mapping") else row)
    return {
        "Office": data.get("office"),
        "Office Code": data.get("office_code"),
        "Basis": data.get("basis"),
        "Total": int(data.get("total") or 0),
        "Initiated": int(data.get("initiated") or 0),
        "Pending": int(data.get("pending") or 0),
        "Decided": int(data.get("decided") or 0),
        "Unattended": int(data.get("unattended") or 0),
        "Directions Awaited": int(data.get("directions_awaited") or 0),
    }
