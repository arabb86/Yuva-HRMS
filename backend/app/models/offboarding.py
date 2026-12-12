"""Offboarding: an employee's exit and the checklist that goes with it."""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk


class ExitType(str, enum.Enum):
    resignation = "resignation"
    termination = "termination"
    contract_end = "contract_end"
    absconding = "absconding"
    other = "other"


class ExitStatus(str, enum.Enum):
    requested = "requested"  # employee resigned; HR hasn't accepted yet
    scheduled = "scheduled"  # last working day agreed; still working
    completed = "completed"  # last day passed; sign-in switched off
    cancelled = "cancelled"  # withdrawn or rejected


class ExitChecklistTemplate(UUIDPk, Timestamps, Base):
    """The standard list of tasks copied onto every new exit. HR edits it."""

    __tablename__ = "exit_checklist_template"

    title: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(String(300))
    owner_role: Mapped[str] = mapped_column(String(20), nullable=False, default="hr")  # manager | hr | hr_finance
    file_required_label: Mapped[str | None] = mapped_column(String(100))
    # Fixed key for items the app looks for (today only "final_settlement"); HR can rename the title freely.
    system_key: Mapped[str | None] = mapped_column(String(30))
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ExitCase(UUIDPk, Timestamps, Base):
    __tablename__ = "exit_cases"
    __table_args__ = (
        # At most one open exit per employee.
        Index("uq_exit_cases_one_open", "employee_id", unique=True,
              postgresql_where=text("status IN ('requested', 'scheduled')")),
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="RESTRICT"), index=True)
    exit_type: Mapped[ExitType] = mapped_column(Enum(ExitType, name="exit_type"), nullable=False)
    status: Mapped[ExitStatus] = mapped_column(Enum(ExitStatus, name="exit_status"), nullable=False)
    requested_last_day: Mapped[date | None] = mapped_column(Date)  # what the employee asked for
    last_working_day: Mapped[date | None] = mapped_column(Date)  # what HR agreed
    notice_given_on: Mapped[date | None] = mapped_column(Date)
    reason: Mapped[str | None] = mapped_column(Text)  # employee's words, or HR's internal note; HR and the employee only
    initiated_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    accepted_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    buyout_status: Mapped[str] = mapped_column(String(20), nullable=False, default="none")  # none | requested | approved | rejected
    buyout_decided_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    buyout_decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdraw_request_status: Mapped[str] = mapped_column(String(20), nullable=False, default="none")  # none | requested | approved | declined
    withdraw_request_reason: Mapped[str | None] = mapped_column(String(500))
    withdraw_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdraw_decided_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    withdraw_decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdraw_decline_reason: Mapped[str | None] = mapped_column(String(500))
    # Final settlement rules belong to payroll (Phase 8); until then it is only tracked.
    settlement_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending_payroll")
    # The relieving and experience letter (19 Nov 2026): released by HR, emailed, kept as a document.
    letter_doc_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employee_documents.id", ondelete="SET NULL", name="fk_exit_cases_letter"))
    letter_released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    letter_released_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL", name="fk_exit_cases_letter_by"))
    letter_emailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Split letters (5 Dec 2026): Relieving letter & Experience letter.
    relieving_letter_doc_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("employee_documents.id", ondelete="SET NULL"))
    relieving_letter_released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    relieving_letter_released_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    relieving_letter_emailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    experience_letter_doc_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("employee_documents.id", ondelete="SET NULL"))
    experience_letter_released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    experience_letter_released_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    experience_letter_emailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    employee: Mapped["Employee"] = relationship(lazy="joined")  # noqa: F821
    items: Mapped[list["ExitChecklistItem"]] = relationship(
        back_populates="exit_case", cascade="all, delete-orphan", order_by="ExitChecklistItem.position", lazy="selectin"
    )


class ExitChecklistItem(UUIDPk, Base):
    __tablename__ = "exit_checklist_items"

    exit_case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("exit_cases.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(String(300))
    owner_role: Mapped[str] = mapped_column(String(20), nullable=False, default="hr")  # manager | hr | hr_finance
    file_required_label: Mapped[str | None] = mapped_column(String(100))
    # Fixed key for items the app looks for (today only "final_settlement"); HR can rename the title freely.
    system_key: Mapped[str | None] = mapped_column(String(30))
    file_storage_key: Mapped[str | None] = mapped_column(String(300))
    file_name: Mapped[str | None] = mapped_column(String(255))
    file_content_type: Mapped[str | None] = mapped_column(String(100))
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    done_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    note: Mapped[str | None] = mapped_column(String(500))

    exit_case: Mapped[ExitCase] = relationship(back_populates="items")
