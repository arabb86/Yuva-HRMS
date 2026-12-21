"""Employee: the single source of truth for a person, and the organisation lists around it."""

import enum
import uuid
from datetime import date, datetime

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
    Sequence,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk

# Numbers for Employee IDs (YIS0001, YIS0002, ...). A database sequence means two
# HR users creating employees at the same moment can never get the same number.
employee_number_seq = Sequence("employee_number_seq", start=1)


class OnboardingStatus(str, enum.Enum):
    invited = "invited"
    in_progress = "in_progress"
    submitted = "submitted"
    offer_released = "offer_released"  # HR verified everything and sent the offer letter (19 Nov 2026)
    offer_signed = "offer_signed"  # the new hire uploaded the signed offer letter; HR approves it to finish
    returned = "returned"
    active = "active"
    cancelled = "cancelled"  # candidate did not join; temporary account closed (2 Dec 2026)


class EmploymentStatus(str, enum.Enum):
    active = "active"
    exited = "exited"


class EmploymentType(str, enum.Enum):
    full_time = "full_time"
    intern = "intern"
    contract = "contract"
    consultant = "consultant"


class Gender(str, enum.Enum):
    female = "female"
    male = "male"
    non_binary = "non_binary"
    prefer_not_to_say = "prefer_not_to_say"


class _OrgItem(UUIDPk, Timestamps):
    """Shared shape of the lists HR manages. Items are deactivated, never deleted."""

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Department(_OrgItem, Base):
    __tablename__ = "departments"
    __table_args__ = (Index("uq_departments_name_ci", text("lower(name)"), unique=True),)


class Designation(_OrgItem, Base):
    __tablename__ = "designations"
    __table_args__ = (Index("uq_designations_name_ci", text("lower(name)"), unique=True),)


class Location(_OrgItem, Base):
    __tablename__ = "locations"
    __table_args__ = (Index("uq_locations_name_ci", text("lower(name)"), unique=True),)

    address: Mapped[str | None] = mapped_column(String(300))


class Employee(UUIDPk, Timestamps, Base):
    __tablename__ = "employees"
    __table_args__ = (
        CheckConstraint("employee_code = upper(employee_code)", name="employee_code_upper"),
        CheckConstraint("reporting_manager_id IS NULL OR reporting_manager_id <> id", name="ck_employees_not_own_manager"),
    )

    # Identity and contact
    employee_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    personal_email: Mapped[str] = mapped_column(String(254), nullable=False)
    work_email: Mapped[str | None] = mapped_column(String(254))
    mobile: Mapped[str | None] = mapped_column(String(20))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[Gender | None] = mapped_column(Enum(Gender, name="gender"))

    # Address
    address_line1: Mapped[str | None] = mapped_column(String(200))
    address_line2: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(12))
    country: Mapped[str | None] = mapped_column(String(80), default="India")

    # Encrypted at rest; only a masked form is ever listed (see app/core/crypto.py).
    pan_encrypted: Mapped[str | None] = mapped_column(Text)

    # Bank details for payroll. The account number is encrypted like PAN.
    bank_account_encrypted: Mapped[str | None] = mapped_column(Text)
    bank_ifsc: Mapped[str | None] = mapped_column(String(11))
    bank_name: Mapped[str | None] = mapped_column(String(120))

    # Employment
    employment_type: Mapped[EmploymentType | None] = mapped_column(Enum(EmploymentType, name="employment_type"))
    date_of_joining: Mapped[date | None] = mapped_column(Date)
    probation_end_date: Mapped[date | None] = mapped_column(Date)
    probation_reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_fresher: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    experience_years: Mapped[int | None] = mapped_column(Integer)
    experience_months: Mapped[int | None] = mapped_column(Integer)
    address_differs_from_aadhaar: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), index=True)
    designation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("designations.id", ondelete="RESTRICT"), index=True)
    location_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("locations.id", ondelete="RESTRICT"), index=True)
    # Working hours (Phase 5). Empty means the default shift.
    shift_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("shifts.id", ondelete="RESTRICT"), index=True)
    # Reporting manager (20 Nov 2026). Must have the Manager role.
    reporting_manager_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id", ondelete="SET NULL", name="fk_employees_reporting_manager"), index=True
    )

    onboarding_status: Mapped[OnboardingStatus] = mapped_column(
        Enum(OnboardingStatus, name="onboarding_status"), nullable=False, default=OnboardingStatus.invited
    )
    employment_status: Mapped[EmploymentStatus] = mapped_column(
        Enum(EmploymentStatus, name="employment_status"), nullable=False, default=EmploymentStatus.active
    )
    not_paid_through_payroll: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Planned or actual last working day, set by offboarding (Phase 4).
    date_of_exit: Mapped[date | None] = mapped_column(Date)

    # Onboarding progress (Phase 3)
    onboarding_note: Mapped[str | None] = mapped_column(Text)  # HR's latest "please fix" comment
    onboarding_submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    onboarding_flagged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    onboarding_reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The offer letter round (19 Nov 2026): the letter HR released and the copy the new hire signed.
    offer_letter_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employee_documents.id", ondelete="SET NULL", name="fk_employees_offer_letter"))
    signed_offer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employee_documents.id", ondelete="SET NULL", name="fk_employees_signed_offer"))
    offer_released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    offer_signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    onboarding_cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    onboarding_cancel_reason: Mapped[str | None] = mapped_column(Text)
    onboarding_docs_warned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    onboarding_docs_purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    previous_employee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id", ondelete="SET NULL", name="fk_employees_previous_employee")
    )

    user: Mapped["User"] = relationship(back_populates="employee", uselist=False)  # noqa: F821
    department: Mapped[Department | None] = relationship(lazy="joined")
    designation: Mapped[Designation | None] = relationship(lazy="joined")
    location: Mapped[Location | None] = relationship(lazy="joined")
    shift: Mapped["Shift | None"] = relationship(lazy="joined")  # noqa: F821
    previous_employee: Mapped["Employee | None"] = relationship(
        remote_side="Employee.id", foreign_keys=[previous_employee_id], lazy="selectin"
    )
    reporting_manager: Mapped["Employee | None"] = relationship(
        "Employee", remote_side="Employee.id", foreign_keys=[reporting_manager_id], lazy="joined"
    )
    direct_reports: Mapped[list["Employee"]] = relationship(
        "Employee", back_populates="reporting_manager", foreign_keys=[reporting_manager_id]
    )
    emergency_contacts: Mapped[list["EmergencyContact"]] = relationship(
        back_populates="employee", cascade="all, delete-orphan", order_by="EmergencyContact.position", lazy="selectin"
    )


class EmergencyContact(UUIDPk, Base):
    __tablename__ = "emergency_contacts"

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    relationship_: Mapped[str] = mapped_column("relationship", String(60), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)

    employee: Mapped[Employee] = relationship(back_populates="emergency_contacts")


class DocumentCategory(str, enum.Enum):
    id_proof = "id_proof"
    address_proof = "address_proof"
    education = "education"
    experience = "experience"
    photo = "photo"
    offer_letter = "offer_letter"
    exit_letter = "exit_letter"  # the relieving and experience letter (19 Nov 2026)
    other = "other"


class DocumentType(UUIDPk, Timestamps, Base):
    """A kind of document collected at onboarding (e.g. PAN card). HR decides which are mandatory."""

    __tablename__ = "document_types"
    __table_args__ = (Index("uq_document_types_name_ci", text("lower(name)"), unique=True),)

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(300))
    category: Mapped[DocumentCategory] = mapped_column(Enum(DocumentCategory, name="document_category"), nullable=False)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    experienced_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mandatory_when_address_differs: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ReviewStatus(str, enum.Enum):
    pending = "pending"
    verified = "verified"
    rejected = "rejected"


class EmployeeDocument(UUIDPk, Base):
    """A file attached to an employee. The bytes live in file storage, never in the database."""

    __tablename__ = "employee_documents"

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    category: Mapped[DocumentCategory] = mapped_column(Enum(DocumentCategory, name="document_category"), nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(300), unique=True, nullable=False)
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Onboarding documents are tied to a type and reviewed by HR. HR's own uploads have no review.
    document_type_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document_types.id", ondelete="RESTRICT"), index=True
    )
    review_status: Mapped[ReviewStatus | None] = mapped_column(Enum(ReviewStatus, name="review_status"))
    review_note: Mapped[str | None] = mapped_column(String(500))
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    document_type: Mapped[DocumentType | None] = relationship(lazy="joined")



class DocumentRequestStatus(str, enum.Enum):
    open = "open"          # waiting for the employee to upload
    uploaded = "uploaded"  # the employee uploaded; waiting for HR to verify or reject
    done = "done"          # HR verified the new file
    cancelled = "cancelled"


class DocumentRequest(UUIDPk, Timestamps, Base):
    """HR asks a current employee for a document: after deleting one, or for one never uploaded (15 Dec 2026)."""

    __tablename__ = "document_requests"
    __table_args__ = (
        Index("uq_document_requests_one_open", "employee_id", text("lower(title)"), unique=True,
              postgresql_where=text("status IN ('open', 'uploaded')")),
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    document_type_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("document_types.id", ondelete="RESTRICT"))
    category: Mapped[DocumentCategory] = mapped_column(Enum(DocumentCategory, name="document_category"), nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)  # HR's latest reason (the rejection note after a reject)
    status: Mapped[DocumentRequestStatus] = mapped_column(
        Enum(DocumentRequestStatus, name="document_request_status"), nullable=False, default=DocumentRequestStatus.open)
    document_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("employee_documents.id", ondelete="SET NULL"))
    requested_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    employee: Mapped["Employee"] = relationship(lazy="joined")

def format_employee_code(number: int, prefix: str, digits: int) -> str:
    """YIS + zero-padded number. Past 9999 the number simply grows (YIS10000)."""
    return f"{prefix}{number:0{digits}d}"


__all__ = [
    "Department",
    "Designation",
    "DocumentCategory",
    "DocumentType",
    "EmergencyContact",
    "Employee",
    "EmployeeDocument",
    "EmploymentStatus",
    "EmploymentType",
    "Gender",
    "Location",
    "OnboardingStatus",
    "ReviewStatus",
    "employee_number_seq",
    "format_employee_code",
]
