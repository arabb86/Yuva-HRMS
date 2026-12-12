import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models import ExitType
from app.schemas.employees import EmployeeListItem, _clean


def _note(cls, v):
    return _clean(v)


class ExitStartIn(BaseModel):
    employee_id: uuid.UUID
    exit_type: ExitType
    last_working_day: date | None = None
    notice_given_on: date | None = None
    reason: str | None = Field(default=None, max_length=2000)

    clean = field_validator("reason")(classmethod(_note))


class ResignationIn(BaseModel):
    requested_last_day: date | None = None
    reason: str | None = Field(default=None, max_length=2000)

    clean = field_validator("reason")(classmethod(_note))


class OffboardingSettingsOut(BaseModel):
    notice_period_days: int
    absconding_count_from: date  # attendance go-live: the absconding flag counts absences from here (12 Dec 2026)


class OffboardingSettingsPatch(BaseModel):
    notice_period_days: int | None = Field(default=None, ge=0, le=365)
    absconding_count_from: date | None = None


class BuyoutDecisionIn(BaseModel):
    approved: bool


class WithdrawRequestIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)

    clean = field_validator("reason")(classmethod(_note))


class WithdrawDecisionIn(BaseModel):
    approved: bool
    reason: str | None = Field(default=None, max_length=500)

    clean = field_validator("reason")(classmethod(_note))


class ExitAcceptIn(BaseModel):
    last_working_day: date
    notice_given_on: date | None = None


class ExitUpdateIn(BaseModel):
    exit_type: ExitType | None = None
    last_working_day: date | None = None
    notice_given_on: date | None = None
    reason: str | None = Field(default=None, max_length=2000)

    clean = field_validator("reason")(classmethod(_note))


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)

    clean = field_validator("reason")(classmethod(_note))


class TickIn(BaseModel):
    done: bool
    note: str | None = Field(default=None, max_length=500)

    clean = field_validator("note")(classmethod(_note))


OwnerRole = Literal["manager", "hr", "hr_finance"]


class TemplateItemIn(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=300)
    owner_role: OwnerRole = "hr"
    file_required_label: str | None = Field(default=None, max_length=100)

    clean = field_validator("title", "description", "file_required_label")(classmethod(_note))


class TemplateItemPatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=300)
    owner_role: OwnerRole | None = None
    file_required_label: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None

    clean = field_validator("title", "description", "file_required_label")(classmethod(_note))


class TemplateItemOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    owner_role: str
    file_required_label: str | None
    is_active: bool


class ChecklistItemOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    owner_role: str
    file_required_label: str | None
    file_name: str | None
    has_file: bool
    can_view_file: bool = False  # HR: every file; manager: Manager items only; the leaver: none
    can_upload_file: bool
    done: bool
    done_at: datetime | None
    done_by: str | None
    note: str | None
    can_tick: bool


class ExitLetterOut(BaseModel):
    """The relieving and experience letter HR released (19 Nov 2026). Download it as an employee document."""

    doc_id: uuid.UUID | None
    filename: str | None
    released_at: datetime
    released_by: str | None
    emailed_at: datetime | None


class ExitViewer(BaseModel):
    relation: Literal["hr", "manager", "self"]
    can_accept: bool
    can_decide_buyout: bool
    can_edit: bool
    can_cancel: bool
    can_complete: bool
    can_withdraw: bool
    can_request_withdraw: bool
    can_decide_withdraw: bool
    # The letter (HR only). Blockers stop it; warnings (unticked checklist items) are HR's call.
    can_release_letter: bool
    letter_blockers: list[str]
    letter_warnings: list[str]


class ExitOut(BaseModel):
    id: uuid.UUID
    status: str
    exit_type: ExitType
    requested_last_day: date | None
    last_working_day: date | None
    notice_given_on: date | None
    reason: str | None  # HR and the employee only
    initiated_by: str | None
    accepted_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    cancel_reason: str | None
    buyout_status: str
    buyout_decided_at: datetime | None
    withdraw_request_status: str
    withdraw_request_reason: str | None
    withdraw_requested_at: datetime | None
    withdraw_decline_reason: str | None
    settlement_status: str
    settlement_due_date: date | None = None
    created_at: datetime
    days_left: int | None
    progress_done: int
    progress_total: int
    employee: EmployeeListItem
    items: list[ChecklistItemOut]
    viewer: ExitViewer
    letter: ExitLetterOut | None
    relieving_letter: ExitLetterOut | None = None
    experience_letter: ExitLetterOut | None = None


class ExitListItem(BaseModel):
    id: uuid.UUID
    status: str
    exit_type: ExitType
    requested_last_day: date | None
    last_working_day: date | None
    days_left: int | None
    progress_done: int
    progress_total: int
    created_at: datetime
    employee: EmployeeListItem
    buyout_status: str
    letter_released: bool


class ExitSummary(BaseModel):
    requested: int
    scheduled: int
    leaving_in_30_days: int
    completed_last_30_days: int
    letters_to_release: int  # left (or on their last day) and no letter released yet


class AbscondingFlagOut(BaseModel):
    employee_id: uuid.UUID
    employee_code: str
    full_name: str
    department: str | None = None
    designation: str | None = None
    absent_working_days: int
    in_notice: bool = False


class AbscondingReportIn(BaseModel):
    note: str = Field(min_length=3, max_length=500)

    clean = field_validator("note")(classmethod(_note))


class SettlementDueOut(BaseModel):
    case_id: uuid.UUID
    employee_id: uuid.UUID
    employee_code: str
    full_name: str
    last_working_day: date
    due_date: date
    overdue: bool
