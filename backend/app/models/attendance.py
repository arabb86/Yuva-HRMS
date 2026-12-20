"""Attendance: approved office networks, shifts, holidays, each day's check-in/out, and requests.

Statuses (present, late, half day, absent...) are never stored. They are worked out when read,
from the recorded times and the rules, so a rule change (for example switching "left early" on)
applies consistently to past days too.
"""

import enum
import uuid
from datetime import date, datetime, time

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
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk


class OfficeNetwork(UUIDPk, Timestamps, Base):
    """A public IP address or range that counts as "in the office"."""

    __tablename__ = "office_networks"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    cidr: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)  # normalised, e.g. 183.83.38.235/32
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Shift(UUIDPk, Timestamps, Base):
    __tablename__ = "shifts"
    __table_args__ = (
        Index("uq_shifts_name_ci", text("lower(name)"), unique=True),
        Index("uq_shifts_one_default", "is_default", unique=True, postgresql_where=text("is_default")),
        CheckConstraint("grace_minutes BETWEEN 0 AND 240", name="grace_range"),
        CheckConstraint("early_leave_minutes BETWEEN 0 AND 240", name="early_range"),
    )

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    grace_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    early_leave_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)

    days: Mapped[list["ShiftDay"]] = relationship(
        back_populates="shift", cascade="all, delete-orphan", order_by="ShiftDay.weekday", lazy="selectin"
    )


class ShiftDay(UUIDPk, Base):
    """Working hours for one weekday of a shift. A weekday with no row is a weekly off."""

    __tablename__ = "shift_days"
    __table_args__ = (
        UniqueConstraint("shift_id", "weekday", name="uq_shift_days_weekday"),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),  # Monday = 0
        CheckConstraint("end_time > start_time", name="ends_after_start"),
        CheckConstraint("half_day_minutes > 0 AND half_day_minutes <= full_day_minutes", name="thresholds"),
    )

    shift_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shifts.id", ondelete="CASCADE"), index=True)
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    # Time in the office needed for a full day and a half day (breaks are included in the gap).
    full_day_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    half_day_minutes: Mapped[int] = mapped_column(Integer, nullable=False)

    shift: Mapped[Shift] = relationship(back_populates="days")


class Holiday(UUIDPk, Timestamps, Base):
    __tablename__ = "holidays"

    date: Mapped[date] = mapped_column(Date, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)


class AttendanceMode(str, enum.Enum):
    office = "office"  # checked in from an approved office network
    remote = "remote"  # an approved work-from-home or on-duty day


class AttendanceDay(UUIDPk, Timestamps, Base):
    """One person's check-in and check-out for one date, with the shift as it was that day."""

    __tablename__ = "attendance_days"
    __table_args__ = (UniqueConstraint("employee_id", "work_date", name="uq_attendance_days_employee_date"),)

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="RESTRICT"), index=True)
    work_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    check_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    check_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Verification evidence: the address the request came from and the network it matched.
    check_in_ip: Mapped[str | None] = mapped_column(String(45))
    check_out_ip: Mapped[str | None] = mapped_column(String(45))
    check_in_network: Mapped[str | None] = mapped_column(String(100))
    check_out_network: Mapped[str | None] = mapped_column(String(100))
    mode: Mapped[AttendanceMode] = mapped_column(Enum(AttendanceMode, name="attendance_mode"), nullable=False,
                                                 default=AttendanceMode.office)

    # The shift for that day, copied when the day is first recorded. Empty on a weekly off.
    shift_name: Mapped[str | None] = mapped_column(String(80))
    shift_start: Mapped[time | None] = mapped_column(Time)
    shift_end: Mapped[time | None] = mapped_column(Time)
    full_day_minutes: Mapped[int | None] = mapped_column(Integer)
    half_day_minutes: Mapped[int | None] = mapped_column(Integer)
    grace_minutes: Mapped[int | None] = mapped_column(Integer)
    early_leave_minutes: Mapped[int | None] = mapped_column(Integer)

    is_corrected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    note: Mapped[str | None] = mapped_column(String(500))


class RequestKind(str, enum.Enum):
    correction = "correction"  # fix or add check-in/out times for a day
    work_from_home = "work_from_home"
    on_duty = "on_duty"  # business travel, client site


class RequestStatus(str, enum.Enum):
    pending = "pending"
    manager_approved = "manager_approved"
    approved = "approved"
    rejected = "rejected"
    cancelled = "cancelled"


class AttendanceRequest(UUIDPk, Timestamps, Base):
    __tablename__ = "attendance_requests"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="dates_in_order"),
        Index("ix_attendance_requests_status_created", "status", "created_at"),
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="RESTRICT"), index=True)
    kind: Mapped[RequestKind] = mapped_column(Enum(RequestKind, name="attendance_request_kind"), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    check_in_time: Mapped[time | None] = mapped_column(Time)  # corrections only, office local time
    check_out_time: Mapped[time | None] = mapped_column(Time)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[RequestStatus] = mapped_column(Enum(RequestStatus, name="attendance_request_status"), nullable=False,
                                                  default=RequestStatus.pending)
    approver_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="either")
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(String(500))

    # Manager review step (20 Nov 2026)
    manager_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    manager_action_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    manager_note: Mapped[str | None] = mapped_column(String(500))
    document_key: Mapped[str | None] = mapped_column(String(255))
    document_name: Mapped[str | None] = mapped_column(String(255))
    document_type: Mapped[str | None] = mapped_column(String(80))
    document_size: Mapped[int | None] = mapped_column(Integer)

    employee: Mapped["Employee"] = relationship(lazy="joined")  # noqa: F821
