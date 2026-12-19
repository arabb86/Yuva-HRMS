import uuid
from datetime import date

from pydantic import BaseModel

from app.schemas.attendance import RequestOut
from app.schemas.employees import Ref
from app.schemas.leave import LeaveRequestOut
from app.schemas.timesheets import MonthlyQueueItem, TimesheetOut


class TeamMemberOut(BaseModel):
    """Direct report work details only. Sensitive personal and financial fields are omitted."""

    id: uuid.UUID
    employee_code: str
    employee_id: str | None = None
    full_name: str
    personal_email: str | None = None  # not shown to managers (25 Nov 2026)
    work_email: str | None = None
    mobile: str | None = None
    date_of_joining: date | None = None
    department: Ref | None = None
    designation: Ref | None = None
    employment_type: str | None = None
    employment_status: str
    attendance_today: str | None = None  # "present", "late", "half_day", "absent", "on_leave", "remote"
    leave_today: str | None = None  # Leave type name if on leave today


class UpcomingPerson(BaseModel):
    id: uuid.UUID
    employee_code: str
    employee_id: str | None = None
    full_name: str
    department: str | None = None
    designation: str | None = None
    date: date  # date_of_joining or date_of_exit


class TeamSummaryOut(BaseModel):
    team_count: int
    present_today: int
    on_leave_today: int
    pending_approvals: int
    upcoming_joiners: list[UpcomingPerson] = []
    upcoming_leavers: list[UpcomingPerson] = []


class AddTeamMemberIn(BaseModel):
    employee_id: uuid.UUID


class TeamCandidateOut(BaseModel):
    id: uuid.UUID
    employee_code: str
    employee_id: str | None = None
    full_name: str
    department: str | None = None
    designation: str | None = None


class TeamApprovalsOut(BaseModel):
    leave: list[LeaveRequestOut]
    timesheets: list[TimesheetOut]
    monthly_timesheets: list[MonthlyQueueItem] = []
    attendance: list[RequestOut]
