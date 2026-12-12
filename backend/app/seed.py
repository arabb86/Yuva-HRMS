"""Seed roles, permissions and the first System Admin.

    python -m app.seed

Safe to run repeatedly: it adds missing permissions and resets the built-in
roles to their default permission sets. It creates a System Admin only if none
exists, and prints that account's temporary password once.
"""

import sys
from datetime import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.permissions import PERMISSIONS, ROLES
from app.models import (
    DocumentCategory,
    DocumentType,
    ExitChecklistTemplate,
    OfficeNetwork,
    Permission,
    Role,
    Shift,
    ShiftDay,
    User,
)
from app.schemas.admin import UserCreateIn
from app.services import users as user_service
from app.services.email import deliver


def sync_roles(db: Session) -> None:
    """Brings the permission catalog and the built-in roles up to date. Custom roles keep their own
    permissions (minus any that no longer exist). Roles that were removed from the product (the old
    Manager role, 11 Nov 2026) are taken off everyone and deleted; nobody is left without a role."""
    existing = {p.code: p for p in db.scalars(select(Permission)).all()}
    for code, description in PERMISSIONS.items():
        if code in existing:
            existing[code].description = description
        else:
            existing[code] = Permission(code=code, description=description)
            db.add(existing[code])
    db.flush()
    for code in RETIRED_ROLES:
        role = db.scalar(select(Role).where(Role.code == code))
        if role is None:
            continue
        employee_role = db.scalar(select(Role).where(Role.code == "employee"))
        for user in db.scalars(select(User).where(User.roles.any(Role.id == role.id))).all():
            user.roles = [r for r in user.roles if r.id != role.id] or ([employee_role] if employee_role else [])
            user.token_version += 1
        db.flush()
        db.delete(role)
    for code, spec in ROLES.items():
        role = db.scalar(select(Role).where(Role.code == code))
        if role is None:
            role = Role(code=code, name=spec["name"], description=spec["description"])
            db.add(role)
        role.name = spec["name"]
        role.description = spec["description"]
        role.permissions = [existing[p] for p in sorted(spec["permissions"])]
    db.flush()
    for code, perm in list(existing.items()):
        if code not in PERMISSIONS:
            db.delete(perm)
    db.commit()


RETIRED_ROLES: tuple[str, ...] = ()


# Standard onboarding document types (2 Dec 2026).
DEFAULT_DOCUMENT_TYPES = [
    ("Passport-size photograph", "A recent passport-size photograph.", DocumentCategory.photo, True, False, False),
    ("Aadhaar card", "Front and back copy of your Aadhaar card.", DocumentCategory.id_proof, True, False, False),
    ("PAN card", "A clear copy of your PAN card.", DocumentCategory.id_proof, True, False, False),
    (
        "Address proof (only if different from Aadhaar)",
        "Utility bill, rental agreement or passport page if your current address differs from Aadhaar.",
        DocumentCategory.address_proof,
        False,
        False,
        True,
    ),
    ("10th marks sheet", "Class 10 / SSC marks sheet.", DocumentCategory.education, True, False, False),
    ("12th / Diploma marks sheet", "Class 12 / Intermediate / Diploma marks sheet.", DocumentCategory.education, True, False, False),
    (
        "Graduation degree and marks sheets",
        "Degree certificate and consolidated or semester marks sheets.",
        DocumentCategory.education,
        True,
        False,
        False,
    ),
    (
        "Post-graduation degree and marks sheets",
        "Post-graduation degree and marks sheets, if applicable.",
        DocumentCategory.education,
        False,
        False,
        False,
    ),
    (
        "Previous company offer / appointment letter",
        "Offer or appointment letter from your previous employer.",
        DocumentCategory.experience,
        True,
        True,
        False,
    ),
    (
        "Previous company relieving and experience letter",
        "Relieving and experience letter from your previous employer.",
        DocumentCategory.experience,
        True,
        True,
        False,
    ),
    ("Last 3 months' payslips", "Payslips for the last 3 months from your previous employer.", DocumentCategory.experience, True, True, False),
    (
        "Bank proof (cancelled cheque or passbook)",
        "Cancelled cheque or first page of bank passbook showing account number and IFSC.",
        DocumentCategory.other,
        True,
        False,
        False,
    ),
    ("UAN number", "Universal Account Number (EPFO) card or screenshot, if you have one.", DocumentCategory.other, False, False, False),
    ("Passport", "Copy of passport, if you have one.", DocumentCategory.id_proof, False, False, False),
]


def ensure_document_types(db: Session) -> None:
    if db.scalar(select(DocumentType.id).limit(1)) is not None:
        return
    for i, (name, description, category, is_mandatory, experienced_only, mandatory_when_address_differs) in enumerate(DEFAULT_DOCUMENT_TYPES):
        db.add(
            DocumentType(
                name=name,
                description=description,
                category=category,
                is_mandatory=is_mandatory,
                experienced_only=experienced_only,
                mandatory_when_address_differs=mandatory_when_address_differs,
                position=i,
            )
        )
    db.commit()
    print(f"Added {len(DEFAULT_DOCUMENT_TYPES)} default onboarding document types.")


# Standard exit tasks copied onto every new exit. HR can change, add or switch off items.
DEFAULT_EXIT_CHECKLIST = [
    ("Work handover (manager assigns someone to take the knowledge transfer)", None, "manager", "Handover note"),
    ("Return laptop, charger, company SIM, phone and other assets", None, "hr", None),
    ("Return ID card and access card", None, "hr", None),
    ("Remove system, email and tool access", None, "hr", None),
    ("Exit interview", None, "hr", "Exit interview form"),
    ("Manager sign-off", None, "manager", None),
    ("Accounts and finance clearance (advances, dues)", None, "hr_finance", "No-dues form"),
    ("Final settlement (salary)", None, "hr_finance", None),
]
# The item HR's Home settlement alert follows (12 Dec 2026).
FINAL_SETTLEMENT_TITLE = "Final settlement (salary)"


def ensure_exit_checklist(db: Session) -> None:
    if db.scalar(select(ExitChecklistTemplate.id).limit(1)) is not None:
        return
    for i, (title, description, owner_role, file_required_label) in enumerate(DEFAULT_EXIT_CHECKLIST):
        db.add(ExitChecklistTemplate(
            title=title, description=description, owner_role=owner_role,
            file_required_label=file_required_label, position=i,
            system_key="final_settlement" if title == FINAL_SETTLEMENT_TITLE else None,
        ))
    db.commit()
    print(f"Added {len(DEFAULT_EXIT_CHECKLIST)} default exit checklist items.")


# The office's general shift: Monday to Friday 10:00-19:00, every Saturday 10:00-14:00, Sunday off.
# A full day needs 8 hours in the office (the 9-hour day less a 1-hour break); half of that is a half day.
GENERAL_SHIFT = [(wd, time(10), time(19), 480, 240) for wd in range(5)] + [(5, time(10), time(14), 240, 120)]

# Starting values from the office connection seen on 6 Nov 2026 (ACT Fibernet). Confirm the IPv4 address
# is static before go-live. The IPv6 entry is the office /64 range: devices change the second half often.
DEFAULT_NETWORKS = [
    ("Lakdipul office (IPv4)", "183.83.38.235/32"),
    ("Lakdipul office (IPv6)", "2406:b400:d13:4434::/64"),
]


def ensure_attendance_defaults(db: Session) -> None:
    if db.scalar(select(Shift.id).limit(1)) is None:
        shift = Shift(name="General", is_default=True, grace_minutes=15, early_leave_minutes=15)
        shift.days = [ShiftDay(weekday=wd, start_time=a, end_time=b, full_day_minutes=f, half_day_minutes=h)
                      for wd, a, b, f, h in GENERAL_SHIFT]
        db.add(shift)
        print("Added the General shift (Mon-Fri 10:00-19:00, Sat 10:00-14:00).")
    if db.scalar(select(OfficeNetwork.id).limit(1)) is None:
        for name, cidr in DEFAULT_NETWORKS:
            db.add(OfficeNetwork(name=name, cidr=cidr))
        print("Added the office networks. Confirm the IP address with your internet provider.")
    db.commit()


def ensure_super_admin(db: Session) -> None:
    s = get_settings()
    has_admin = db.scalar(select(User.id).join(User.roles).where(Role.code == "super_admin").limit(1))
    if has_admin:
        print("A System Admin already exists; none created.")
        return
    data = UserCreateIn(full_name=s.seed_superadmin_name, personal_email=s.seed_superadmin_email, roles=["super_admin"])
    user, outgoing, temp = user_service.create_user(db, data, actor=None, meta=None)
    if outgoing is not None:
        deliver(outgoing)
    print("Created the first System Admin.")
    print(f"  Employee ID:        {user.username}")
    print(f"  Temporary password: {temp}")
    print(f"  Expires in:         {s.temp_password_hours} hours. Change it at first sign-in.")
    print("  This password is shown only now; it is also emailed to", s.seed_superadmin_email)


def main() -> int:
    with SessionLocal() as db:
        sync_roles(db)
        print(f"Synced {len(PERMISSIONS)} permissions and {len(ROLES)} roles.")
        ensure_document_types(db)
        ensure_exit_checklist(db)
        ensure_attendance_defaults(db)
        ensure_super_admin(db)
    return 0


if __name__ == "__main__":
    sys.exit(main())
