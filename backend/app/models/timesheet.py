"""Timesheets: what someone worked on each day, against HR's projects and task categories.

Separate from attendance (which records presence). The two are compared when read, and a day is
flagged when they differ by more than HR's threshold. Nothing forces them to match.
"""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk


class Project(UUIDPk, Timestamps, Base):
    __tablename__ = "projects"
    __table_args__ = (Index("uq_projects_name_ci", text("lower(name)"), unique=True),)

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    client: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(String(300))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class TaskCategory(UUIDPk, Timestamps, Base):
    __tablename__ = "task_categories"
    __table_args__ = (Index("uq_task_categories_name_ci", text("lower(name)"), unique=True),)

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class TimesheetStatus(str, enum.Enum):
    draft = "draft"  # being filled in (also after it is sent back or HR reopens it)
    submitted = "submitted"  # sent; locked until it is decided
    manager_approved = "manager_approved"  # approved by manager; waiting for HR
    approved = "approved"  # final; only HR can reopen it
    rejected = "rejected"  # sent back with a comment; the employee fixes it and sends it again


class Timesheet(UUIDPk, Timestamps, Base):
    """One person's timesheet for one day."""

    __tablename__ = "timesheets"
    __table_args__ = (
        UniqueConstraint("employee_id", "work_date", name="uq_timesheets_employee_date"),
        Index("ix_timesheets_status_date", "status", "work_date"),
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="RESTRICT"), nullable=False)
    work_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[TimesheetStatus] = mapped_column(Enum(TimesheetStatus, name="timesheet_status"), nullable=False,
                                                    default=TimesheetStatus.draft)
    total_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    times_submitted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(String(500))

    # Manager review step (20 Nov 2026)
    manager_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    manager_action_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    manager_note: Mapped[str | None] = mapped_column(String(500))

    employee: Mapped["Employee"] = relationship(lazy="joined")  # noqa: F821
    entries: Mapped[list["TimesheetEntry"]] = relationship(
        back_populates="timesheet", cascade="all, delete-orphan", order_by="TimesheetEntry.position", lazy="selectin"
    )


class TimesheetEntry(UUIDPk, Base):
    __tablename__ = "timesheet_entries"
    __table_args__ = (CheckConstraint("minutes > 0 AND minutes <= 1440", name="minutes_range"),)

    timesheet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("timesheets.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    project_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), index=True)
    category_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("task_categories.id", ondelete="RESTRICT"), index=True)
    minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)

    timesheet: Mapped[Timesheet] = relationship(back_populates="entries")
    project: Mapped[Project | None] = relationship(lazy="joined")
    category: Mapped[TaskCategory] = relationship(lazy="joined")


class MonthlyTimesheetStatus(str, enum.Enum):
    draft = "draft"
    submitted = "submitted"
    manager_approved = "manager_approved"
    returned = "returned"
    approved = "approved"


class MonthlyTimesheet(UUIDPk, Timestamps, Base):
    """One person's monthly timesheet from Jan 2027 onwards."""

    __tablename__ = "monthly_timesheets"
    __table_args__ = (
        UniqueConstraint("employee_id", "month", name="uq_monthly_timesheets_employee_month"),
        Index("ix_monthly_timesheets_status_month", "status", "month"),
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="RESTRICT"), nullable=False)
    month: Mapped[date] = mapped_column(Date, nullable=False)  # always 1st of month
    status: Mapped[MonthlyTimesheetStatus] = mapped_column(
        Enum(MonthlyTimesheetStatus, name="monthly_timesheet_status"), nullable=False, default=MonthlyTimesheetStatus.draft
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    due_date: Mapped[date | None] = mapped_column(Date)  # optional custom deadline (e.g. leaver final month)

    manager_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    manager_action_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    manager_note: Mapped[str | None] = mapped_column(String(500))

    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(String(500))

    reopened_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reopen_reason: Mapped[str | None] = mapped_column(String(500))

    # Frozen day rows saved when HR gives final approval so later attendance corrections don't silently alter it.
    day_rows_snapshot: Mapped[list | None] = mapped_column(JSONB)
    deadline_reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    employee: Mapped["Employee"] = relationship(lazy="joined")  # noqa: F821
    events: Mapped[list["MonthlyTimesheetEvent"]] = relationship(
        back_populates="monthly_timesheet", cascade="all, delete-orphan",
        order_by="MonthlyTimesheetEvent.created_at", lazy="selectin",
    )


class MonthlyTimesheetEvent(UUIDPk, Base):
    __tablename__ = "monthly_timesheet_events"

    monthly_timesheet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("monthly_timesheets.id", ondelete="CASCADE"), index=True
    )
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    monthly_timesheet: Mapped[MonthlyTimesheet] = relationship(back_populates="events")
