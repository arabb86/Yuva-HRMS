"""Runtime settings HR can change. Each has a safe default used until someone sets it."""

from sqlalchemy.orm import Session

from app.models import AppSetting, User
from app.services import audit
from app.services.audit import RequestMeta

DEFAULTS: dict[str, dict] = {
    # One reminder, sent this many days from the joining date: negative = before, positive = after.
    "onboarding": {"reminder_offset_days": -2},
    # Director's name, designation and scanned signature image printed on every offer letter (2 Dec 2026).
    "offer_letter": {
        "director_name": "",
        "director_designation": "Director",
        "signature_key": None,
        "signature_content_type": None,
    },
    # "Left early" is recorded but not flagged until HR switches it on (each shift sets the minutes).
    "attendance": {"left_early_enabled": False, "allow_wfh_requests": False, "request_approver": "either"},
    # Leave year: 1 = January to December, 4 = April to March.
    "leave": {"year_start_month": 1},
    # A day is flagged when the hours on its timesheet and the time in the office differ by more than this.
    "timesheets": {"discrepancy_minutes": 60},
    # Unpaid days: "calendar" = monthly pay / days in the month; "working" = / working days in the month.
    # Absences in attendance are unpaid by default (12 Dec 2026); HR can switch that off or remove auto-counted days per person.
    "payroll": {"lop_basis": "calendar", "absent_as_unpaid": True},
    # Who decides HR's own leave, timesheets and attendance requests. None = the System Admins.
    "approvals": {"hr_requests_approver": None},
    # Standard notice period in calendar days (5 Dec 2026).
    # absconding_count_from (12 Dec 2026): absences count for the absconding flag only from this date (attendance
    # go-live), or from the joining date if later, so nobody is flagged for days before they used check-in.
    "offboarding": {"notice_period_days": 60, "absconding_count_from": "2027-01-01"},
}


def get(db: Session, key: str) -> dict:
    row = db.get(AppSetting, key)
    return {**DEFAULTS[key], **(row.value if row else {})}


def put(db: Session, key: str, value: dict, actor: User, meta: RequestMeta) -> dict:
    before = get(db, key)
    row = db.get(AppSetting, key)
    if row is None:
        row = AppSetting(key=key, value=value, updated_by_id=actor.id)
        db.add(row)
    else:
        row.value = value
        row.updated_by_id = actor.id
    audit.record(db, "settings.updated", actor_id=actor.id, meta=meta, entity_type="setting", entity_id=key,
                 details={"key": key, "before": before, "after": {**DEFAULTS[key], **value}})
    db.commit()
    return get(db, key)
