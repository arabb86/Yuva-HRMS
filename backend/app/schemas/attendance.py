import ipaddress
import uuid
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models import RequestKind, RequestStatus
from app.schemas.employees import EmployeeListItem, _clean

DayStatus = Literal[
    "upcoming",  # a future date
    "not_checked_in",  # today, nothing yet
    "working",  # today, checked in, not out yet
    "present",
    "half_day",
    "absent",
    "on_leave",  # approved full-day leave
    "missing_checkout",  # a past day with a check-in but no check-out
    "weekly_off",
    "holiday",
    "not_employed",  # before joining or after leaving
]
DayType = Literal["working", "weekly_off", "holiday"]


def _strip(cls, v):
    return _clean(v)


# ---------------------------------------------------------------- days

class ShiftTimes(BaseModel):
    name: str
    start: str  # "10:00", office time
    end: str
    full_day_minutes: int
    half_day_minutes: int
    grace_minutes: int


class DayOut(BaseModel):
    date: date
    day_type: DayType
    holiday_name: str | None
    status: DayStatus
    check_in: str | None  # "10:04", office time
    check_out: str | None
    check_in_at: datetime | None
    check_out_at: datetime | None
    check_in_network: str | None
    check_out_network: str | None
    remote: str | None  # "work_from_home" / "on_duty" when an approved request covers the day
    late: bool
    late_minutes: int
    late_covered: bool = False
    left_early: bool
    early_minutes: int
    worked_minutes: int | None
    overtime_minutes: int = 0
    shift: ShiftTimes | None
    is_corrected: bool
    note: str | None
    has_pending_request: bool
    leave: str | None = None  # approved leave type that day
    leave_half: str | None = None  # "first" / "second" for a half day of leave


class Summary(BaseModel):
    working_days: int
    on_leave: float
    present: int
    half_day: int
    absent: int
    missing_checkout: int
    late: int
    late_covered: int = 0
    late_penalty_days: float = 0.0
    left_early: int
    remote: int
    holidays: int
    weekly_offs: int
    worked_minutes: int
    overtime_minutes: int = 0


class MonthOut(BaseModel):
    month: str  # "2026-11"
    employee: EmployeeListItem
    days: list[DayOut]
    summary: Summary
    can_edit: bool  # HR, for someone else


class NetworkCheck(BaseModel):
    ip: str | None
    network: str | None  # the approved network it matched
    allowed: bool  # office network, or an approved remote day


class TodayOut(BaseModel):
    day: DayOut
    network: NetworkCheck
    can_check_in: bool
    can_check_out: bool
    left_early_enabled: bool
    # Before the joining date (20 Nov 2026): when check-in opens, and that day's shift, so the card can say so.
    starts_on: date | None = None
    first_day: DayOut | None = None


class RegisterRow(BaseModel):
    employee: EmployeeListItem
    day: DayOut


class ReportRow(BaseModel):
    employee: EmployeeListItem
    summary: Summary


# ---------------------------------------------------------------- requests

class RequestIn(BaseModel):
    kind: RequestKind
    start_date: date
    end_date: date | None = None  # corrections are one day
    check_in_time: time | None = None
    check_out_time: time | None = None
    reason: str = Field(min_length=3, max_length=1000)

    clean = field_validator("reason")(classmethod(_strip))

    @model_validator(mode="after")
    def check(self):
        if self.end_date is None or self.kind == RequestKind.correction:
            self.end_date = self.start_date
        if self.kind in (RequestKind.work_from_home, RequestKind.on_duty) and self.end_date != self.start_date:
            raise ValueError("Ask for one date at a time.")
        if self.end_date < self.start_date:
            raise ValueError("The end date can’t be before the start date.")
        if (self.end_date - self.start_date).days > 30:
            raise ValueError("Ask for at most 31 days at a time.")
        if self.kind == RequestKind.correction:
            if self.check_in_time is None and self.check_out_time is None:
                raise ValueError("Give the check-in time, the check-out time, or both.")
            if self.check_in_time and self.check_out_time and self.check_out_time <= self.check_in_time:
                raise ValueError("Check-out must be after check-in.")
        else:
            self.check_in_time = self.check_out_time = None
        return self


class ReviewIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)

    clean = field_validator("note")(classmethod(_strip))


class RequestOut(BaseModel):
    id: uuid.UUID
    kind: RequestKind
    start_date: date
    end_date: date
    check_in_time: str | None
    check_out_time: str | None
    reason: str
    status: RequestStatus
    created_at: datetime
    reviewed_by: str | None
    reviewed_at: datetime | None
    review_note: str | None
    manager_id: uuid.UUID | None = None
    manager_name: str | None = None
    manager_action_at: datetime | None = None
    manager_note: str | None = None
    employee: EmployeeListItem
    can_review: bool
    can_cancel: bool
    document_name: str | None = None
    document_size: int | None = None


class DayEditIn(BaseModel):
    """HR fixing a day directly. Empty times clear them."""

    check_in_time: time | None = None
    check_out_time: time | None = None
    note: str = Field(min_length=3, max_length=500)

    clean = field_validator("note")(classmethod(_strip))

    @model_validator(mode="after")
    def check(self):
        if self.check_in_time is None and self.check_out_time is not None:
            raise ValueError("Add a check-in time before a check-out time.")
        if self.check_in_time and self.check_out_time and self.check_out_time <= self.check_in_time:
            raise ValueError("Check-out must be after check-in.")
        return self


# ---------------------------------------------------------------- settings

class NetworkIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    cidr: str = Field(min_length=3, max_length=50)

    clean = field_validator("name")(classmethod(_strip))

    @field_validator("cidr")
    @classmethod
    def normalise(cls, v: str) -> str:
        try:
            net = ipaddress.ip_network(v.strip(), strict=False)
        except ValueError:
            raise ValueError("Enter an IP address like 183.83.38.235, or a range like 183.83.38.0/24.") from None
        if net.prefixlen < (16 if net.version == 4 else 32):
            raise ValueError("That range is too wide to be one office.")
        # Private and loopback ranges are allowed (shown with a warning): useful for local
        # testing, and for a server inside the office that sees machines directly.
        return str(net)


class NetworkPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    is_active: bool | None = None

    clean = field_validator("name")(classmethod(_strip))


class NetworkOut(BaseModel):
    id: uuid.UUID
    name: str
    cidr: str
    is_active: bool
    is_private: bool
    created_at: datetime


class RejectedAttempt(BaseModel):
    ip: str
    attempts: int
    people: int
    last_at: datetime


class NetworksOut(BaseModel):
    networks: list[NetworkOut]
    your_ip: str | None
    your_network: str | None
    rejected_recently: list[RejectedAttempt]


class ShiftDayIn(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time
    full_day_minutes: int = Field(ge=30, le=24 * 60)
    half_day_minutes: int = Field(ge=15, le=24 * 60)

    @model_validator(mode="after")
    def check(self):
        if self.end_time <= self.start_time:
            raise ValueError("The end time must be after the start time.")
        if self.half_day_minutes > self.full_day_minutes:
            raise ValueError("A half day can’t need more time than a full day.")
        return self


def _unique_days(v):
    if v is None:
        return v
    if len({d.weekday for d in v}) != len(v):
        raise ValueError("Each weekday can appear only once.")
    return sorted(v, key=lambda d: d.weekday)


class ShiftIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    grace_minutes: int = Field(default=30, ge=0, le=240)
    early_leave_minutes: int = Field(default=15, ge=0, le=240)
    days: list[ShiftDayIn] = Field(min_length=1, max_length=7)

    clean = field_validator("name")(classmethod(_strip))

    unique_days = field_validator("days")(classmethod(lambda cls, v: _unique_days(v)))


class ShiftPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    grace_minutes: int | None = Field(default=None, ge=0, le=240)
    early_leave_minutes: int | None = Field(default=None, ge=0, le=240)
    days: list[ShiftDayIn] | None = Field(default=None, min_length=1, max_length=7)
    is_active: bool | None = None
    is_default: Literal[True] | None = None  # make this the default; there is always exactly one

    clean = field_validator("name")(classmethod(_strip))
    unique_days = field_validator("days")(classmethod(lambda cls, v: _unique_days(v)))


class ShiftDayOut(BaseModel):
    weekday: int
    start_time: str
    end_time: str
    full_day_minutes: int
    half_day_minutes: int


class ShiftOut(BaseModel):
    id: uuid.UUID
    name: str
    is_default: bool
    is_active: bool
    grace_minutes: int
    early_leave_minutes: int
    days: list[ShiftDayOut]
    people: int  # employees assigned to it (the default shift also covers everyone unassigned)


class HolidayIn(BaseModel):
    date: date
    name: str = Field(min_length=2, max_length=120)

    clean = field_validator("name")(classmethod(_strip))


class HolidayOut(BaseModel):
    id: uuid.UUID
    date: date
    name: str


RequestApprover = Literal["either", "manager_only", "hr_only"]


class RulesIn(BaseModel):
    left_early_enabled: bool | None = None
    allow_wfh_requests: bool | None = None
    request_approver: RequestApprover | None = None


class RulesOut(BaseModel):
    left_early_enabled: bool
    allow_wfh_requests: bool = False
    request_approver: RequestApprover = "either"
