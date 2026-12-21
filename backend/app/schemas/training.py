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

class QuizQuestionIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    options: list[str] = Field(min_length=2, max_length=10)
    correct_index: int = Field(ge=0, le=9)

    clean_q = field_validator("question")(classmethod(_strip))


class QuizQuestionPublic(BaseModel):
    question: str
    options: list[str]


class QuizSubmitIn(BaseModel):
    answers: list[int] = Field(min_length=1, max_length=100)


class QuizAttemptOut(BaseModel):
    id: uuid.UUID
    step_id: uuid.UUID
    attempt_number: int
    score_percent: int
    passed: bool
    submitted_at: datetime


class TrainingEventOut(BaseModel):
    action: str
    note: str | None = None
    by: str | None = None
    at: datetime


class ProgramIn(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    description: str | None = Field(default=None, max_length=4000)
    for_new_joiners: bool = False
    is_mandatory: bool = False
    due_days: int | None = Field(default=None, ge=1, le=365)
    pass_mark_percent: int = Field(default=80, ge=1, le=100)
    max_attempts: int = Field(default=3, ge=1, le=20)

    clean_title = field_validator("title")(classmethod(_strip))
    clean_desc = field_validator("description")(classmethod(_text))


class ProgramPatch(ProgramIn):
    status: ProgramStatus | None = None
    is_mandatory: bool | None = None
    pass_mark_percent: int | None = Field(default=None, ge=1, le=100)
    max_attempts: int | None = Field(default=None, ge=1, le=20)


class StepIn(BaseModel):
    """Text, link and quiz steps (checked in the service). Documents are uploaded as a form."""

    kind: Literal["text", "link", "quiz"]
    title: str = Field(min_length=2, max_length=150)
    body: str | None = Field(default=None, max_length=20000)
    url: str | None = Field(default=None, max_length=1000)
    quiz_questions: list[QuizQuestionIn] | None = None

    clean_title = field_validator("title", "url")(classmethod(_strip))
    clean_body = field_validator("body")(classmethod(_text))


class StepPatch(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    body: str | None = Field(default=None, max_length=20000)
    url: str | None = Field(default=None, max_length=1000)
    quiz_questions: list[QuizQuestionIn] | None = None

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
    quiz_questions: list[QuizQuestionIn | QuizQuestionPublic] | None = None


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
    pass_mark_percent: int = 80
    max_attempts: int = 3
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


class DueDateIn(BaseModel):
    due_date: date
    note: str = Field(min_length=3, max_length=500)

    clean = field_validator("note")(classmethod(_strip))


class RefresherIn(BaseModel):
    due_date: date | None = None
    note: str = Field(min_length=3, max_length=500)

    clean = field_validator("note")(classmethod(_strip))


class RecommendIn(BaseModel):
    employee_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    topic: str = Field(min_length=3, max_length=200)
    reason: str = Field(min_length=3, max_length=500)

    clean = field_validator("topic", "reason")(classmethod(_strip))


class RecommendDecideIn(BaseModel):
    status: Literal["assigned", "not_now"]
    note: str = Field(min_length=3, max_length=500)

    clean = field_validator("note")(classmethod(_strip))


class RecommendationOut(BaseModel):
    id: uuid.UUID
    employee: EmployeeListItem
    topic: str
    reason: str
    status: Literal["pending", "assigned", "not_now"]
    manager_name: str | None = None
    decided_by: str | None = None
    decided_at: datetime | None = None
    decision_note: str | None = None
    created_at: datetime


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
    attempts_used: int = 0
    attempts_allowed: int = 3
    best_score: int | None = None
    quiz_passed: bool = False
    quiz_locked: bool = False
    extra_attempts: int = 0
    evidence_name: str | None = None
    refresher_reason: str | None = None


class StepProgressOut(StepOut):
    done: bool
    done_at: datetime | None


class AssignmentDetail(AssignmentOut):
    description: str | None
    steps: list[StepProgressOut]
    quiz_attempts: list[QuizAttemptOut] = []
    events: list[TrainingEventOut] = []
    can_tick: bool = False


class TickIn(BaseModel):
    done: bool
