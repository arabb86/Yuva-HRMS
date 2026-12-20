"""Internal training: programs made of steps (documents, links, text), assigned to people, with progress.

The content is up to HR: a program is just an ordered list of steps. Programs marked for new joiners
are assigned automatically when HR completes someone's onboarding.
"""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk


class ProgramStatus(str, enum.Enum):
    draft = "draft"  # being put together; can't be assigned
    published = "published"  # can be assigned
    archived = "archived"  # no new assignments; history kept


class StepKind(str, enum.Enum):
    document = "document"  # a file HR uploaded
    link = "link"  # a video, a shared file, a web page
    text = "text"  # instructions or a policy to read
    quiz = "quiz"  # multiple-choice assessment


class AssignSource(str, enum.Enum):
    person = "person"
    department = "department"
    new_joiner = "new_joiner"


class TrainingProgram(UUIDPk, Timestamps, Base):
    __tablename__ = "training_programs"

    title: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ProgramStatus] = mapped_column(Enum(ProgramStatus, name="training_program_status"), nullable=False,
                                                  default=ProgramStatus.draft)
    for_new_joiners: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    due_days: Mapped[int | None] = mapped_column(Integer)  # due this many days after it's assigned; empty = no due date
    pass_mark_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=80)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))

    steps: Mapped[list["TrainingStep"]] = relationship(
        back_populates="program", cascade="all, delete-orphan", order_by="TrainingStep.position", lazy="selectin"
    )


class TrainingStep(UUIDPk, Timestamps, Base):
    __tablename__ = "training_steps"

    program_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("training_programs.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    kind: Mapped[StepKind] = mapped_column(Enum(StepKind, name="training_step_kind"), nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)  # the text itself, or a short note for a link or document
    url: Mapped[str | None] = mapped_column(String(1000))
    file_key: Mapped[str | None] = mapped_column(String(300))
    file_name: Mapped[str | None] = mapped_column(String(255))
    file_type: Mapped[str | None] = mapped_column(String(120))
    file_size: Mapped[int | None] = mapped_column(BigInteger)
    quiz_questions: Mapped[list[dict] | None] = mapped_column(JSONB)

    program: Mapped[TrainingProgram] = relationship(back_populates="steps")


class TrainingAssignment(UUIDPk, Base):
    __tablename__ = "training_assignments"
    __table_args__ = (UniqueConstraint("program_id", "employee_id", name="uq_training_assignment"),)

    program_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("training_programs.id", ondelete="RESTRICT"), index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="RESTRICT"), index=True)
    source: Mapped[AssignSource] = mapped_column(Enum(AssignSource, name="training_assign_source"), nullable=False)
    assigned_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    completion_note: Mapped[str | None] = mapped_column(String(500))  # when HR marks it complete
    extra_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overdue_reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    overdue_escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence_key: Mapped[str | None] = mapped_column(String(300))
    evidence_name: Mapped[str | None] = mapped_column(String(255))
    evidence_type: Mapped[str | None] = mapped_column(String(120))
    evidence_size: Mapped[int | None] = mapped_column(BigInteger)

    program: Mapped[TrainingProgram] = relationship(lazy="joined")
    employee: Mapped["Employee"] = relationship(lazy="joined")  # noqa: F821
    progress: Mapped[list["StepProgress"]] = relationship(back_populates="assignment", cascade="all, delete-orphan", lazy="selectin")
    quiz_attempts: Mapped[list["TrainingQuizAttempt"]] = relationship(
        back_populates="assignment", cascade="all, delete-orphan", order_by="TrainingQuizAttempt.attempt_number", lazy="selectin"
    )
    events: Mapped[list["TrainingAssignmentEvent"]] = relationship(
        back_populates="assignment", cascade="all, delete-orphan", order_by="TrainingAssignmentEvent.created_at", lazy="selectin"
    )


class StepProgress(UUIDPk, Base):
    __tablename__ = "training_step_progress"
    __table_args__ = (UniqueConstraint("assignment_id", "step_id", name="uq_training_step_progress"),)

    assignment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("training_assignments.id", ondelete="CASCADE"), index=True)
    step_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("training_steps.id", ondelete="CASCADE"), index=True)
    done_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    assignment: Mapped[TrainingAssignment] = relationship(back_populates="progress")


class TrainingQuizAttempt(UUIDPk, Base):
    __tablename__ = "training_quiz_attempts"

    assignment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("training_assignments.id", ondelete="CASCADE"), index=True)
    step_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("training_steps.id", ondelete="CASCADE"), index=True)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    score_percent: Mapped[int] = mapped_column(Integer, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    assignment: Mapped[TrainingAssignment] = relationship(back_populates="quiz_attempts")


class TrainingAssignmentEvent(UUIDPk, Base):
    __tablename__ = "training_assignment_events"

    assignment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("training_assignments.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    assignment: Mapped[TrainingAssignment] = relationship(back_populates="events")


class RecommendationStatus(str, enum.Enum):
    pending = "pending"
    assigned = "assigned"
    not_now = "not_now"


class TrainingRecommendation(UUIDPk, Timestamps, Base):
    __tablename__ = "training_recommendations"

    manager_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    topic: Mapped[str] = mapped_column(String(200), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[RecommendationStatus] = mapped_column(
        Enum(RecommendationStatus, name="training_recommendation_status"), nullable=False, default=RecommendationStatus.pending
    )
    decided_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(500))

    employee: Mapped["Employee"] = relationship(lazy="joined")  # noqa: F821
