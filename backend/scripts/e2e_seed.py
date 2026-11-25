"""Test accounts for the browser tests (frontend/e2e), 25 Nov 2026.

Run it against a development database only, never production:

    docker compose exec -T api python -m scripts.e2e_seed

It prints one line of JSON with the accounts the tests sign in with. Safe to run again: the HR account is reused
(password reset, unlocked), and each run adds a fresh employee and a fresh new hire, so tests never trip over data
left by an earlier run. Everything it creates is named "E2E …" so it's easy to spot.
"""

import json
import secrets
import sys
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import Employee, LeaveType, OnboardingStatus, Project, TaskCategory, User
from app.schemas.admin import UserCreateIn
from app.schemas.employees import EmployeeCreateIn
from app.schemas.leave import AdjustIn, LeaveTypeIn
from app.services import employees as employee_service
from app.services import leave as leave_service
from app.services import users as user_service

PASSWORD = "E2e-Test-Password-25"
HR_EMAIL = "e2e.hr@example.com"


def _ready(user: User) -> None:
    """A known password, no forced change, not locked."""
    user.password_hash = hash_password(PASSWORD)
    user.must_change_password = False
    user.temp_password_expires_at = None
    user.failed_login_count = 0
    user.locked_until = None
    user.is_active = True


def main() -> None:
    if get_settings().is_production:
        sys.exit("Refusing to run: this creates test accounts and must never touch production.")
    run = secrets.token_hex(2).upper()
    today = date.today()
    with SessionLocal() as db:
        # HR Admin, reused across runs.
        hr = db.scalar(select(User).join(Employee).where(Employee.personal_email == HR_EMAIL))
        if hr is None:
            hr, _, _ = user_service.create_user(
                db, UserCreateIn(full_name="E2E HR Admin", personal_email=HR_EMAIL, mobile="9000000001", roles=["hr_admin"]),
                None, None, send_invite=False)
        _ready(hr)
        db.commit()

        # A leave type with a balance HR grants by hand, and a project and category to log time against.
        lt = db.scalar(select(LeaveType).where(LeaveType.name == "E2E Leave"))
        if lt is None:
            leave_service.create_type(db, LeaveTypeIn(name="E2E Leave", credit_method="none"), hr, None)
            lt = db.scalar(select(LeaveType).where(LeaveType.name == "E2E Leave"))
        for model, name in ((Project, "E2E Project"), (TaskCategory, "E2E Work")):
            if db.scalar(select(model).where(model.name == name)) is None:
                db.add(model(name=name, is_active=True))
        db.commit()

        # An employee who already works here (no onboarding), with 10 days of E2E Leave.
        emp, _ = employee_service.create_employee(db, EmployeeCreateIn(
            full_name=f"E2E Employee {run}", personal_email=f"e2e.employee.{run.lower()}@example.com", mobile="9000000002",
            date_of_joining=today - timedelta(days=90), employment_type="full_time", skip_onboarding=True), hr, None)
        leave_service.adjust(db, hr, emp, AdjustIn(leave_type_id=lt.id, days=Decimal(10), note="E2E test balance"), None)
        _ready(emp.user)

        # A new hire who has signed in once and is filling in onboarding.
        hire, _ = employee_service.create_employee(db, EmployeeCreateIn(
            full_name=f"E2E Hire {run}", personal_email=f"e2e.hire.{run.lower()}@example.com", mobile="9000000003",
            date_of_joining=today + timedelta(days=14), employment_type="full_time"), hr, None)
        _ready(hire.user)
        hire.onboarding_status = OnboardingStatus.in_progress
        db.commit()

        print(json.dumps({
            "password": PASSWORD,
            "hr": {"id": hr.username, "name": hr.employee.full_name},
            "employee": {"id": emp.employee_code, "name": emp.full_name},
            "hire": {"id": hire.employee_code, "name": hire.full_name},
            "leave_type": lt.name, "project": "E2E Project", "category": "E2E Work",
        }))


if __name__ == "__main__":
    main()
