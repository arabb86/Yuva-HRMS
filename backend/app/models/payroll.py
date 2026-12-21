"""Payroll: HR-defined salary components, effective-dated salaries (CTC), monthly runs and payslips.

Nothing about pay is built in. HR defines every component and how it is worked out. A salary is the
yearly CTC; each month: CTC - employer costs = gross (split into earnings); gross - employee
deductions = net pay. Every line of that breakdown is stored on the run.
"""

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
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
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk

Money = Numeric(14, 2)


class ComponentKind(str, enum.Enum):
    earning = "earning"  # part of gross salary
    employer = "employer"  # the employer's cost inside CTC (e.g. employer PF); not paid to the employee
    deduction = "deduction"  # taken from gross to reach net pay (e.g. employee PF, Professional Tax, TDS)


class ComponentMethod(str, enum.Enum):
    fixed = "fixed"  # a fixed monthly amount
    percent_ctc = "percent_ctc"  # % of monthly CTC
    percent_of = "percent_of"  # % of another earning (e.g. HRA = 40% of Basic), optionally with the base capped
    percent_gross = "percent_gross"  # % of gross, optionally only while gross is at or below a limit (e.g. ESI)
    remainder = "remainder"  # the earning that takes whatever is left so earnings add up to gross (one only)
    slab = "slab"  # an amount by gross range (e.g. Professional Tax)
    manual = "manual"  # entered by HR in each month's run (bonus, incentive, TDS, advance recovery)


class SalaryComponent(UUIDPk, Timestamps, Base):
    __tablename__ = "salary_components"
    __table_args__ = (
        Index("uq_salary_components_code_ci", text("lower(code)"), unique=True),
        Index("uq_salary_components_name_ci", text("lower(name)"), unique=True),
    )

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    kind: Mapped[ComponentKind] = mapped_column(Enum(ComponentKind, name="salary_component_kind"), nullable=False)
    method: Mapped[ComponentMethod] = mapped_column(Enum(ComponentMethod, name="salary_component_method"), nullable=False)
    value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))  # amount, or percentage
    base_code: Mapped[str | None] = mapped_column(String(20))  # for percent_of
    base_cap: Mapped[Decimal | None] = mapped_column(Money)  # the base is capped at this before the % (e.g. PF wage ceiling)
    gross_limit: Mapped[Decimal | None] = mapped_column(Money)  # applies only while monthly gross <= this
    slabs: Mapped[list | None] = mapped_column(JSONB)  # [{"up_to": 15000, "amount": 0}, {"up_to": null, "amount": 200}]
    prorate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)  # reduced for unpaid days
    applies_by_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)  # each employee can differ
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    description: Mapped[str | None] = mapped_column(String(300))


class SalaryApprovalStatus(str, enum.Enum):
    waiting = "waiting"
    approved = "approved"
    returned = "returned"


class EmployeeSalary(UUIDPk, Base):
    """A salary from a date. A revision is a new row; the old ones are the history."""

    __tablename__ = "employee_salaries"
    __table_args__ = (
        UniqueConstraint("employee_id", "effective_from", name="uq_employee_salaries_date"),
        CheckConstraint("annual_ctc > 0", name="ctc_positive"),
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="RESTRICT"), index=True)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    annual_ctc: Mapped[Decimal] = mapped_column(Money, nullable=False)
    # Per-employee differences: {component_id: {"enabled": true/false, "value": "1234.00"}}
    overrides: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    note: Mapped[str | None] = mapped_column(String(300))
    approval_status: Mapped[SalaryApprovalStatus] = mapped_column(
        Enum(SalaryApprovalStatus, name="salary_approval_status"), nullable=False, default=SalaryApprovalStatus.waiting
    )
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class RunStatus(str, enum.Enum):
    draft = "draft"  # being prepared; can be recalculated and edited
    submitted = "submitted"  # waiting for Finance to verify
    verified = "verified"  # waiting for the Director to approve
    approved = "approved"  # waiting for Finance to record payment
    paid = "paid"  # salary transferred; payslips released
    returned = "returned"  # sent back to HR; editable like draft
    finalized = "finalized"  # legacy alias migrated to paid


LOCKED_RUN_STATUSES = (RunStatus.submitted, RunStatus.verified, RunStatus.approved, RunStatus.paid)
EDITABLE_RUN_STATUSES = (RunStatus.draft, RunStatus.returned)


class PayrollRun(UUIDPk, Timestamps, Base):
    __tablename__ = "payroll_runs"

    month: Mapped[date] = mapped_column(Date, unique=True, nullable=False)  # the 1st of the month
    status: Mapped[RunStatus] = mapped_column(Enum(RunStatus, name="payroll_run_status"), nullable=False, default=RunStatus.draft)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # times paid
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    submitted_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    transfer_date: Mapped[date | None] = mapped_column(Date)
    bank_reference: Mapped[str | None] = mapped_column(String(100))
    finalized_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    calculated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    settings: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)  # the payroll settings used

    lines: Mapped[list["PayrollLine"]] = relationship(back_populates="run", cascade="all, delete-orphan", lazy="selectin")
    reopen_requests: Mapped[list["PayrollReopenRequest"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="PayrollReopenRequest.created_at.desc()",
        lazy="selectin",
    )


class ReopenStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    refused = "refused"


class PayrollReopenRequest(UUIDPk, Timestamps, Base):
    __tablename__ = "payroll_reopen_requests"

    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("payroll_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    version_before: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    requested_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[ReopenStatus] = mapped_column(Enum(ReopenStatus, name="payroll_reopen_status"), nullable=False, default=ReopenStatus.pending)
    decided_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(500))
    changed_employees: Mapped[list[dict] | None] = mapped_column(JSONB)

    run: Mapped["PayrollRun"] = relationship(back_populates="reopen_requests")


class PayrollLine(UUIDPk, Base):
    """One employee's pay for one run, with the whole breakdown."""

    __tablename__ = "payroll_lines"
    __table_args__ = (UniqueConstraint("run_id", "employee_id", name="uq_payroll_lines_employee"),)

    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("payroll_runs.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="RESTRICT"), index=True)
    salary_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("employee_salaries.id", ondelete="RESTRICT"))
    on_hold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # left out of this month by HR
    # Inputs HR can change
    manual: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)  # {component_id: "amount"}
    extra_unpaid_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    note: Mapped[str | None] = mapped_column(String(300))
    # Worked out
    annual_ctc: Mapped[Decimal] = mapped_column(Money, nullable=False, default=0)
    monthly_ctc: Mapped[Decimal] = mapped_column(Money, nullable=False, default=0)
    period_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)  # the divisor
    employed_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    leave_unpaid_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    late_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    late_penalty_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    auto_unpaid_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    auto_unpaid_removed_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    auto_unpaid_remove_reason: Mapped[str | None] = mapped_column(String(300))
    auto_unpaid_removed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    paid_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    gross: Mapped[Decimal] = mapped_column(Money, nullable=False, default=0)
    employer_costs: Mapped[Decimal] = mapped_column(Money, nullable=False, default=0)
    deductions: Mapped[Decimal] = mapped_column(Money, nullable=False, default=0)
    net: Mapped[Decimal] = mapped_column(Money, nullable=False, default=0)
    breakdown: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    exceptions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)  # [{"level": "block"/"warn", "message"}]
    employee_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)  # name, designation... as paid

    run: Mapped[PayrollRun] = relationship(back_populates="lines")
    employee: Mapped["Employee"] = relationship(lazy="joined")  # noqa: F821


class Payslip(UUIDPk, Base):
    """What was released to the employee when a run was finalised. A correction adds a new version."""

    __tablename__ = "payslips"
    __table_args__ = (UniqueConstraint("run_id", "employee_id", "version", name="uq_payslips_version"),)

    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("payroll_runs.id", ondelete="RESTRICT"), index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="RESTRICT"), index=True)
    month: Mapped[date] = mapped_column(Date, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)  # the whole line, frozen
    released_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class RunEvent(UUIDPk, Base):
    __tablename__ = "payroll_run_events"

    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("payroll_runs.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PayrollAdjustment(UUIDPk, Timestamps, Base):
    """Late attendance/leave correction for a locked month, settled in the next open run or by hand."""

    __tablename__ = "payroll_adjustments"

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True)
    source_month: Mapped[date] = mapped_column(Date, nullable=False)
    days: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    cause_type: Mapped[str] = mapped_column(String(40), nullable=False)
    cause_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    settled_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("payroll_runs.id", ondelete="SET NULL"), index=True)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    settled_by_hand: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    settled_by_hand_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    settled_by_hand_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    settled_by_hand_note: Mapped[str | None] = mapped_column(String(300))

    employee: Mapped["Employee"] = relationship(lazy="joined")  # noqa: F821
