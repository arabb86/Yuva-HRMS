import uuid
from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, EmailStr, Field, field_validator

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class UserCreateIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    personal_email: EmailStr
    mobile: str | None = Field(default=None, max_length=20)
    roles: list[str] = Field(min_length=1)

    @field_validator("full_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Enter the full name.")
        return v

    @field_validator("mobile")
    @classmethod
    def _mobile(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        digits = v.replace(" ", "").replace("-", "")
        if not digits.lstrip("+").isdigit() or not 8 <= len(digits.lstrip("+")) <= 15:
            raise ValueError("Enter a valid mobile number.")
        return digits


class UserRolesIn(BaseModel):
    roles: list[str] = Field(min_length=1)


class UserOut(BaseModel):
    id: str
    employee_id: str
    full_name: str
    personal_email: str
    mobile: str | None
    roles: list[str]
    is_active: bool
    is_locked: bool
    must_change_password: bool
    temp_password_expires_at: datetime | None
    last_login_at: datetime | None
    created_at: datetime
    last_invite_status: str | None = None


class RoleOut(BaseModel):
    code: str
    name: str
    description: str
    permissions: list[str]
    built_in: bool = True
    user_count: int = 0


class RoleIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=255)
    permissions: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("name", "description")
    @classmethod
    def _trim(cls, v: str | None) -> str | None:
        return " ".join(v.split()) or None if v is not None else None


class PermissionOut(BaseModel):
    code: str
    description: str


class ApproverOut(BaseModel):
    user_id: str | None  # who was named; None = the System Admins decide
    employee_id: str | None
    full_name: str | None
    is_default: bool
    problem: str | None = None  # e.g. the named person was deactivated


class ApproverIn(BaseModel):
    user_id: str | None = None


class AuditOut(BaseModel):
    id: int
    occurred_at: datetime
    actor_employee_id: str | None
    actor_name: str | None
    action: str
    entity_type: str | None
    entity_id: str | None
    ip: str | None
    details: dict


class AdminSummaryOut(BaseModel):
    total_users: int
    active_users: int
    pending_invites: int
    locked_accounts: int
    deactivated_users: int
    failed_invite_emails: int
    sign_ins_24h: int
    failed_sign_ins_24h: int


class ReviewPerson(BaseModel):
    """One account in the access review. `note` says why it's listed, in plain words."""

    user_id: uuid.UUID
    employee_id: str
    name: str
    roles: list[str]
    note: str | None = None
    at: datetime | None = None


class RoleCount(BaseModel):
    code: str
    name: str
    count: int
    built_in: bool


class FailedSignIns(BaseModel):
    user_id: uuid.UUID
    employee_id: str
    name: str
    count: int
    last_at: datetime
    locked: bool


class AccessReviewOut(BaseModel):
    """Who can get in and with what powers (18 Nov 2026). Access data only: nothing about employees' work or pay."""

    accounts: int  # active accounts, including people who haven't signed in yet
    leavers_active: list[ReviewPerson]
    hr_grants: list[ReviewPerson] = []  # strong powers HR gave during onboarding, not yet looked at (23 Nov 2026)
    powers: list[ReviewPerson]
    roles: list[RoleCount]
    never_signed_in: list[ReviewPerson]
    dormant: list[ReviewPerson]
    dormant_days: int
    failed_by_account: list[FailedSignIns]
    failed_unknown_ids: int
    failed_days: int
