"""Employee: the single source of truth for a person.

Phase 1 holds only identity fields. Phase 2 adds department, designation,
reporting manager, location and employment details.
"""

import enum
from datetime import date

from sqlalchemy import CheckConstraint, Date, Enum, Sequence, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk

# Numbers for Employee IDs (YIS0001, YIS0002, ...). A database sequence means two
# HR users creating employees at the same moment can never get the same number.
employee_number_seq = Sequence("employee_number_seq", start=1)


class OnboardingStatus(str, enum.Enum):
    invited = "invited"
    in_progress = "in_progress"
    submitted = "submitted"
    returned = "returned"
    active = "active"


class EmploymentStatus(str, enum.Enum):
    active = "active"
    exited = "exited"


class Employee(UUIDPk, Timestamps, Base):
    __tablename__ = "employees"
    __table_args__ = (CheckConstraint("employee_code = upper(employee_code)", name="employee_code_upper"),)

    employee_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    personal_email: Mapped[str] = mapped_column(String(254), nullable=False)
    mobile: Mapped[str | None] = mapped_column(String(20))
    date_of_joining: Mapped[date | None] = mapped_column(Date)
    onboarding_status: Mapped[OnboardingStatus] = mapped_column(
        Enum(OnboardingStatus, name="onboarding_status"), nullable=False, default=OnboardingStatus.invited
    )
    employment_status: Mapped[EmploymentStatus] = mapped_column(
        Enum(EmploymentStatus, name="employment_status"), nullable=False, default=EmploymentStatus.active
    )

    user: Mapped["User"] = relationship(back_populates="employee", uselist=False)  # noqa: F821


def format_employee_code(number: int, prefix: str, digits: int) -> str:
    """YIS + zero-padded number. Past 9999 the number simply grows (YIS10000)."""
    return f"{prefix}{number:0{digits}d}"


__all__ = ["Employee", "EmploymentStatus", "OnboardingStatus", "employee_number_seq", "format_employee_code"]
