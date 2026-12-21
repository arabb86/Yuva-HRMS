"""Reimbursements schemas."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.employees import EmployeeListItem


def _strip(cls, v: str | None) -> str | None:
    return v.strip() if isinstance(v, str) else v


class ReceiptOut(BaseModel):
    id: uuid.UUID
    file_name: str
    file_type: str
    file_size: int
    created_at: datetime


class ClaimOut(BaseModel):
    id: uuid.UUID
    employee: EmployeeListItem
    claim_type: str
    expense_date: date
    amount: Decimal
    business_purpose: str
    project_client: str
    pre_approved_by: str | None = None
    pre_approved_on: date | None = None
    status: str
    manager_reviewer: str | None = None
    manager_reviewed_at: datetime | None = None
    manager_note: str | None = None
    finance_reviewer: str | None = None
    finance_reviewed_at: datetime | None = None
    finance_note: str | None = None
    payout_mode: str | None = None
    payroll_month: date | None = None
    payroll_component_id: uuid.UUID | None = None
    payroll_component_name: str | None = None
    payment_date: date | None = None
    bank_reference: str | None = None
    paid_at: datetime | None = None
    receipts: list[ReceiptOut] = []
    can_edit: bool = False
    can_withdraw: bool = False
    can_manager_act: bool = False
    can_finance_act: bool = False
    created_at: datetime
    updated_at: datetime


class NoteIn(BaseModel):
    note: str = Field(min_length=3, max_length=500)
    clean = field_validator("note")(classmethod(_strip))


class OptionalNoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)
    clean = field_validator("note")(classmethod(_strip))


class VerifyClaimIn(BaseModel):
    payout_mode: Literal["payroll", "separate"]
    payroll_month: str | None = None  # YYYY-MM
    payroll_component_id: uuid.UUID | None = None
    payment_date: date | None = None
    bank_reference: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=500)

    clean_ref = field_validator("bank_reference")(classmethod(_strip))
    clean_note = field_validator("note")(classmethod(_strip))
