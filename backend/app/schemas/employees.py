import re
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models import DocumentCategory, EmploymentStatus, EmploymentType, Gender

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


def _account(v: str | None) -> str | None:
    if v is None or not v.strip():
        return None
    v = v.replace(" ", "").replace("-", "")
    if not v.isdigit() or not 9 <= len(v) <= 18:
        raise ValueError("Enter the account number: 9 to 18 digits.")
    return v


def _ifsc(v: str | None) -> str | None:
    if v is None or not v.strip():
        return None
    v = v.strip().upper()
    if not IFSC_RE.match(v):
        raise ValueError("Enter a valid IFSC, e.g. HDFC0001234.")
    return v


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = " ".join(v.split())
    return v or None


def _mobile(v: str | None) -> str | None:
    v = _clean(v)
    if v is None:
        return None
    digits = v.replace(" ", "").replace("-", "")
    if digits.startswith("+91"):
        digits = digits[3:]
    elif digits.startswith("0"):
        digits = digits[1:]
    if not (digits.isdigit() and len(digits) == 10 and digits[0] in "6789"):
        raise ValueError("Enter a valid 10-digit mobile number starting with 6, 7, 8 or 9.")
    return digits


def _required_mobile(v: str | None) -> str:
    v = _mobile(v)
    if v is None:
        raise ValueError("Enter the mobile number.")
    return v


# ---------------- Organisation lists ----------------

class OrgItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    address: str | None = Field(default=None, max_length=300)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = _clean(v) or ""
        if not v:
            raise ValueError("Enter a name.")
        return v

    clean_addr = field_validator("address")(classmethod(lambda cls, v: _clean(v)))


class OrgItemPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    address: str | None = Field(default=None, max_length=300)
    is_active: bool | None = None

    clean_name = field_validator("name", "address")(classmethod(lambda cls, v: _clean(v)))


class OrgItemOut(BaseModel):
    id: uuid.UUID
    name: str
    is_active: bool
    address: str | None = None
    employee_count: int


# ---------------- References ----------------

class Ref(BaseModel):
    id: uuid.UUID
    name: str


class PersonRef(BaseModel):
    id: uuid.UUID
    employee_id: str
    full_name: str
    designation: str | None = None


# ---------------- Emergency contacts ----------------

class EmergencyContactIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    relationship: str = Field(min_length=2, max_length=60)
    phone: str = Field(min_length=6, max_length=20)

    clean_n = field_validator("name", "relationship")(classmethod(lambda cls, v: _clean(v)))
    clean_p = field_validator("phone")(classmethod(lambda cls, v: _mobile(v)))


class EmergencyContactsIn(BaseModel):
    contacts: list[EmergencyContactIn] = Field(max_length=3)


class EmergencyContactOut(BaseModel):
    name: str
    relationship: str
    phone: str


# ---------------- Employees ----------------

class EmployeeListItem(BaseModel):
    id: uuid.UUID
    employee_id: str
    full_name: str
    # Only for HR and the person themselves; empty everywhere else, e.g. for a manager (25 Nov 2026).
    personal_email: str | None = None
    work_email: str | None
    mobile: str | None
    designation: Ref | None
    department: Ref | None
    location: Ref | None
    employment_type: EmploymentType | None
    date_of_joining: date | None
    employment_status: EmploymentStatus
    date_of_exit: date | None = None
    reporting_manager: PersonRef | None = None


class Address(BaseModel):
    address_line1: str | None = None
    address_line2: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str | None = None


class Viewer(BaseModel):
    """What the person viewing this profile may do. The server enforces each of these anyway."""

    relation: Literal["hr", "self", "manager"]
    can_edit_employment: bool
    can_edit_personal: bool
    can_edit_contact: bool
    can_edit_emergency: bool
    can_reveal_pan: bool
    can_view_documents: bool
    can_manage_documents: bool
    can_view_history: bool
    can_reveal_bank: bool = False
    can_manage_onboarding: bool = False


class ShiftRef(BaseModel):
    id: uuid.UUID
    name: str


class InviteState(BaseModel):
    """Where someone's sign-in invite stands. Shown to HR (onboarding.manage) only (5 Dec 2026)."""

    signed_in: bool
    is_active: bool
    last_invite_at: datetime | None = None
    last_invite_status: Literal["queued", "sent", "failed"] | None = None
    expires_at: datetime | None = None
    expired: bool = False
    can_remind: bool = False


class PreviousEmploymentOut(BaseModel):
    id: uuid.UUID
    employee_id: str
    full_name: str
    date_of_joining: date | None
    date_of_exit: date | None


class FormerEmployeeOut(BaseModel):
    id: uuid.UUID
    employee_id: str
    full_name: str
    personal_email: str
    mobile: str | None
    date_of_joining: date | None
    date_of_exit: date | None
    exit_type: str | None
    eligible: bool
    ineligible_reason: str | None


class EmployeeDetail(EmployeeListItem):
    onboarding_status: str
    probation_end_date: date | None = None
    is_fresher: bool = False
    experience_years: int | None = None
    experience_months: int | None = None
    address_differs_from_aadhaar: bool = False
    shift: ShiftRef | None = None  # empty = the default shift
    has_login: bool
    # Present only for HR and the employee themselves:
    date_of_birth: date | None = None
    gender: Gender | None = None
    address: Address | None = None
    pan_masked: str | None = None
    bank_account_masked: str | None = None
    bank_ifsc: str | None = None
    bank_name: str | None = None
    emergency_contacts: list[EmergencyContactOut] | None = None
    invite: InviteState | None = None  # HR only
    previous_employee: PreviousEmploymentOut | None = None
    viewer: Viewer


class _AddressFields(BaseModel):
    address_line1: str | None = Field(default=None, max_length=200)
    address_line2: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=12)
    country: str | None = Field(default=None, max_length=80)

    clean_addr = field_validator("address_line1", "address_line2", "city", "state", "postal_code", "country")(
        classmethod(lambda cls, v: _clean(v))
    )

    @field_validator("postal_code")
    @classmethod
    def _pin_format(cls, v: str | None) -> str | None:
        return v.replace(" ", "") if v else v


class EmployeeCreateIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    personal_email: EmailStr
    work_email: EmailStr | None = None
    mobile: str = Field(max_length=20)  # required when adding someone (YUVA, 12 Nov 2026)
    date_of_joining: date
    employment_type: EmploymentType
    department_id: uuid.UUID | None = None
    designation_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    reporting_manager_id: uuid.UUID | None = None
    is_fresher: bool = False
    experience_years: int | None = Field(default=None, ge=0, le=50)
    experience_months: int | None = Field(default=None, ge=0, le=11)
    # Someone who already works here is added as active; a new hire goes through onboarding.
    skip_onboarding: bool = False
    # Roles HR gives at the start (23 Nov 2026). Any role except the System Admin's; Employee if left out.
    roles: list[str] = Field(default_factory=lambda: ["employee"])
    previous_employee_id: uuid.UUID | None = None

    clean_n = field_validator("full_name")(classmethod(lambda cls, v: _clean(v)))
    clean_m = field_validator("mobile")(classmethod(lambda cls, v: _required_mobile(v)))


class EmployeeUpdateIn(_AddressFields):
    """HR edit. Only the fields sent are changed; send null to clear an optional field."""

    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    personal_email: EmailStr | None = None
    work_email: EmailStr | None = None
    mobile: str | None = Field(default=None, max_length=20)
    date_of_birth: date | None = None
    gender: Gender | None = None
    pan: str | None = Field(default=None, max_length=10)
    employment_type: EmploymentType | None = None
    date_of_joining: date | None = None
    department_id: uuid.UUID | None = None
    designation_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    shift_id: uuid.UUID | None = None
    reporting_manager_id: uuid.UUID | None = None
    is_fresher: bool | None = None
    experience_years: int | None = Field(default=None, ge=0, le=50)
    experience_months: int | None = Field(default=None, ge=0, le=11)
    address_differs_from_aadhaar: bool | None = None
    bank_account_number: str | None = Field(default=None, max_length=24)
    bank_ifsc: str | None = Field(default=None, max_length=11)
    bank_name: str | None = Field(default=None, max_length=120)

    clean_n = field_validator("full_name", "bank_name")(classmethod(lambda cls, v: _clean(v)))
    clean_m = field_validator("mobile")(classmethod(lambda cls, v: _mobile(v)))
    clean_acct = field_validator("bank_account_number")(classmethod(lambda cls, v: _account(v)))
    clean_ifsc = field_validator("bank_ifsc")(classmethod(lambda cls, v: _ifsc(v)))

    @field_validator("pan")
    @classmethod
    def _pan(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip().upper()
        if not PAN_RE.match(v):
            raise ValueError("Enter a valid PAN, e.g. ABCDE1234F.")
        return v

    @field_validator("date_of_birth")
    @classmethod
    def _dob(cls, v: date | None) -> date | None:
        if v and v >= date.today():
            raise ValueError("Date of birth must be in the past.")
        return v



class SelfUpdateIn(_AddressFields):
    """What employees may change themselves."""

    mobile: str | None = Field(default=None, max_length=20)

    clean_m = field_validator("mobile")(classmethod(lambda cls, v: _mobile(v)))


# ---------------- Documents and history ----------------

class DocumentOut(BaseModel):
    id: uuid.UUID
    category: DocumentCategory
    title: str
    original_filename: str
    content_type: str
    size_bytes: int
    uploaded_at: datetime
    uploaded_by: str | None
    document_type: Ref | None = None
    review_status: str | None = None
    review_note: str | None = None
    reviewed_at: datetime | None = None
    system_letter: bool = False  # offer letter, signed offer, relieving letter: never deleted (15 Dec 2026)
    request_id: uuid.UUID | None = None  # set while this is an employee's new upload waiting for HR


class DeleteDocumentIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)

    clean = field_validator("reason")(classmethod(lambda cls, v: _clean(v)))


class RequestDocumentIn(BaseModel):
    document_type_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=500)

    clean = field_validator("reason")(classmethod(lambda cls, v: _clean(v)))


class ReviewUploadIn(BaseModel):
    status: Literal["verified", "rejected"]
    note: str | None = Field(default=None, max_length=500)

    clean = field_validator("note")(classmethod(lambda cls, v: _clean(v)))


class DocumentRequestOut(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    employee_code: str
    full_name: str
    title: str
    category: DocumentCategory
    reason: str
    status: Literal["open", "uploaded"]
    requested_at: datetime
    uploaded_at: datetime | None = None
    document_id: uuid.UUID | None = None


class ChangeOut(BaseModel):
    field: str
    before: str | None
    after: str | None


class HistoryItem(BaseModel):
    id: int
    occurred_at: datetime
    action: str
    actor_employee_id: str | None
    actor_name: str | None
    changes: list[ChangeOut]
    note: str | None = None
