import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models import DocumentCategory, Gender
from app.schemas.employees import (
    PAN_RE,
    DocumentOut,
    EmployeeDetail,
    EmployeeListItem,
    InviteState,
    _account,
    _AddressFields,
    _clean,
    _ifsc,
    _mobile,
)

# ---------------- Document types ----------------


class DocumentTypeIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    category: DocumentCategory = DocumentCategory.other
    is_mandatory: bool = False
    experienced_only: bool = False
    mandatory_when_address_differs: bool = False

    clean = field_validator("name", "description")(classmethod(lambda cls, v: _clean(v)))


class DocumentTypePatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    is_mandatory: bool | None = None
    experienced_only: bool | None = None
    mandatory_when_address_differs: bool | None = None
    is_active: bool | None = None

    clean = field_validator("name", "description")(classmethod(lambda cls, v: _clean(v)))


class DocumentTypeOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    category: DocumentCategory
    is_mandatory: bool
    experienced_only: bool = False
    mandatory_when_address_differs: bool = False
    is_active: bool


# ---------------- Settings ----------------


class OnboardingSettings(BaseModel):
    # Negative = days before the joining date, positive = days after. Limited to a sensible range.
    reminder_offset_days: int = Field(ge=-30, le=60)


class OfferSignatoryOut(BaseModel):
    director_name: str
    director_designation: str
    has_signature: bool


# ---------------- What the new hire fills in ----------------


class OnboardingSelfIn(_AddressFields):
    """Fields a new hire completes. Only the fields sent are changed."""

    mobile: str | None = Field(default=None, max_length=20)
    date_of_birth: date | None = None
    gender: Gender | None = None
    pan: str | None = Field(default=None, max_length=10)
    bank_account_number: str | None = Field(default=None, max_length=24)
    bank_ifsc: str | None = Field(default=None, max_length=11)
    bank_name: str | None = Field(default=None, max_length=120)
    address_differs_from_aadhaar: bool | None = None

    clean_m = field_validator("mobile")(classmethod(lambda cls, v: _mobile(v)))
    clean_b = field_validator("bank_name")(classmethod(lambda cls, v: _clean(v)))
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


# ---------------- Review actions ----------------


class NoteIn(BaseModel):
    note: str = Field(min_length=3, max_length=1000)

    clean = field_validator("note")(classmethod(lambda cls, v: _clean(v)))


class OptionalNoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=1000)

    clean = field_validator("note")(classmethod(lambda cls, v: _clean(v)))


class JoiningDateIn(BaseModel):
    date_of_joining: date
    note: str | None = Field(default=None, max_length=500)

    clean = field_validator("note")(classmethod(lambda cls, v: _clean(v)))


class DocumentReviewIn(BaseModel):
    status: Literal["verified", "rejected"]
    note: str | None = Field(default=None, max_length=500)

    clean = field_validator("note")(classmethod(lambda cls, v: _clean(v)))


# ---------------- Progress ----------------

SectionKey = Literal["personal", "contact", "address", "emergency", "bank", "documents"]


class ChecklistItem(BaseModel):
    key: SectionKey
    label: str
    done: bool
    missing: list[str]


class DocumentRequirement(BaseModel):
    type: DocumentTypeOut
    status: Literal["missing", "pending", "verified", "rejected"]
    documents: list[DocumentOut]


class OfferOut(BaseModel):
    """The offer letter round (19 Nov 2026). Both files are employee documents; download them by id."""

    letter_id: uuid.UUID
    released_at: datetime | None
    signed_id: uuid.UUID | None
    signed_at: datetime | None
    signed_filename: str | None


class RolesIn(BaseModel):
    roles: list[str]


class RoleChoice(BaseModel):
    code: str
    name: str
    description: str | None = None


class OnboardingView(BaseModel):
    status: str
    editable: bool
    note: str | None
    submitted_at: datetime | None
    completed_at: datetime | None
    flagged_at: datetime | None
    cancelled_at: datetime | None = None
    cancel_reason: str | None = None
    reminder_sent_at: datetime | None
    reminder_due_on: date | None
    checklist: list[ChecklistItem]
    requirements: list[DocumentRequirement]
    progress_done: int
    progress_total: int
    can_submit: bool
    submit_blockers: list[str]
    can_activate: bool
    activate_blockers: list[str]
    new_hire: bool
    offer: OfferOut | None
    can_release_offer: bool
    release_blockers: list[str]
    can_upload_signed: bool
    employee: EmployeeDetail
    # The new hire's roles; HR can change them until onboarding is complete (23 Nov 2026). Shown to HR only.
    roles: list[RoleChoice] = []
    can_change_roles: bool = False
    # Where their sign-in invite stands (5 Dec 2026). Shown to HR only.
    invite: InviteState | None = None


class OnboardingListItem(EmployeeListItem):
    onboarding_status: str
    progress_done: int
    progress_total: int
    submitted_at: datetime | None
    reminder_sent_at: datetime | None
    pending_documents: int
    overdue: bool


class OnboardingSummary(BaseModel):
    invited: int
    in_progress: int
    submitted: int
    offer_released: int
    offer_signed: int
    returned: int
    overdue: int
    cancelled: int = 0
