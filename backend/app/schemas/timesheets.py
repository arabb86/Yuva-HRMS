import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models import MonthlyTimesheetStatus, TimesheetStatus
from app.schemas.employees import EmployeeListItem, _clean


def _strip(cls, v):
    return _clean(v)


# ---------------------------------------------------------------- projects and categories (HR)

class ProjectIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    client: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=300)

    clean = field_validator("name", "client", "description")(classmethod(_strip))


class ProjectPatch(ProjectIn):
    is_active: bool = True


class ProjectOut(BaseModel):
    id: uuid.UUID
    name: str
    client: str | None
    description: str | None
    is_active: bool


class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)

    clean = field_validator("name")(classmethod(_strip))


class CategoryPatch(CategoryIn):
    is_active: bool = True


class CategoryOut(BaseModel):
    id: uuid.UUID
    name: str
    is_active: bool


class OptionsOut(BaseModel):
    projects: list[ProjectOut]  # active only
    categories: list[CategoryOut]


class SettingsIn(BaseModel):
    discrepancy_minutes: int = Field(ge=0, le=12 * 60)


# ---------------------------------------------------------------- a day's timesheet

class EntryIn(BaseModel):
    project_id: uuid.UUID | None = None
    category_id: uuid.UUID
    minutes: int = Field(gt=0)
    description: str = Field(min_length=2, max_length=1000)

    clean = field_validator("description")(classmethod(_strip))

    @field_validator("minutes")
    @classmethod
    def quarters(cls, v: int) -> int:
        if v > 24 * 60:
            raise ValueError("A day can't have more than 24 hours.")
        if v % 15:
            raise ValueError("Use steps of 15 minutes.")
        return v


class SaveIn(BaseModel):
    entries: list[EntryIn] = Field(max_length=30)


class EntryOut(BaseModel):
    id: uuid.UUID
    project: ProjectOut | None
    category: CategoryOut
    minutes: int
    description: str


class Attendance(BaseModel):
    """What attendance says about the day, for comparison."""

    status: str
    day_type: str
    minutes: int | None  # time in the office (check-in to check-out)
    leave: str | None
    remote: str | None


class Flag(BaseModel):
    kind: Literal["more_than_office", "less_than_office", "no_attendance", "on_leave"]
    message: str


class HistoryItem(BaseModel):
    action: str
    by: str | None
    note: str | None
    at: datetime


class TimesheetOut(BaseModel):
    id: uuid.UUID | None  # empty for a day nothing has been saved for yet
    work_date: date
    employee: EmployeeListItem
    status: TimesheetStatus | None
    total_minutes: int
    entries: list[EntryOut]
    submitted_at: datetime | None
    times_submitted: int
    reviewed_by: str | None
    reviewed_at: datetime | None
    review_note: str | None
    manager_id: uuid.UUID | None = None
    manager_name: str | None = None
    manager_action_at: datetime | None = None
    manager_note: str | None = None
    attendance: Attendance
    flag: Flag | None
    history: list[HistoryItem]
    can_edit: bool
    can_submit: bool
    can_recall: bool
    can_review: bool
    can_reopen: bool


class DayRow(BaseModel):
    date: date
    day_type: str  # working / weekly_off / holiday
    attendance: Attendance
    timesheet_id: uuid.UUID | None
    status: TimesheetStatus | None
    total_minutes: int
    flag: Flag | None
    missing: bool  # a past working day, at work or remote, with nothing sent


class MonthOut(BaseModel):
    month: str
    employee: EmployeeListItem
    days: list[DayRow]
    logged_minutes: int
    approved_minutes: int
    missing_days: int
    flagged_days: int


class ApproveManyIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=500)

    clean = field_validator("note")(classmethod(_strip))


class NoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)

    clean = field_validator("note")(classmethod(_strip))


class ProjectHours(BaseModel):
    project: str
    client: str | None
    minutes: int
    people: int


class PersonHours(BaseModel):
    employee: EmployeeListItem
    logged_minutes: int
    approved_minutes: int
    office_minutes: int
    submitted_days: int
    missing_days: int
    flagged_days: int


class ReportOut(BaseModel):
    month: str
    by_project: list[ProjectHours]
    by_category: list[ProjectHours]
    by_person: list[PersonHours]


# ---------------------------------------------------------------- monthly timesheets (from Jan 2027)

class MonthlyDayRow(BaseModel):
    date: date
    day_type: str
    status: str
    late: bool = False
    remote: str | None = None
    check_in: str | None = None
    check_out: str | None = None
    office_minutes: int | None = None
    is_corrected: bool = False
    has_pending_request: bool = False
    leave_name: str | None = None
    holiday_name: str | None = None
    activity_minutes: int = 0
    entries: list[EntryOut] = []
    flag: Flag | None = None
    no_activities: bool = False


class MonthlyWarning(BaseModel):
    kind: Literal["missed_checkout", "pending_correction", "no_activities", "discrepancy"]
    date: date
    message: str


class MonthlyTimesheetOut(BaseModel):
    id: uuid.UUID | None = None
    month: str
    employee: EmployeeListItem
    status: MonthlyTimesheetStatus
    deadline: date
    can_submit: bool
    can_hr_submit: bool = False
    can_edit: bool
    can_review: bool
    can_reopen: bool
    submitted_at: datetime | None = None
    manager_name: str | None = None
    manager_action_at: datetime | None = None
    manager_note: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    reopened_by: str | None = None
    reopened_at: datetime | None = None
    reopen_reason: str | None = None
    office_minutes_total: int
    activity_minutes_total: int
    days: list[MonthlyDayRow]
    warnings: list[MonthlyWarning]
    history: list[HistoryItem]


class MonthlyQueueItem(BaseModel):
    id: uuid.UUID
    month: str
    employee: EmployeeListItem
    status: MonthlyTimesheetStatus
    deadline: date
    submitted_at: datetime | None = None
    office_minutes_total: int
    activity_minutes_total: int
    warning_count: int
    can_review: bool


class LateTimesheetItem(BaseModel):
    month: str
    deadline: date
    employee: EmployeeListItem
    status: MonthlyTimesheetStatus
