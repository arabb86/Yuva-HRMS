import os

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://postgres@localhost:5432/yuva_hrms_test")

# Safety net (12 Dec 2026): the tests empty the whole database they connect to (DROP SCHEMA public CASCADE).
# Refuse to run unless its name ends in "_test", so a dev or real database is never wiped by accident,
# e.g. by running pytest inside the Docker api container, where DATABASE_URL points at yuva_hrms.
_db_name = os.environ["DATABASE_URL"].rsplit("/", 1)[-1].split("?", 1)[0]
if not _db_name.endswith("_test"):
    raise SystemExit(
        f"\nRefusing to run the tests: they would delete everything in the database '{_db_name}'.\n"
        "Point them at a test database whose name ends in '_test', for example:\n"
        "  DATABASE_URL=postgresql+psycopg://postgres@localhost:5432/yuva_hrms_test pytest -q\n"
    )
os.environ["ENVIRONMENT"] = "test"
os.environ["EMAIL_BACKEND"] = "memory"
os.environ["RUN_SCHEDULER"] = "false"
os.environ["SHAREPOINT_ENABLED"] = "false"
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret-123"
os.environ["LOGIN_MAX_ATTEMPTS"] = "3"
import tempfile  # noqa: E402

os.environ["FILE_STORAGE_DIR"] = tempfile.mkdtemp(prefix="yuva-test-files-")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.db import SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.schemas.admin import UserCreateIn  # noqa: E402
from app.seed import sync_roles  # noqa: E402
from app.services import email as email_service  # noqa: E402
from app.services import users as user_service  # noqa: E402

PASSWORD = "Correct-horse-9battery"


@pytest.fixture(scope="session", autouse=True)
def _schema():
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean():
    with engine.begin() as conn:
        conn.execute(text(
            "TRUNCATE training_step_progress, training_assignments, training_steps, training_programs, "
            "payslips, payroll_run_events, payroll_lines, payroll_runs, employee_salaries, salary_components, "
            "monthly_timesheet_events, monthly_timesheets, timesheet_entries, timesheets, projects, "
            "task_categories, leave_ledger, leave_requests, leave_types, "
            "attendance_requests, attendance_days, holidays, "
            "office_networks, shift_days, shifts, "
            "offer_letter_drafts, letter_texts, "
            "exit_checklist_items, exit_cases, exit_checklist_template, notifications, audit_logs, email_logs, password_reset_tokens, "
            "refresh_tokens, user_roles, users, employees, "
            "emergency_contacts, employee_documents, document_types, app_settings, departments, designations, locations, "
            "role_permissions, roles, permissions RESTART IDENTITY CASCADE; ALTER SEQUENCE employee_number_seq RESTART WITH 1;"
        ))
    with SessionLocal() as db:
        sync_roles(db)
    email_service.OUTBOX.clear()
    yield


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    with TestClient(app, base_url="http://testserver") as c:
        yield c


def make_user(roles: list[str], name: str = "Test Person", email: str | None = None, active_password: bool = True):
    """Create a user. With active_password the account already has a real password (PASSWORD)."""
    with SessionLocal() as db:
        n = len(email_service.OUTBOX)
        data = UserCreateIn(full_name=name, personal_email=email or f"{name.replace(' ', '.').lower()}@example.com",
                            roles=roles)
        user, _, temp = user_service.create_user(db, data, actor=None, meta=None, send_invite=False)
        if active_password:
            user.password_hash = hash_password(PASSWORD)
            user.must_change_password = False
            user.temp_password_expires_at = None
            db.commit()
        del email_service.OUTBOX[n:]
        return user.username, (PASSWORD if active_password else temp), user.id


def login(client: TestClient, employee_id: str, password: str = PASSWORD) -> dict:
    r = client.post("/api/v1/auth/login", json={"employee_id": employee_id, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
