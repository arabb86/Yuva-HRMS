import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models import ComponentKind, ComponentMethod, RunStatus
from app.schemas.employees import EmployeeListItem, _clean


def _strip(cls, v):
    return _clean(v)


# ---------------------------------------------------------------- components

class Slab(BaseModel):
    up_to: Decimal | None = Field(default=None, ge=0)  # empty = and above
    amount: Decimal = Field(ge=0)


class ComponentIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    code: str = Field(min_length=1, max_length=20)
    kind: ComponentKind
    method: ComponentMethod
    value: Decimal | None = Field(default=None, ge=0, le=10_000_000)
    base_code: str | None = Field(default=None, max_length=20)
    base_cap: Decimal | None = Field(default=None, ge=0)
    gross_limit: Decimal | None = Field(default=None, ge=0)
    slabs: list[Slab] | None = None
    prorate: bool = True
    applies_by_default: bool = True
    description: str | None = Field(default=None, max_length=300)

    clean = field_validator("name", "description")(classmethod(_strip))

    @field_validator("code", "base_code")
    @classmethod
    def clean_code(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip().upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,19}", v):
            raise ValueError("Use capital letters, numbers and _, starting with a letter (like HRA or PF_ER).")
        return v

    @model_validator(mode="after")
    def check(self):
        m, k = self.method, self.kind
        if m in (ComponentMethod.fixed, ComponentMethod.percent_ctc, ComponentMethod.percent_of, ComponentMethod.percent_gross) \
                and self.value is None:
            raise ValueError("Enter the amount or percentage.")
        if m != ComponentMethod.fixed and m not in (ComponentMethod.manual, ComponentMethod.slab, ComponentMethod.remainder) \
                and self.value is not None and self.value > 100:
            raise ValueError("A percentage can’t be more than 100.")
        if m == ComponentMethod.percent_of and not self.base_code:
            raise ValueError("Choose which earning it’s a percentage of.")
        if m == ComponentMethod.remainder and k != ComponentKind.earning:
            raise ValueError("Only an earning can take the rest of the CTC.")
        if m == ComponentMethod.percent_gross and k == ComponentKind.earning:
            raise ValueError("An earning can’t be a percentage of gross; use the rest of the CTC instead.")
        if m == ComponentMethod.slab:
            if k != ComponentKind.deduction:
                raise ValueError("Amounts by gross range are for deductions (like Professional Tax).")
            if not self.slabs:
                raise ValueError("Add at least one range.")
        if m != ComponentMethod.percent_of:
            self.base_code = None
            self.base_cap = None
        if m != ComponentMethod.percent_gross:
            self.gross_limit = None
        if m != ComponentMethod.slab:
            self.slabs = None
        if m in (ComponentMethod.remainder, ComponentMethod.manual, ComponentMethod.slab):
            self.value = None
        return self


class ComponentPatch(ComponentIn):
    is_active: bool = True


class ComponentOut(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    kind: ComponentKind
    method: ComponentMethod
    value: Decimal | None
    base_code: str | None
    base_cap: Decimal | None
    gross_limit: Decimal | None
    slabs: list[Slab] | None
    prorate: bool
    applies_by_default: bool
    is_active: bool
    description: str | None
    basis: str  # in words
    position: int


class OrderIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1)


# ---------------------------------------------------------------- salaries

class Override(BaseModel):
    enabled: bool | None = None  # empty = the company default
    value: Decimal | None = Field(default=None, ge=0)  # replaces the amount or %; for a manual item, the usual monthly amount


class SalaryIn(BaseModel):
    annual_ctc: Decimal = Field(gt=0, le=1_000_000_000)
    effective_from: date
    overrides: dict[uuid.UUID, Override] = Field(default_factory=dict)
    note: str | None = Field(default=None, max_length=300)

    clean = field_validator("note")(classmethod(_strip))


class PreviewIn(BaseModel):
    annual_ctc: Decimal = Field(gt=0, le=1_000_000_000)
    overrides: dict[uuid.UUID, Override] = Field(default_factory=dict)


class BreakdownLine(BaseModel):
    component_id: str
    code: str
    name: str
    kind: Literal["earning", "employer", "deduction"]
    basis: str
    full: str | None  # the full-month amount, before unpaid days
    amount: str


class Issue(BaseModel):
    level: Literal["block", "warn"]
    message: str


class PreviewOut(BaseModel):
    monthly_ctc: Decimal
    gross: Decimal
    employer_costs: Decimal
    deductions: Decimal
    net: Decimal
    lines: list[BreakdownLine]
    exceptions: list[Issue]


class SalaryOut(BaseModel):
    id: uuid.UUID
    effective_from: date
    annual_ctc: Decimal
    monthly_ctc: Decimal
    overrides: dict[str, Override]
    note: str | None
    approval_status: str
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    can_approve: bool = False
    created_by: str | None
    created_at: datetime
    can_delete: bool


class SalaryRow(BaseModel):
    employee: EmployeeListItem
    current: SalaryOut | None
    upcoming: SalaryOut | None  # a revision from a future date
    monthly_gross: Decimal | None
    monthly_net: Decimal | None
    not_paid_through_payroll: bool = False
    waiting_approval: bool = False


class SalaryDetail(BaseModel):
    employee: EmployeeListItem
    history: list[SalaryOut]
    preview: PreviewOut | None  # the current salary, a full month
    can_edit: bool  # not your own
    not_paid_through_payroll: bool = False


class NotPaidIn(BaseModel):
    not_paid_through_payroll: bool


# ---------------------------------------------------------------- runs

class Totals(BaseModel):
    people: int
    on_hold: int
    gross: Decimal
    employer_costs: Decimal
    deductions: Decimal
    net: Decimal
    ctc: Decimal
    blocking: int
    warnings: int


class RunSummary(BaseModel):
    id: uuid.UUID
    month: date
    status: RunStatus
    version: int
    due_date: date
    submitted_at: datetime | None = None
    submitted_by: str | None = None
    verified_at: datetime | None = None
    verified_by: str | None = None
    approved_at: datetime | None = None
    approved_by: str | None = None
    paid_at: datetime | None = None
    paid_by: str | None = None
    transfer_date: date | None = None
    bank_reference: str | None = None
    finalized_at: datetime | None = None
    finalized_by: str | None = None
    totals: Totals


class LineOut(BaseModel):
    id: uuid.UUID
    employee: EmployeeListItem
    on_hold: bool
    manual: dict[str, Decimal]
    extra_unpaid_days: Decimal
    note: str | None
    annual_ctc: Decimal
    monthly_ctc: Decimal
    period_days: Decimal
    employed_days: Decimal
    leave_unpaid_days: Decimal
    late_count: int = 0
    late_penalty_days: Decimal = Decimal(0)
    auto_unpaid_days: Decimal = Decimal(0)
    auto_unpaid_removed_days: Decimal = Decimal(0)
    auto_unpaid_remove_reason: str | None = None
    paid_days: Decimal
    gross: Decimal
    employer_costs: Decimal
    deductions: Decimal
    net: Decimal
    breakdown: list[BreakdownLine]
    exceptions: list[Issue]
    can_edit: bool


class EventOut(BaseModel):
    action: str
    note: str | None
    by: str | None
    at: datetime


class ReopenRequestOut(BaseModel):
    id: uuid.UUID
    version_before: int
    reason: str
    requested_by: str | None
    requested_at: datetime
    status: str
    decided_by: str | None = None
    decided_at: datetime | None = None
    decision_note: str | None = None
    changed_employees: list[dict] | None = None


class AdjustmentOut(BaseModel):
    id: uuid.UUID
    employee: EmployeeListItem
    source_month: date
    days: Decimal
    amount: Decimal
    cause_type: str
    cause_id: uuid.UUID | None = None
    reason: str
    created_at: datetime
    settled_run_id: uuid.UUID | None = None
    settled_at: datetime | None = None
    settled_by_hand: bool = False
    settled_by_hand_note: str | None = None


class SettleByHandIn(BaseModel):
    note: str | None = Field(default=None, max_length=300)

    clean = field_validator("note")(classmethod(_strip))


class RunDetail(RunSummary):
    lines: list[LineOut]
    not_included: list[EmployeeListItem]  # employed this month but no salary set
    manual_components: list[ComponentOut]
    events: list[EventOut]
    reopen_requests: list[ReopenRequestOut] = []
    waiting_adjustments: list[AdjustmentOut] = []
    settings: dict
    can_edit: bool
    can_submit: bool
    can_verify: bool
    can_approve: bool
    can_pay: bool
    can_return: bool
    can_reopen: bool
    can_decide_reopen: bool = False
    can_download_bank: bool


class LineIn(BaseModel):
    manual: dict[uuid.UUID, Decimal] = Field(default_factory=dict)
    extra_unpaid_days: Decimal = Field(default=Decimal(0), ge=0, le=31)
    on_hold: bool = False
    note: str | None = Field(default=None, max_length=300)

    clean = field_validator("note")(classmethod(_strip))

    @field_validator("extra_unpaid_days")
    @classmethod
    def halves(cls, v):
        if (v * 2) != (v * 2).to_integral_value():
            raise ValueError("Use whole or half days.")
        return v

    @field_validator("manual")
    @classmethod
    def positive(cls, v):
        for amount in v.values():
            if amount < 0:
                raise ValueError("Amounts can’t be negative.")
        return v


class RemoveAutoUnpaidIn(BaseModel):
    days: Decimal | None = Field(default=None, gt=0, le=31)
    reason: str = Field(min_length=3, max_length=300)

    clean_reason = field_validator("reason")(classmethod(_strip))


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)

    clean = field_validator("reason")(classmethod(_strip))


class ReturnRunIn(BaseModel):
    note: str = Field(min_length=3, max_length=500)

    clean = field_validator("note")(classmethod(_strip))


class ReopenDecisionIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)

    clean = field_validator("note")(classmethod(_strip))


class PayRunIn(BaseModel):
    transfer_date: date
    bank_reference: str = Field(min_length=2, max_length=100)

    clean = field_validator("bank_reference")(classmethod(_strip))


class PayrollSettings(BaseModel):
    lop_basis: Literal["calendar", "working"]
    absent_as_unpaid: bool


# ---------------------------------------------------------------- payslips

class PayslipSummary(BaseModel):
    month: date
    version: int
    released_at: datetime
    gross: Decimal
    net: Decimal


class PayslipOut(BaseModel):
    month: date
    version: int
    released_at: datetime
    company: str
    employee: dict
    annual_ctc: Decimal
    monthly_ctc: Decimal
    period_days: Decimal
    employed_days: Decimal
    leave_unpaid_days: Decimal
    extra_unpaid_days: Decimal
    paid_days: Decimal
    gross: Decimal
    employer_costs: Decimal
    deductions: Decimal
    net: Decimal
    breakdown: list[BreakdownLine]
