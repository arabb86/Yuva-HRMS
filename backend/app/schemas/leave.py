import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models import CarryForward, CreditMethod, EmploymentType, HalfDay, LeaveStatus, LedgerKind
from app.schemas.employees import EmployeeListItem, _clean


def _strip(cls, v):
    return _clean(v)


def _halves(v: Decimal | None) -> Decimal | None:
    """Days are whole or half days, except monthly credits which the system works out itself."""
    if v is not None and (v * 2) != (v * 2).to_integral_value():
        raise ValueError("Use whole or half days (for example 1 or 1.5).")
    return v


# ---------------------------------------------------------------- leave types (HR policy)

class LeaveTypeIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    code: str | None = Field(default=None, max_length=10)  # internal only, not shown to HR (13 Nov 2026); made from the name when empty
    color: str | None = None  # empty: a new type gets the next unused colour; an edit keeps its colour
    description: str | None = Field(default=None, max_length=300)
    is_paid: bool = True
    credit_method: CreditMethod
    next_credit_method: CreditMethod | None = None
    next_credit_from_year: int | None = None
    annual_days: Decimal | None = Field(default=None, ge=0, le=365)
    prorate_on_joining: bool = True
    carry_forward: CarryForward = CarryForward.none
    carry_forward_cap: Decimal | None = Field(default=None, ge=0, le=365)
    allow_half_day: bool = True
    count_non_working_days: bool = False
    allow_negative: bool = False
    backdate_days: int = Field(default=0, ge=0, le=365)
    min_notice_days: int = Field(default=0, ge=0, le=365)
    document_after_days: Decimal | None = Field(default=None, ge=0, le=365)
    employment_types: list[EmploymentType] | None = None

    clean = field_validator("name", "description")(classmethod(_strip))
    halves = field_validator("annual_days", "carry_forward_cap", "document_after_days")(classmethod(lambda cls, v: _halves(v)))

    @field_validator("code")
    @classmethod
    def clean_code(cls, v: str | None) -> str | None:
        v = (v or "").strip().upper()
        if not v:
            return None
        if not re.fullmatch(r"[A-Z0-9]{1,10}", v):
            raise ValueError("Use letters and numbers only, like CL or EL.")
        return v

    @field_validator("color")
    @classmethod
    def clean_color(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError("Use a colour like #2563eb.")
        return v.lower()

    @model_validator(mode="after")
    def check(self):
        if self.credit_method == CreditMethod.none:
            self.annual_days = None
        elif self.annual_days is None:
            raise ValueError("Enter the days per year, or choose “HR grants days when needed”.")
        if self.carry_forward == CarryForward.capped and self.carry_forward_cap is None:
            raise ValueError("Enter the most days that can be carried forward.")
        if self.carry_forward != CarryForward.capped:
            self.carry_forward_cap = None
        if self.employment_types == []:
            self.employment_types = None
        return self


class LeaveTypePatch(LeaveTypeIn):
    """The full set of settings, as in the form, plus switching the type on or off."""

    is_active: bool = True
    credit_method_from_next_year: bool = False


class LeaveTypeOut(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    color: str
    description: str | None
    is_paid: bool
    credit_method: CreditMethod
    next_credit_method: CreditMethod | None = None
    next_credit_from_year: int | None = None
    annual_days: Decimal | None
    prorate_on_joining: bool
    carry_forward: CarryForward
    carry_forward_cap: Decimal | None
    allow_half_day: bool
    count_non_working_days: bool
    allow_negative: bool
    backdate_days: int
    min_notice_days: int = 0
    document_after_days: Decimal | None
    employment_types: list[str] | None
    is_active: bool
    in_use: bool = False


class LeaveSettings(BaseModel):
    year_start_month: int = Field(ge=1, le=12)


class LeaveSettingsOut(LeaveSettings):
    can_change_year: bool  # only before any leave is recorded


# ---------------------------------------------------------------- balances

class BalanceOut(BaseModel):
    leave_type: LeaveTypeOut
    credited: Decimal  # entitlement credited so far this leave year
    carried: Decimal  # brought forward from last year
    adjusted: Decimal  # HR adjustments
    used: Decimal  # approved leave, net of refunds
    booked: Decimal  # waiting for approval
    balance: Decimal  # credited + carried + adjusted - used
    available: Decimal  # balance - booked
    year_total: Decimal | None  # what a full year credits, for "x of y"


class MyLeaveOut(BaseModel):
    year: int
    year_start: date
    year_end: date
    balances: list[BalanceOut]
    can_apply: bool  # at least one type applies to this person


class LedgerOut(BaseModel):
    id: uuid.UUID
    leave_type: str
    leave_year: int
    kind: LedgerKind
    days: Decimal
    note: str | None
    by: str | None
    created_at: datetime


class AdjustIn(BaseModel):
    leave_type_id: uuid.UUID
    days: Decimal = Field(ge=-365, le=365)
    note: str = Field(min_length=3, max_length=300)
    year: int | None = None  # defaults to the current leave year

    clean = field_validator("note")(classmethod(_strip))
    halves = field_validator("days")(classmethod(lambda cls, v: _halves(v)))

    @field_validator("days")
    @classmethod
    def not_zero(cls, v):
        if v == 0:
            raise ValueError("Enter a number of days other than 0.")
        return v


# ---------------------------------------------------------------- requests

class ApplyIn(BaseModel):
    leave_type_id: uuid.UUID
    start_date: date
    end_date: date | None = None
    half_day: HalfDay | None = None
    reason: str = Field(min_length=3, max_length=1000)

    clean = field_validator("reason")(classmethod(_strip))

    @model_validator(mode="after")
    def check(self):
        if self.end_date is None:
            self.end_date = self.start_date
        if self.end_date < self.start_date:
            raise ValueError("The end date can’t be before the start date.")
        if self.half_day and self.end_date != self.start_date:
            raise ValueError("A half day is for one date only.")
        if (self.end_date - self.start_date).days > 365:
            raise ValueError("Apply for at most a year at a time.")
        return self


class PreviewOut(BaseModel):
    days: Decimal
    available: Decimal | None
    enough: bool
    document_required: bool
    message: str | None  # why it can't be applied, if it can't


class CancelIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)
    from_date: date | None = None  # cancel the days from this date on (a leave that has started)

    clean = field_validator("note")(classmethod(_strip))


class ReviewIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)

    clean = field_validator("note")(classmethod(_strip))


class OffColleague(BaseModel):
    employee: EmployeeListItem
    start_date: date
    end_date: date
    half_day: HalfDay | None
    type_name: str
    color: str
    status: Literal["pending", "approved"]


class DayOff(BaseModel):
    date: date
    name: str


class ReviewContext(BaseModel):
    """What the approver needs beside a waiting request (12 Nov 2026)."""
    available_before: Decimal  # free to book before this request (other waiting requests already held)
    available_after: Decimal  # what's left if this is approved
    allow_negative: bool  # the leave type may go below zero (unpaid leave, for example)
    others_off: list[OffColleague]  # other staff on approved or waiting leave on any of these days
    holidays: list[DayOff]  # holidays inside the dates
    not_counted: int  # days inside the dates that aren't counted (weekly offs and holidays)


class LeaveRequestOut(BaseModel):
    id: uuid.UUID
    employee: EmployeeListItem
    leave_type: LeaveTypeOut
    leave_year: int
    start_date: date
    end_date: date
    half_day: HalfDay | None
    days: Decimal
    unpaid_days: Decimal = Decimal("0")
    exception_reason: str | None = None
    reason: str
    status: LeaveStatus
    created_at: datetime
    reviewed_by: str | None
    reviewed_at: datetime | None
    review_note: str | None
    manager_id: uuid.UUID | None = None
    manager_name: str | None = None
    manager_action_at: datetime | None = None
    manager_note: str | None = None
    cancelled_by: str | None
    cancelled_at: datetime | None
    cancel_note: str | None
    original_end_date: date | None
    document_name: str | None
    document_required: bool
    # For the person looking at it
    can_review: bool
    can_cancel: bool
    cancel_needs_date: bool  # the leave has started: only the remaining days can be cancelled
    can_attach: bool
    review_context: ReviewContext | None = None  # only for someone who can approve it, while it waits


class CalendarLeave(BaseModel):
    id: uuid.UUID
    start_date: date
    end_date: date
    half_day: HalfDay | None
    code: str
    color: str
    type_name: str
    status: Literal["pending", "approved"]


class CalendarRow(BaseModel):
    employee: EmployeeListItem
    leaves: list[CalendarLeave]


class EmployeeLeaveOut(BaseModel):
    employee: EmployeeListItem
    year: int
    balances: list[BalanceOut]
    requests: list[LeaveRequestOut]
    ledger: list[LedgerOut]
    can_adjust: bool


class ReportRow(BaseModel):
    employee: EmployeeListItem
    balances: list[BalanceOut]


class LeaveSummary(BaseModel):
    pending: int
    on_leave_today: int
