"""The HR dashboard: one call that gathers each module's numbers.

Each part is included only if the viewer's permissions cover that module, so a custom role (say a
CEO with the dashboard and pay) sees exactly what it is allowed to. Nothing here is stored; it is all
worked out from the modules' own records when asked.
"""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Department,
    Employee,
    EmploymentStatus,
    PayrollRun,
    RunStatus,
    TrainingAssignment,
    User,
)
from app.schemas.dashboard import (
    AttendanceToday,
    Count,
    FailedInvite,
    HrDashboard,
    MonthPeople,
    PayrollNow,
    PayrollOverview,
    PayTotals,
    People,
    TrainingNumbers,
    UnsentTimesheets,
    Waiting,
)
from app.services import attendance as att
from app.services import document_requests as doc_requests
from app.services import leave as leave_service
from app.services import offboarding as off_service
from app.services import onboarding as onb_service
from app.services import payroll as pay_service
from app.services import timesheets as ts_service
from app.services import users as user_service
from app.services.staff import staff

TYPES = {"full_time": "Full-time", "intern": "Intern", "contract": "Contract", "consultant": "Consultant"}


def _month_start(d: date, back: int = 0) -> date:
    y, m = d.year, d.month - back
    while m < 1:
        m += 12
        y -= 1
    while m > 12:  # looking forward (back < 0) from December rolls into next year
        m -= 12
        y += 1
    return date(y, m, 1)


def _month_end(first: date) -> date:
    return (_month_start(first, -1)) - timedelta(days=1)


def people(db: Session, today: date) -> People:
    emps = db.scalars(select(Employee).where(staff())).unique().all()
    active = [e for e in emps if e.employment_status == EmploymentStatus.active]
    depts = {d.id: d.name for d in db.scalars(select(Department)).all()}
    by_dept: dict[str, int] = {}
    for e in active:
        name = depts.get(e.department_id, "No department")
        by_dept[name] = by_dept.get(name, 0) + 1
    by_type: dict[str, int] = {}
    for e in active:
        label = TYPES.get(e.employment_type.value, e.employment_type.value) if e.employment_type else "Not set"
        by_type[label] = by_type.get(label, 0) + 1
    trend = []
    for back in range(5, -1, -1):
        first = _month_start(today, back)
        last = min(_month_end(first), today)
        def employed_on(e: Employee, d: date) -> bool:
            joined = e.date_of_joining or (e.created_at.date() if e.created_at else d)
            gone = e.date_of_exit if e.employment_status == EmploymentStatus.exited else None
            return joined <= d and (gone is None or gone >= d)
        trend.append(MonthPeople(
            month=first, headcount=sum(1 for e in emps if employed_on(e, last)),
            joined=sum(1 for e in emps if e.date_of_joining and first <= e.date_of_joining <= last),
            left=sum(1 for e in emps if e.employment_status == EmploymentStatus.exited and e.date_of_exit
                     and first <= e.date_of_exit <= last)))
    return People(
        active=len(active), left=len(emps) - len(active),
        joined_last_30_days=sum(1 for e in active if e.date_of_joining and today - timedelta(days=30) <= e.date_of_joining <= today),
        by_department=sorted((Count(label=k, count=v) for k, v in by_dept.items()), key=lambda c: (c.label == "No department", -c.count, c.label)),
        by_type=sorted((Count(label=k, count=v) for k, v in by_type.items()), key=lambda c: -c.count),
        trend=trend)


def attendance_today(db: Session, viewer: User) -> AttendanceToday:
    today = att.org_today()
    rows = att.register(db, viewer, today)
    return AttendanceToday(
        date=today, expected=sum(1 for r in rows if r.day.day_type == "working" and r.day.status != "on_leave"),
        checked_in=sum(1 for r in rows if r.day.check_in), not_checked_in=sum(1 for r in rows if r.day.status == "not_checked_in"),
        late=sum(1 for r in rows if r.day.late), on_leave=sum(1 for r in rows if r.day.status == "on_leave"),
        remote=sum(1 for r in rows if r.day.remote))


def training(db: Session, today: date) -> TrainingNumbers:
    open_ = TrainingAssignment.completed_at.is_(None)
    since = datetime.now(timezone.utc) - timedelta(days=30)
    return TrainingNumbers(
        open=db.scalar(select(func.count()).select_from(TrainingAssignment).where(open_)) or 0,
        overdue=db.scalar(select(func.count()).select_from(TrainingAssignment).where(open_, TrainingAssignment.due_date < today)) or 0,
        completed_last_30_days=db.scalar(select(func.count()).select_from(TrainingAssignment)
                                         .where(TrainingAssignment.completed_at >= since)) or 0)


def _totals(run: PayrollRun) -> PayTotals:
    t = pay_service._totals(run.lines)
    return PayTotals(month=run.month, people=t.people, gross=t.gross, deductions=t.deductions, net=t.net,
                     employer_costs=t.employer_costs)


def payroll(db: Session, today: date) -> PayrollOverview:
    due = _month_start(today, 1)  # the last full month
    start = _month_start(today, 6)
    runs = {r.month: r for r in db.scalars(select(PayrollRun).where(PayrollRun.month >= start)).all()}
    last = db.scalar(select(PayrollRun).where(PayrollRun.status == RunStatus.finalized).order_by(PayrollRun.month.desc()).limit(1))
    cur = runs.get(due)
    if cur is None:
        now = PayrollNow(month=due, status="not_started", people=0, blocking=0, warnings=0)
    else:
        t = pay_service._totals(cur.lines)
        now = PayrollNow(month=due, status=cur.status.value, people=t.people, blocking=t.blocking, warnings=t.warnings)
    trend = [_totals(r) for m, r in sorted(runs.items()) if r.status == RunStatus.finalized]
    return PayrollOverview(last_finalized=_totals(last) if last else None, current=now, trend=trend)


def hr(db: Session, viewer: User) -> HrDashboard:
    perms = viewer.permission_codes
    today = att.org_today()
    waiting = Waiting(
        leave=leave_service.summary(db, viewer).pending if "leave.manage" in perms else None,
        timesheets=ts_service.pending_count(db, viewer) if "timesheets.manage" in perms else None,
        attendance=att.pending_count(db, viewer) if "attendance.manage" in perms else None,
    )
    onb = onb_service.summary(db) if "onboarding.manage" in perms else None
    exits = off_service.summary(db) if "offboarding.manage" in perms else None
    if onb is not None:
        waiting.onboarding = onb.submitted + onb.offer_signed  # details to review, and signed offer letters to approve
    if exits is not None:
        waiting.resignations = exits.requested
    return HrDashboard(
        people=people(db, today) if "employees.read" in perms else None,
        attendance=attendance_today(db, viewer) if "attendance.manage" in perms else None,
        waiting=waiting, onboarding=onb, exits=exits,
        training=training(db, today) if "training.manage" in perms else None,
        payroll=payroll(db, today) if "payroll.read" in perms else None,
        failed_invites=[
            FailedInvite(id=str(u.employee_id), employee_id=u.username, full_name=u.employee.full_name)
            for u in user_service.failed_invite_users(db)
        ] if "onboarding.manage" in perms else None,
        absconding_flags=off_service.absconding_flags(db) if "offboarding.manage" in perms else None,
        settlements_due=off_service.settlements_due(db) if "offboarding.manage" in perms else None,
        document_requests=doc_requests.all_open(db) if "employees.write" in perms else None,
    )


def unsent_timesheets(db: Session, emp: Employee) -> UnsentTimesheets:
    """Past days at work in the fill-in window with nothing sent (or unsubmitted months from Jan 2027)."""
    from app.services import monthly_timesheets as mts

    today = att.org_today()
    if today >= mts.SWITCHOVER_DATE:
        months = mts.unsubmitted_months_for(db, emp, today)
        return UnsentTimesheets(count=len(months), oldest=min(months, default=None))
    start = today - timedelta(days=ts_service.EDIT_DAYS_BACK)
    ctx = att.load_context(db, [emp.id], start, today)
    from app.models import Timesheet

    sheets = {(t.employee_id, t.work_date): t for t in db.scalars(select(Timesheet).where(
        Timesheet.employee_id == emp.id, Timesheet.work_date.between(start, today))).unique().all()}
    rows = [r for r in ts_service._rows(emp, start, today, ctx, sheets, ts_service.threshold(db), today) if r.missing]
    return UnsentTimesheets(count=len(rows), oldest=min((r.date for r in rows), default=None))
