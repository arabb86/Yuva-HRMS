"""Timesheets: a daily record of work against HR's projects and task categories, reviewed by HR.

Flow (standard): draft → submitted (locked) → approved (final) or rejected (with a comment; the
employee fixes it and sends it again). The employee can recall a submitted day before it's decided.
HR can reopen an approved day with a reason. Every step is in the audit log and shown as history.

Approver: HR (timesheets.manage). HR's own days go to the person the System Admin names (see
services/approvals.py). Nobody decides their own.

Attendance comparison: a saved day is flagged when its hours and the time in the office differ by
more than the HR threshold (default 60 minutes), or when time is logged on a day with no check-in or a
day of leave. Flags inform the reviewer; they never block anything.
"""

import io
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import csv_safe
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.core.permissions import APPROVE_HR
from app.models import (
    AuditLog,
    Employee,
    EmploymentStatus,
    Project,
    TaskCategory,
    Timesheet,
    TimesheetEntry,
    TimesheetStatus,
    User,
)
from app.schemas.timesheets import (
    Attendance,
    CategoryIn,
    CategoryOut,
    CategoryPatch,
    DayRow,
    EntryOut,
    Flag,
    HistoryItem,
    MonthOut,
    OptionsOut,
    PersonHours,
    ProjectHours,
    ProjectIn,
    ProjectOut,
    ProjectPatch,
    ReportOut,
    SaveIn,
    TimesheetOut,
)
from app.services import approvals, audit
from app.services import attendance as att
from app.services import employees as emp_service
from app.services import notifications as notif
from app.services import settings as settings_service
from app.services.audit import RequestMeta
from app.services.staff import staff

EDIT_DAYS_BACK = 30  # how far back someone can fill in a missed day
EDITABLE = (TimesheetStatus.draft, TimesheetStatus.rejected)
SENT = (TimesheetStatus.submitted, TimesheetStatus.approved)
HISTORY_LABELS = {
    "timesheet.submitted": "Sent for approval",
    "timesheet.resubmitted": "Sent again",
    "timesheet.recalled": "Recalled to edit",
    "timesheet.approved": "Approved",
    "timesheet.rejected": "Sent back",
    "timesheet.reopened": "Reopened by HR",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def hm(minutes: int) -> str:
    h, m = divmod(abs(minutes), 60)
    return f"{h}h {m}m" if h and m else (f"{h}h" if h else f"{m}m")


def threshold(db: Session) -> int:
    return int(settings_service.get(db, "timesheets")["discrepancy_minutes"])


# ---------------------------------------------------------------- projects and categories

def _project_out(p: Project) -> ProjectOut:
    return ProjectOut(id=p.id, name=p.name, client=p.client, description=p.description, is_active=p.is_active)


def _category_out(c: TaskCategory) -> CategoryOut:
    return CategoryOut(id=c.id, name=c.name, is_active=c.is_active)


def list_projects(db: Session) -> list[ProjectOut]:
    return [_project_out(p) for p in db.scalars(select(Project).order_by(Project.is_active.desc(), Project.name)).all()]


def list_categories(db: Session) -> list[CategoryOut]:
    return [_category_out(c) for c in db.scalars(select(TaskCategory).order_by(TaskCategory.is_active.desc(), TaskCategory.name)).all()]


def options(db: Session) -> OptionsOut:
    return OptionsOut(
        projects=[_project_out(p) for p in db.scalars(select(Project).where(Project.is_active.is_(True)).order_by(Project.name)).all()],
        categories=[_category_out(c) for c in db.scalars(select(TaskCategory).where(TaskCategory.is_active.is_(True))
                                                         .order_by(TaskCategory.name)).all()],
    )


def _unique(db: Session, model, name: str, exclude: uuid.UUID | None = None) -> None:
    q = select(model.id).where(func.lower(model.name) == name.lower())
    if exclude:
        q = q.where(model.id != exclude)
    if db.scalar(q):
        raise conflict("name_taken", "That name is already used.", {"name": "Already used."})


def save_project(db: Session, data: ProjectIn | ProjectPatch, actor: User, meta: RequestMeta,
                 project_id: uuid.UUID | None = None) -> ProjectOut:
    p = db.get(Project, project_id) if project_id else Project()
    if project_id and p is None:
        raise not_found("Project not found.")
    _unique(db, Project, data.name, project_id)
    before = None if not project_id else {"name": p.name, "client": p.client, "is_active": p.is_active}
    p.name, p.client, p.description = data.name, data.client, data.description
    if isinstance(data, ProjectPatch):
        p.is_active = data.is_active
    db.add(p)
    db.flush()
    audit.record(db, "timesheet.project.updated" if project_id else "timesheet.project.created", actor_id=actor.id, meta=meta,
                 entity_type="project", entity_id=p.id, details={"name": p.name, "before": before})
    db.commit()
    return _project_out(p)


def save_category(db: Session, data: CategoryIn | CategoryPatch, actor: User, meta: RequestMeta,
                  category_id: uuid.UUID | None = None) -> CategoryOut:
    c = db.get(TaskCategory, category_id) if category_id else TaskCategory()
    if category_id and c is None:
        raise not_found("Category not found.")
    _unique(db, TaskCategory, data.name, category_id)
    c.name = data.name
    if isinstance(data, CategoryPatch):
        c.is_active = data.is_active
    db.add(c)
    db.flush()
    audit.record(db, "timesheet.category.updated" if category_id else "timesheet.category.created", actor_id=actor.id, meta=meta,
                 entity_type="task_category", entity_id=c.id, details={"name": c.name, "is_active": c.is_active})
    db.commit()
    return _category_out(c)


# ---------------------------------------------------------------- comparing with attendance

def _attendance(day) -> Attendance:
    minutes = day.worked_minutes if day.check_in and day.check_out else None
    return Attendance(status=day.status, day_type=day.day_type, minutes=minutes,
                      leave=day.leave, remote=day.remote)


def flag_for(logged: int, a: Attendance, limit: int) -> Flag | None:
    if logged <= 0:
        return None
    if a.status == "on_leave":
        return Flag(kind="on_leave", message=f"{hm(logged)} logged on a day of leave ({a.leave}).")
    if a.remote:
        return None  # an approved remote day: there's no office time to compare with
    if a.minutes is None:
        if a.status in ("working", "missing_checkout"):
            return None if a.status == "working" else Flag(kind="no_attendance", message="No check-out that day, so the hours can’t be compared.")
        return Flag(kind="no_attendance", message=f"{hm(logged)} logged but no check-in that day.")
    diff = logged - a.minutes
    if abs(diff) <= limit:
        return None
    if diff > 0:
        return Flag(kind="more_than_office", message=f"{hm(diff)} more than the time in the office ({hm(a.minutes)}).")
    return Flag(kind="less_than_office", message=f"{hm(-diff)} less than the time in the office ({hm(a.minutes)}).")


# ---------------------------------------------------------------- who may do what

MANAGE = "timesheets.manage"


def relation(db: Session, viewer: User, emp: Employee) -> str | None:
    perms = viewer.permission_codes
    if viewer.employee_id == emp.id:
        return "self"
    if MANAGE in perms:
        return "hr"
    if APPROVE_HR in perms and approvals.goes_to_named(db, emp, MANAGE):
        return "approver"
    if "team.read" in perms and emp.reporting_manager_id == viewer.employee_id:
        return "manager"
    return None


def can_review(db: Session, viewer: User, ts: Timesheet) -> bool:
    if ts.status not in (TimesheetStatus.submitted, TimesheetStatus.manager_approved):
        return False
    return approvals.can_decide(db, viewer, ts.employee, MANAGE, status=ts.status.value)


def _in_window(emp: Employee, d: date) -> bool:
    today = att.org_today()
    return today - timedelta(days=EDIT_DAYS_BACK) <= d <= today and att._employed(emp, d)


# ---------------------------------------------------------------- building the output

def _names(db: Session, user_ids: set) -> dict:
    ids = {i for i in user_ids if i}
    if not ids:
        return {}
    return dict(db.execute(select(User.id, Employee.full_name).join(Employee, Employee.id == User.employee_id)
                           .where(User.id.in_(ids))).all())


def _history(db: Session, ts_id: uuid.UUID) -> list[HistoryItem]:
    logs = db.scalars(select(AuditLog).where(AuditLog.entity_type == "timesheet", AuditLog.entity_id == str(ts_id),
                                             AuditLog.action.in_(list(HISTORY_LABELS))).order_by(AuditLog.occurred_at)).all()
    names = _names(db, {log.actor_user_id for log in logs})
    return [HistoryItem(action=HISTORY_LABELS[log.action], by=names.get(log.actor_user_id), note=(log.details or {}).get("note"),
                        at=log.occurred_at) for log in logs]


def _out(db: Session, viewer: User, emp: Employee, d: date, ts: Timesheet | None, day, limit: int, rel: str,
         with_history: bool = True) -> TimesheetOut:
    a = _attendance(day)
    total = ts.total_minutes if ts else 0
    status = ts.status if ts else None
    names = _names(db, {ts.reviewed_by_id, ts.manager_id} if ts else set())
    editable = rel == "self" and _in_window(emp, d) and (status is None or status in EDITABLE)
    return TimesheetOut(
        id=ts.id if ts else None, work_date=d, employee=emp_service.to_list_item(emp), status=status, total_minutes=total,
        entries=[EntryOut(id=e.id, project=_project_out(e.project) if e.project else None, category=_category_out(e.category),
                          minutes=e.minutes, description=e.description) for e in (ts.entries if ts else [])],
        submitted_at=ts.submitted_at if ts else None, times_submitted=ts.times_submitted if ts else 0,
        reviewed_by=names.get(ts.reviewed_by_id) if ts else None, reviewed_at=ts.reviewed_at if ts else None,
        review_note=ts.review_note if ts else None,
        manager_id=ts.manager_id if ts else None, manager_name=names.get(ts.manager_id) if ts else None,
        manager_action_at=ts.manager_action_at if ts else None, manager_note=ts.manager_note if ts else None,
        attendance=a, flag=flag_for(total, a, limit) if ts else None,
        history=_history(db, ts.id) if ts and with_history else [],
        can_edit=editable, can_submit=editable and bool(ts and ts.entries),
        can_recall=rel == "self" and status == TimesheetStatus.submitted,
        can_review=bool(ts) and can_review(db, viewer, ts),
        can_reopen=rel == "hr" and status == TimesheetStatus.approved and viewer.employee_id != emp.id,
    )


def _get(db: Session, emp_id: uuid.UUID, d: date) -> Timesheet | None:
    return db.scalar(select(Timesheet).where(Timesheet.employee_id == emp_id, Timesheet.work_date == d))


def day_view(db: Session, viewer: User, emp: Employee, rel: str, d: date) -> TimesheetOut:
    ctx = att.load_context(db, [emp.id], d, d)
    return _out(db, viewer, emp, d, _get(db, emp.id, d), att.build_day(emp, d, ctx), threshold(db), rel)


def view_by_id(db: Session, viewer: User, ts_id: uuid.UUID) -> tuple[Timesheet, str]:
    ts = db.get(Timesheet, ts_id)
    rel = relation(db, viewer, ts.employee) if ts else None
    if ts is None or rel is None:
        raise not_found("Timesheet not found.")
    return ts, rel


def outs(db: Session, viewer: User, rows: list[Timesheet]) -> list[TimesheetOut]:
    """Many timesheets at once, loading attendance once for everyone involved."""
    if not rows:
        return []
    start, end = min(r.work_date for r in rows), max(r.work_date for r in rows)
    ctx = att.load_context(db, list({r.employee_id for r in rows}), start, end)
    limit = threshold(db)
    return [_out(db, viewer, r.employee, r.work_date, r, att.build_day(r.employee, r.work_date, ctx), limit,
                 relation(db, viewer, r.employee) or "hr", with_history=False) for r in rows]


# ---------------------------------------------------------------- the employee

def save(db: Session, user: User, d: date, data: SaveIn, meta: RequestMeta) -> None:
    from app.services import monthly_timesheets as mts

    if d >= mts.SWITCHOVER_DATE:
        mts.save_activities(db, user, d, data, meta)
        return
    emp = user.employee
    if not _in_window(emp, d):
        raise bad_request("outside_window", f"You can fill in today and up to {EDIT_DAYS_BACK} days back, from your joining date.",
                          {"work_date": "Outside the days you can fill in."})
    ts = _get(db, emp.id, d)
    if ts is not None and ts.status not in EDITABLE:
        raise conflict("locked", "This day has been sent. Recall it to make changes." if ts.status == TimesheetStatus.submitted
                       else "This day is approved. Ask HR to reopen it if it needs changing.")
    total = sum(e.minutes for e in data.entries)
    if total > 24 * 60:
        raise bad_request("too_many_hours", "A day can't have more than 24 hours.", {"entries": "A day can't have more than 24 hours."})
    projects = {p.id: p for p in db.scalars(select(Project).where(Project.id.in_([e.project_id for e in data.entries if e.project_id]))).all()}
    cats = {c.id: c for c in db.scalars(select(TaskCategory).where(TaskCategory.id.in_([e.category_id for e in data.entries]))).all()}
    for i, e in enumerate(data.entries):
        if e.category_id not in cats or not cats[e.category_id].is_active:
            raise bad_request("invalid_category", "Choose an active task category.", {f"entries.{i}.category_id": "Not available."})
        if e.project_id and (e.project_id not in projects or not projects[e.project_id].is_active):
            raise bad_request("invalid_project", "Choose an active project.", {f"entries.{i}.project_id": "Not available."})
    if ts is None:
        if not data.entries:
            return
        ts = Timesheet(employee_id=emp.id, work_date=d)
        db.add(ts)
    ts.entries.clear()
    db.flush()
    ts.entries.extend(TimesheetEntry(position=i, project_id=e.project_id, category_id=e.category_id, minutes=e.minutes,
                                     description=e.description) for i, e in enumerate(data.entries))
    ts.total_minutes = total
    db.commit()


def submit(db: Session, user: User, d: date, meta: RequestMeta) -> None:
    from app.services import monthly_timesheets as mts

    if d >= mts.SWITCHOVER_DATE:
        raise bad_request("monthly_only", "From January 2027, timesheets are submitted monthly.")
    emp = user.employee
    ts = _get(db, emp.id, d)
    if ts is None or not ts.entries:
        raise bad_request("empty", "Add at least one entry before sending.")
    if ts.status not in EDITABLE:
        raise conflict("locked", "This day has already been sent.")
    if not _in_window(emp, d):
        raise bad_request("outside_window", "This day can’t be sent any more. Ask HR.")
    again = ts.times_submitted > 0
    ts.status = TimesheetStatus.submitted
    ts.submitted_at = _now()
    ts.times_submitted += 1
    audit.record(db, "timesheet.resubmitted" if again else "timesheet.submitted", actor_id=user.id, meta=meta,
                 entity_type="timesheet", entity_id=ts.id,
                 details={"employee_id": emp.employee_code, "date": d.isoformat(), "minutes": ts.total_minutes})
    db.commit()


def recall(db: Session, user: User, d: date, meta: RequestMeta) -> None:
    from app.services import monthly_timesheets as mts

    if d >= mts.SWITCHOVER_DATE:
        raise bad_request("monthly_only", "From January 2027, timesheets are submitted monthly.")
    ts = _get(db, user.employee_id, d)
    if ts is None or ts.status != TimesheetStatus.submitted:
        raise conflict("not_submitted", "Only a day waiting for approval can be recalled.")
    ts.status = TimesheetStatus.draft
    audit.record(db, "timesheet.recalled", actor_id=user.id, meta=meta, entity_type="timesheet", entity_id=ts.id,
                 details={"employee_id": user.employee.employee_code, "date": d.isoformat()})
    db.commit()


# ---------------------------------------------------------------- reviewing

def _decide(db: Session, viewer: User, ts: Timesheet, approve: bool, note: str | None, meta: RequestMeta) -> None:
    from app.services import monthly_timesheets as mts

    if ts.work_date >= mts.SWITCHOVER_DATE:
        raise bad_request("monthly_only", "From January 2027, timesheets are approved monthly.")
    if not can_review(db, viewer, ts):
        if ts.status not in (TimesheetStatus.submitted, TimesheetStatus.manager_approved):
            raise conflict("already_decided", "This day has already been dealt with, or was recalled.")
        raise forbidden("cannot_review", "You can’t review this timesheet.")
    if not approve and not note:
        raise bad_request("note_required", "Say what needs fixing.", {"note": "Add a short comment."})

    is_manager_step = (
        ts.employee.reporting_manager_id
        and viewer.employee_id == ts.employee.reporting_manager_id
        and ts.status == TimesheetStatus.submitted
    )

    day_str = notif.short_date(ts.work_date)
    ts_link = f"/me/timesheets?date={ts.work_date.isoformat()}"

    if is_manager_step:
        ts.manager_id = viewer.id
        ts.manager_action_at = _now()
        ts.manager_note = note
        if approve:
            ts.status = TimesheetStatus.manager_approved
            audit.record(db, "timesheet.manager_approved", actor_id=viewer.id, meta=meta,
                         entity_type="timesheet", entity_id=ts.id,
                         details={"employee_id": ts.employee.employee_code, "date": ts.work_date.isoformat(), "note": note})
            notif.notify(
                db,
                notif.active_user_id(ts.employee),
                "timesheet_manager_approved",
                "timesheets",
                f"Your timesheet for {day_str} was approved by your manager and sent to HR",
                link=ts_link,
                entity=("timesheet", ts.id),
                actor_id=viewer.id,
            )
        else:
            ts.status = TimesheetStatus.rejected
            audit.record(db, "timesheet.manager_rejected", actor_id=viewer.id, meta=meta,
                         entity_type="timesheet", entity_id=ts.id,
                         details={"employee_id": ts.employee.employee_code, "date": ts.work_date.isoformat(), "note": note})
            notif.notify(
                db,
                notif.active_user_id(ts.employee),
                "timesheet_rejected",
                "timesheets",
                f"Your timesheet for {day_str} was sent back: {note}",
                link=ts_link,
                entity=("timesheet", ts.id),
                actor_id=viewer.id,
            )
        return

    # HR step (or HR stepping in at Step 1)
    if ts.status == TimesheetStatus.submitted and ts.employee.reporting_manager_id:
        if not ts.manager_note:
            ts.manager_note = "Skipped by HR"

    ts.status = TimesheetStatus.approved if approve else TimesheetStatus.rejected
    ts.reviewed_by_id = viewer.id
    ts.reviewed_at = _now()
    ts.review_note = note
    audit.record(db, "timesheet.approved" if approve else "timesheet.rejected", actor_id=viewer.id, meta=meta,
                 entity_type="timesheet", entity_id=ts.id,
                 details={"employee_id": ts.employee.employee_code, "date": ts.work_date.isoformat(), "note": note})
    notif.notify(
        db,
        notif.active_user_id(ts.employee),
        "timesheet_approved" if approve else "timesheet_rejected",
        "timesheets",
        f"Your timesheet for {day_str} was approved" if approve else f"Your timesheet for {day_str} was sent back: {note}",
        link=ts_link,
        entity=("timesheet", ts.id),
        actor_id=viewer.id,
    )


def decide(db: Session, viewer: User, ts: Timesheet, approve: bool, note: str | None, meta: RequestMeta) -> None:
    _decide(db, viewer, ts, approve, note, meta)
    db.commit()


def approve_many(db: Session, viewer: User, ids: list[uuid.UUID], note: str | None, meta: RequestMeta) -> dict:
    done = skipped = 0
    for ts in db.scalars(select(Timesheet).where(Timesheet.id.in_(ids)).with_for_update(of=Timesheet)).unique().all():
        if can_review(db, viewer, ts):
            _decide(db, viewer, ts, True, note, meta)
            done += 1
        else:
            skipped += 1
    skipped += len(set(ids)) - done - skipped
    db.commit()
    return {"approved": done, "skipped": skipped}


def reopen(db: Session, viewer: User, ts: Timesheet, rel: str, note: str | None, meta: RequestMeta) -> None:
    if rel != "hr" or viewer.employee_id == ts.employee_id:
        raise forbidden("cannot_reopen", "Only HR can reopen someone else’s approved timesheet.")
    if ts.status != TimesheetStatus.approved:
        raise conflict("not_approved", "Only an approved day can be reopened.")
    if not note:
        raise bad_request("note_required", "Say why it’s being reopened.", {"note": "Add a short reason."})
    ts.status = TimesheetStatus.draft
    ts.review_note = f"Reopened by HR: {note}"[:500]
    audit.record(db, "timesheet.reopened", actor_id=viewer.id, meta=meta, entity_type="timesheet", entity_id=ts.id,
                 details={"employee_id": ts.employee.employee_code, "date": ts.work_date.isoformat(), "note": note})
    db.commit()


def queue(db: Session, viewer: User, status: str | None, employee_id: uuid.UUID | None,
          month: str | None, hr_only: bool = False) -> list[TimesheetOut]:
    """HR: everyone but themselves. The named approver (without HR access): HR's own days only."""
    stmt = select(Timesheet).join(Timesheet.employee).where(Timesheet.employee_id != viewer.employee_id)
    if status == "submitted":
        stmt = stmt.where(Timesheet.status.in_((TimesheetStatus.submitted, TimesheetStatus.manager_approved)))
    elif status:
        stmt = stmt.where(Timesheet.status == TimesheetStatus(status))
    else:
        stmt = stmt.where(Timesheet.status != TimesheetStatus.draft)
    if employee_id:
        stmt = stmt.where(Timesheet.employee_id == employee_id)
    if month:
        start, end = att.parse_month(month)
        stmt = stmt.where(Timesheet.work_date.between(start, end))
    order = (Employee.full_name, Timesheet.work_date) if status == "submitted" else (Timesheet.work_date.desc(), Employee.full_name)
    rows = list(db.scalars(stmt.order_by(*order).limit(500)).unique().all())
    if hr_only or MANAGE not in viewer.permission_codes:
        rows = [r for r in rows if approvals.goes_to_named(db, r.employee, MANAGE)]
    return outs(db, viewer, rows)


def pending_count(db: Session, viewer: User) -> int:
    from app.services import monthly_timesheets as mts

    if att.org_today() >= mts.SWITCHOVER_DATE:
        return mts.monthly_pending_count(db, viewer)
    if MANAGE not in viewer.permission_codes:
        rows = db.scalars(select(Timesheet).where(
            Timesheet.status.in_((TimesheetStatus.submitted, TimesheetStatus.manager_approved)),
            Timesheet.employee_id != viewer.employee_id)).unique().all()
        return sum(1 for r in rows if approvals.goes_to_named(db, r.employee, MANAGE))
    return db.scalar(select(func.count(Timesheet.id)).where(
        Timesheet.status.in_((TimesheetStatus.submitted, TimesheetStatus.manager_approved)),
        Timesheet.employee_id != viewer.employee_id)) or 0


# ---------------------------------------------------------------- a month

def _rows(emp: Employee, start: date, end: date, ctx, sheets: dict, limit: int, today: date) -> list[DayRow]:
    out = []
    d = start
    while d <= end:
        if att._employed(emp, d) and d <= today:
            day = att.build_day(emp, d, ctx)
            a = _attendance(day)
            ts = sheets.get((emp.id, d))
            worked = day.check_in is not None or bool(day.remote and day.day_type == "working")
            out.append(DayRow(
                date=d, day_type=day.day_type, attendance=a, timesheet_id=ts.id if ts else None,
                status=ts.status if ts else None, total_minutes=ts.total_minutes if ts else 0,
                flag=flag_for(ts.total_minutes, a, limit) if ts else None,
                missing=d < today and worked and day.status != "on_leave" and (ts is None or ts.status not in SENT),
            ))
        d += timedelta(days=1)
    return out


def month_view(db: Session, emp: Employee, month: str | None) -> MonthOut:
    start, end = att.parse_month(month)
    ctx = att.load_context(db, [emp.id], start, end)
    sheets = {(t.employee_id, t.work_date): t for t in db.scalars(select(Timesheet).where(
        Timesheet.employee_id == emp.id, Timesheet.work_date.between(start, end))).unique().all()}
    rows = _rows(emp, start, end, ctx, sheets, threshold(db), att.org_today())
    return MonthOut(month=start.strftime("%Y-%m"), employee=emp_service.to_list_item(emp), days=list(reversed(rows)),
                    logged_minutes=sum(r.total_minutes for r in rows if r.status in SENT),
                    approved_minutes=sum(r.total_minutes for r in rows if r.status == TimesheetStatus.approved),
                    missing_days=sum(1 for r in rows if r.missing), flagged_days=sum(1 for r in rows if r.flag))


def visible_employee(db: Session, viewer: User, employee_id: uuid.UUID) -> tuple[Employee, str]:
    emp = db.get(Employee, employee_id)
    rel = relation(db, viewer, emp) if emp else None
    if emp is None or rel is None:
        raise not_found("Employee not found.")
    return emp, rel


# ---------------------------------------------------------------- reports

def _people(db: Session, start: date) -> list[Employee]:
    stmt = select(Employee).where(staff(), (Employee.employment_status == EmploymentStatus.active) | (Employee.date_of_exit >= start))
    return list(db.scalars(stmt.order_by(Employee.full_name)).unique().all())


def report(db: Session, viewer: User, month: str | None) -> ReportOut:
    from app.models import MonthlyTimesheet, MonthlyTimesheetStatus
    from app.services import monthly_timesheets as mts

    start, end = att.parse_month(month)
    people = _people(db, start)
    ids = [p.id for p in people]
    sheets = {(t.employee_id, t.work_date): t for t in db.scalars(select(Timesheet).where(
        Timesheet.employee_id.in_(ids), Timesheet.work_date.between(start, end))).unique().all()} if ids else {}
    ctx = att.load_context(db, ids, start, end)
    limit, today = threshold(db), att.org_today()
    by_project: dict = defaultdict(lambda: [0, set(), None])
    by_category: dict = defaultdict(lambda: [0, set(), None])

    if start >= mts.SWITCHOVER_DATE:
        approved_emp_ids = set(db.scalars(select(MonthlyTimesheet.employee_id).where(
            MonthlyTimesheet.employee_id.in_(ids), MonthlyTimesheet.month == start,
            MonthlyTimesheet.status == MonthlyTimesheetStatus.approved)).all()) if ids else set()
        for ts in sheets.values():
            if ts.employee_id not in approved_emp_ids:
                continue
            for e in ts.entries:
                key = e.project.name if e.project else "No project"
                by_project[key][0] += e.minutes
                by_project[key][1].add(ts.employee_id)
                by_project[key][2] = e.project.client if e.project else None
                by_category[e.category.name][0] += e.minutes
                by_category[e.category.name][1].add(ts.employee_id)
        persons = []
        for p in people:
            p_sheets = [s for s in sheets.values() if s.employee_id == p.id]
            logged = sum(s.total_minutes for s in p_sheets)
            approved = logged if p.id in approved_emp_ids else 0
            rows = _rows(p, start, end, ctx, sheets, limit, today)
            persons.append(PersonHours(
                employee=emp_service.to_list_item(p),
                logged_minutes=logged,
                approved_minutes=approved,
                office_minutes=sum(r.attendance.minutes or 0 for r in rows),
                submitted_days=len(p_sheets), missing_days=0,
                flagged_days=sum(1 for r in rows if r.flag)))
    else:
        for ts in sheets.values():
            if ts.status not in SENT:
                continue
            for e in ts.entries:
                key = e.project.name if e.project else "No project"
                by_project[key][0] += e.minutes
                by_project[key][1].add(ts.employee_id)
                by_project[key][2] = e.project.client if e.project else None
                by_category[e.category.name][0] += e.minutes
                by_category[e.category.name][1].add(ts.employee_id)
        persons = []
        for p in people:
            rows = _rows(p, start, end, ctx, sheets, limit, today)
            persons.append(PersonHours(
                employee=emp_service.to_list_item(p),
                logged_minutes=sum(r.total_minutes for r in rows if r.status in SENT),
                approved_minutes=sum(r.total_minutes for r in rows if r.status == TimesheetStatus.approved),
                office_minutes=sum(r.attendance.minutes or 0 for r in rows),
                submitted_days=sum(1 for r in rows if r.status in SENT), missing_days=sum(1 for r in rows if r.missing),
                flagged_days=sum(1 for r in rows if r.flag)))
    sort = lambda d: sorted((ProjectHours(project=k, client=v[2], minutes=v[0], people=len(v[1])) for k, v in d.items()),  # noqa: E731
                            key=lambda x: -x.minutes)
    return ReportOut(month=start.strftime("%Y-%m"), by_project=sort(by_project), by_category=sort(by_category), by_person=persons)


def entries_csv(db: Session, viewer: User, month: str | None) -> tuple[str, str]:
    from app.models import MonthlyTimesheet, MonthlyTimesheetStatus
    from app.services import monthly_timesheets as mts

    start, end = att.parse_month(month)
    ids = [p.id for p in _people(db, start)]
    if start >= mts.SWITCHOVER_DATE:
        approved_emp_ids = list(db.scalars(select(MonthlyTimesheet.employee_id).where(
            MonthlyTimesheet.employee_id.in_(ids), MonthlyTimesheet.month == start,
            MonthlyTimesheet.status == MonthlyTimesheetStatus.approved)).all()) if ids else []
        rows = db.scalars(select(Timesheet).join(Timesheet.employee).where(
            Timesheet.employee_id.in_(approved_emp_ids), Timesheet.work_date.between(start, end))
            .order_by(Employee.full_name, Timesheet.work_date)).unique().all() if approved_emp_ids else []
    else:
        rows = db.scalars(select(Timesheet).join(Timesheet.employee).where(
            Timesheet.employee_id.in_(ids), Timesheet.work_date.between(start, end), Timesheet.status.in_(SENT))
            .order_by(Employee.full_name, Timesheet.work_date)).unique().all() if ids else []
    out = io.StringIO()
    w = csv_safe.writer(out)
    w.writerow(["Date", "Employee ID", "Name", "Project", "Client", "Category", "Hours", "Description", "Status"])
    for ts in rows:
        st_val = "approved" if start >= mts.SWITCHOVER_DATE else ts.status.value
        for e in ts.entries:
            w.writerow([ts.work_date.isoformat(), ts.employee.employee_code, ts.employee.full_name,
                        e.project.name if e.project else "", e.project.client if e.project and e.project.client else "",
                        e.category.name, f"{e.minutes / 60:.2f}", e.description, st_val])
    return start.strftime("%Y-%m"), out.getvalue()
