from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from app.schemas.employees import DocumentRequestOut
from app.schemas.offboarding import AbscondingFlagOut, ExitSummary, SettlementDueOut
from app.schemas.onboarding import OnboardingSummary


class Count(BaseModel):
    label: str
    count: int


class MonthPeople(BaseModel):
    month: date  # the 1st
    headcount: int  # active at the end of the month (or today, for this month)
    joined: int
    left: int


class People(BaseModel):
    active: int
    left: int  # everyone who has ever left (records are kept)
    joined_last_30_days: int
    by_department: list[Count]
    by_type: list[Count]
    trend: list[MonthPeople]  # the last 6 months, oldest first


class AttendanceToday(BaseModel):
    date: date
    expected: int
    checked_in: int
    not_checked_in: int
    late: int
    on_leave: int
    remote: int


class Waiting(BaseModel):
    """Things waiting for the viewer. None = not part of their job."""

    leave: int | None = None
    timesheets: int | None = None
    attendance: int | None = None
    onboarding: int | None = None
    resignations: int | None = None


class TrainingNumbers(BaseModel):
    open: int
    overdue: int
    completed_last_30_days: int


class PayTotals(BaseModel):
    month: date
    people: int
    gross: Decimal
    deductions: Decimal
    net: Decimal
    employer_costs: Decimal


class PayrollNow(BaseModel):
    month: date  # the last full month, the one due to be paid
    status: str  # not_started, draft, finalized
    people: int
    blocking: int
    warnings: int


class PayrollOverview(BaseModel):
    last_finalized: PayTotals | None
    current: PayrollNow
    trend: list[PayTotals]  # finalised months among the last 6, oldest first


class FailedInvite(BaseModel):
    id: str  # the employee's id, for their profile link
    employee_id: str
    full_name: str


class HrDashboard(BaseModel):
    people: People | None = None
    attendance: AttendanceToday | None = None
    waiting: Waiting
    onboarding: OnboardingSummary | None = None
    exits: ExitSummary | None = None
    training: TrainingNumbers | None = None
    payroll: PayrollOverview | None = None
    failed_invites: list[FailedInvite] | None = None  # HR with onboarding.manage only
    absconding_flags: list[AbscondingFlagOut] | None = None  # HR with offboarding.manage only
    settlements_due: list[SettlementDueOut] | None = None  # HR with offboarding.manage only
    document_requests: list[DocumentRequestOut] | None = None  # HR with employees.write only (15 Dec 2026)


class UnsentTimesheets(BaseModel):
    count: int
    oldest: date | None
