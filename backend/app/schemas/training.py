import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models import AssignSource, ProgramStatus, StepKind
from app.schemas.employees import EmployeeListItem, _clean


def _strip(cls, v):
    return _clean(v)


def _text(cls, v: str | None) -> str | None:
    """Keep line breaks in longer text; trim the ends."""
    if v is None:
        return None
    v = "\n".join(line.rstrip() for line in v.strip().splitlines())
    return v or None


# ---------------------------------------------------------------- programs (HR)

class ProgramIn(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    description: str | None = Field(default=None, max_length=4000)
    for_new_joiners: bool = False
    is_mandatory: bool = False
    due_days: int | None = Field(default=None, ge=1, le=365)

    clean_title = field_validator("title")(classmethod(_strip))
    clean_desc = field_validator("description")(classmethod(_text))


class ProgramPatch(ProgramIn):
    status: ProgramStatus | None = None


class StepIn(BaseModel):
    """Text and link steps (checked in the service). Documents are uploaded as a form."""

    kind: Literal["text", "link"]
    title: str = Field(min_length=2, max_length=150)
    body: str | None = Field(default=None, max_length=20000)
    url: str | None = Field(default=None, max_length=1000)

    clean_title = field_validator("title", "url")(classmethod(_strip))
    clean_body = field_validator("body")(classmethod(_text))


class StepPatch(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    body: str | None = Field(default=None, max_length=20000)
    url: str | None = Field(default=None, max_length=1000)

    clean_title = field_validator("title", "url")(classmethod(_strip))
    clean_body = field_validator("body")(classmethod(_text))


class ReorderIn(BaseModel):
    step_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


class StepOut(BaseModel):
    id: uuid.UUID
    position: int
    kind: StepKind
    title: str
    body: str | None
    url: str | None
    file_name: str | None
    file_type: str | None
    file_size: int | None


class Counts(BaseModel):
    assigned: int = 0
    not_started: int = 0
    in_progress: int = 0
    completed: int = 0
    overdue: int = 0


class ProgramListItem(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    status: ProgramStatus
    for_new_joiners: bool
    is_mandatory: bool = False
    due_days: int | None
    step_count: int
    counts: Counts
    updated_at: datetime


class ProgramOut(ProgramListItem):
    steps: list[StepOut]
    created_by: str | None
    created_at: datetime


# ---------------------------------------------------------------- assignments

class AssignIn(BaseModel):
    employee_ids: list[uuid.UUID] = Field(default_factory=list, max_length=1000)
    department_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    due_date: date | None = None  # empty = the program's default, if it has one


class AssignResult(BaseModel):
    added: int
    already_assigned: int
    names: list[str]  # the people just added


class CompleteIn(BaseModel):
    note: str = Field(min_length=3, max_length=500)

    clean = field_validator("note")(classmethod(_strip))


State = Literal["not_started", "in_progress", "completed"]


class ProgramRef(BaseModel):
    id: uuid.UUID
    title: str
    status: ProgramStatus


class AssignmentOut(BaseModel):
    id: uuid.UUID
    program: ProgramRef
    employee: EmployeeListItem
    source: AssignSource
    assigned_at: datetime
    assigned_by: str | None
    due_date: date | None
    started_at: datetime | None
    completed_at: datetime | None
    completed_by: str | None
    completed_by_hr: bool
    completion_note: str | None
    steps_done: int
    steps_total: int
    state: State
    overdue: bool
    can_unassign: bool = False
    can_complete: bool = False


class StepProgressOut(StepOut):
    done: bool
    done_at: datetime | None


class AssignmentDetail(AssignmentOut):
    description: str | None
    steps: list[StepProgressOut]
    can_tick: bool = False


class TickIn(BaseModel):
    done: bool
