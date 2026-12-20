"""Reimbursements: claims and receipts."""

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, Enum, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk


class ReimbursementType(str, enum.Enum):
    mobile_internet = "mobile_internet"
    business_travel = "business_travel"
    client_meeting = "client_meeting"
    other_pre_approved = "other_pre_approved"


class ReimbursementStatus(str, enum.Enum):
    submitted = "submitted"
    manager_approved = "manager_approved"
    returned = "returned"
    rejected = "rejected"
    verified = "verified"
    paid = "paid"
    withdrawn = "withdrawn"


class ReimbursementPayoutMode(str, enum.Enum):
    payroll = "payroll"
    separate = "separate"


class ReimbursementClaim(UUIDPk, Timestamps, Base):
    __tablename__ = "reimbursement_claims"
    __table_args__ = (CheckConstraint("amount > 0", name="reimbursement_amount_positive"),)

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True)
    claim_type: Mapped[ReimbursementType] = mapped_column(Enum(ReimbursementType, name="reimbursement_type"), nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    business_purpose: Mapped[str] = mapped_column(String(500), nullable=False)
    project_client: Mapped[str] = mapped_column(String(200), nullable=False)
    pre_approved_by: Mapped[str | None] = mapped_column(String(120))
    pre_approved_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[ReimbursementStatus] = mapped_column(
        Enum(ReimbursementStatus, name="reimbursement_status"), nullable=False, default=ReimbursementStatus.submitted, index=True
    )

    manager_reviewer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    manager_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    manager_note: Mapped[str | None] = mapped_column(String(500))

    finance_reviewer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    finance_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finance_note: Mapped[str | None] = mapped_column(String(500))

    payout_mode: Mapped[ReimbursementPayoutMode | None] = mapped_column(Enum(ReimbursementPayoutMode, name="reimbursement_payout_mode"))
    payroll_month: Mapped[date | None] = mapped_column(Date)
    payroll_component_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("salary_components.id", ondelete="SET NULL"))
    payroll_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("payroll_runs.id", ondelete="SET NULL"))

    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    payment_date: Mapped[date | None] = mapped_column(Date)
    bank_reference: Mapped[str | None] = mapped_column(String(100))

    employee: Mapped["Employee"] = relationship(lazy="joined")  # noqa: F821
    receipts: Mapped[list["ReimbursementReceipt"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan", order_by="ReimbursementReceipt.created_at", lazy="selectin"
    )


class ReimbursementReceipt(UUIDPk, Base):
    __tablename__ = "reimbursement_receipts"

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("reimbursement_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_key: Mapped[str] = mapped_column(String(300), nullable=False)
    file_name: Mapped[str] = mapped_column(String(200), nullable=False)
    file_type: Mapped[str] = mapped_column(String(80), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)

    claim: Mapped[ReimbursementClaim] = relationship(back_populates="receipts")
