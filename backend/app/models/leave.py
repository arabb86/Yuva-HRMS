"""Leave: types and their policy settings (all set by HR), requests, and the balance ledger.

A balance is never stored. It is the sum of ledger lines for one employee, leave type and leave
year: credits, carry forward, HR adjustments, approved leave (negative) and refunds. Every change
is a new line, so a balance can always be traced back.
"""

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk

Days = Numeric(6, 2)


class CreditMethod(str, enum.Enum):
    yearly = "yearly"  # the whole year's days at the start of the leave year
    quarterly = "quarterly"  # a quarter at the start of each quarter (Jan, Apr, Jul, Oct)
    monthly = "monthly"  # a twelfth on the first of each month
    none = "none"  # no fixed balance: HR grants days when needed (maternity, bereavement...)


class CarryForward(str, enum.Enum):
    none = "none"
    all = "all"
    capped = "capped"


class LeaveType(UUIDPk, Timestamps, Base):
    __tablename__ = "leave_types"
    __table_args__ = (
        Index("uq_leave_types_name_ci", text("lower(name)"), unique=True),
        Index("uq_leave_types_code_ci", text("lower(code)"), unique=True),
        CheckConstraint("annual_days IS NULL OR annual_days >= 0", name="annual_days_positive"),
        CheckConstraint("carry_forward_cap IS NULL OR carry_forward_cap >= 0", name="cap_positive"),
        CheckConstraint("backdate_days BETWEEN 0 AND 365", name="backdate_range"),
        CheckConstraint("min_notice_days BETWEEN 0 AND 365", name="min_notice_range"),
    )

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    code: Mapped[str] = mapped_column(String(10), nullable=False)
    color: Mapped[str] = mapped_column(String(7), nullable=False, default="#2563eb")
    description: Mapped[str | None] = mapped_column(String(300))
    is_paid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    credit_method: Mapped[CreditMethod] = mapped_column(Enum(CreditMethod, name="leave_credit_method"), nullable=False)
    next_credit_method: Mapped[CreditMethod | None] = mapped_column(Enum(CreditMethod, name="leave_credit_method"))
    next_credit_from_year: Mapped[int | None] = mapped_column(Integer)
    annual_days: Mapped[Decimal | None] = mapped_column(Days)  # empty when credit_method is "none"
    prorate_on_joining: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    carry_forward: Mapped[CarryForward] = mapped_column(Enum(CarryForward, name="leave_carry_forward"), nullable=False,
                                                        default=CarryForward.none)
    carry_forward_cap: Mapped[Decimal | None] = mapped_column(Days)

    allow_half_day: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    count_non_working_days: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # weekly offs, holidays
    allow_negative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    backdate_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    min_notice_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    document_after_days: Mapped[Decimal | None] = mapped_column(Days)  # a document is required above this many days
    employment_types: Mapped[list[str] | None] = mapped_column(ARRAY(String(20)))  # empty = everyone

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class LedgerKind(str, enum.Enum):
    credit = "credit"  # yearly or monthly entitlement
    carry_forward = "carry_forward"  # brought in from the previous leave year
    lapse = "lapse"  # not carried forward at year end
    adjustment = "adjustment"  # HR, by hand, with a reason
    leave = "leave"  # approved leave (negative)
    refund = "refund"  # cancelled or shortened approved leave


class LeaveLedger(UUIDPk, Base):
    __tablename__ = "leave_ledger"
    __table_args__ = (
        # Automatic entries (credits, carry forward, lapse) are keyed by period so a job that
        # runs twice, or on two servers at once, can never add them twice.
        Index("uq_leave_ledger_period", "employee_id", "leave_type_id", "period", unique=True,
              postgresql_where=text("period IS NOT NULL")),
        Index("ix_leave_ledger_balance", "employee_id", "leave_type_id", "leave_year"),
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="RESTRICT"), nullable=False)
    leave_type_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("leave_types.id", ondelete="RESTRICT"), nullable=False)
    leave_year: Mapped[int] = mapped_column(Integer, nullable=False)  # the calendar year the leave year starts in
    kind: Mapped[LedgerKind] = mapped_column(Enum(LedgerKind, name="leave_ledger_kind"), nullable=False)
    days: Mapped[Decimal] = mapped_column(Days, nullable=False)  # signed
    period: Mapped[str | None] = mapped_column(String(20))  # e.g. "2026", "2026-11", "cf:2027"
    leave_request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("leave_requests.id", ondelete="RESTRICT"))
    note: Mapped[str | None] = mapped_column(String(300))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class LeaveStatus(str, enum.Enum):
    pending = "pending"
    manager_approved = "manager_approved"
    approved = "approved"
    rejected = "rejected"
    cancelled = "cancelled"


class HalfDay(str, enum.Enum):
    first = "first"  # morning
    second = "second"  # afternoon


class LeaveRequest(UUIDPk, Timestamps, Base):
    __tablename__ = "leave_requests"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="dates_in_order"),
        CheckConstraint("half_day IS NULL OR start_date = end_date", name="half_day_single_date"),
        Index("ix_leave_requests_employee_dates", "employee_id", "start_date", "end_date"),
        Index("ix_leave_requests_status", "status", "created_at"),
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="RESTRICT"), nullable=False)
    leave_type_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("leave_types.id", ondelete="RESTRICT"), nullable=False)
    leave_year: Mapped[int] = mapped_column(Integer, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    half_day: Mapped[HalfDay | None] = mapped_column(Enum(HalfDay, name="leave_half_day"))
    days: Mapped[Decimal] = mapped_column(Days, nullable=False)  # counted per the type's rules when applied
    unpaid_days: Mapped[Decimal] = mapped_column(Days, nullable=False, default=Decimal("0"))  # extra days recorded as Leave Without Pay
    exception_reason: Mapped[str | None] = mapped_column(String(120))  # e.g. "Needs HR approval: beyond balance"
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[LeaveStatus] = mapped_column(Enum(LeaveStatus, name="leave_status"), nullable=False, default=LeaveStatus.pending)

    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(String(500))

    # Manager review step (20 Nov 2026)
    manager_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    manager_action_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    manager_note: Mapped[str | None] = mapped_column(String(500))

    cancelled_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_note: Mapped[str | None] = mapped_column(String(500))
    original_end_date: Mapped[date | None] = mapped_column(Date)  # set when the remaining days of a leave were cancelled
    # Days of this leave the person came to work after all (checked in); each was given back with a refund line.
    worked_dates: Mapped[list[date]] = mapped_column(ARRAY(Date), nullable=False, server_default=text("'{}'"))

    # Optional supporting document (e.g. a medical certificate). The bytes live in file storage.
    document_key: Mapped[str | None] = mapped_column(String(300))
    document_name: Mapped[str | None] = mapped_column(String(255))
    document_type: Mapped[str | None] = mapped_column(String(100))
    document_size: Mapped[int | None] = mapped_column(BigInteger)

    employee: Mapped["Employee"] = relationship(lazy="joined")  # noqa: F821
    leave_type: Mapped[LeaveType] = relationship(lazy="joined")
