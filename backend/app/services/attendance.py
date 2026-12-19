"""Attendance: check-in/out on an approved office network, day statuses, requests and approvals.

Rules, in brief (defaults live in the seed and in AppSetting "attendance"):
- Check-in and check-out are accepted only from an active office network, unless an approved
  work-from-home or on-duty request covers that day. Rejected attempts are logged with the address.
- One check-in a day. Check-out can be repeated; the latest counts.
- Each day is judged against the person's shift for that weekday (their own, or the default):
  late = check-in more than the grace period after the start; present = at least the full-day
  minutes in the office; half day = at least the half-day minutes; less = absent.
  "Left early" is flagged only when HR switches it on.
- Approved work-from-home / on-duty days count as present even without a check-in.
- Corrections and remote requests go to HR; HR's own go to the person the System Admin names
  (see services/approvals.py). HR can fix any day directly. Nobody reviews their own.
Statuses are worked out when read, never stored.
"""

import io
import ipaddress
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import csv_safe, storage
from app.core.client_ip import IPAddress
from app.core.config import get_settings
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.core.permissions import APPROVE_HR
from app.models import (
    AttendanceDay,
    AttendanceMode,
    AttendanceRequest,
    AuditLog,
    Employee,
    EmploymentStatus,
    Holiday,
    OfficeNetwork,
    PayrollRun,
    RequestKind,
    RequestStatus,
    RunStatus,
    Shift,
    ShiftDay,
    Timesheet,
    TimesheetStatus,
    User,
)
from app.schemas.attendance import (
    DayEditIn,
    DayOut,
    HolidayIn,
    HolidayOut,
    MonthOut,
    NetworkCheck,
    NetworkIn,
    NetworkOut,
    NetworkPatch,
    NetworksOut,
    RegisterRow,
    RejectedAttempt,
    ReportRow,
    RequestIn,
    RequestOut,
    ShiftDayOut,
    ShiftIn,
    ShiftOut,
    ShiftPatch,
    ShiftTimes,
    Summary,
    TodayOut,
)
from app.services import approvals, audit
from app.services import employees as emp_service
from app.services import notifications as notif
from app.services import settings as settings_service
from app.services.audit import RequestMeta
from app.services.email import OutgoingEmail, queue_email
from app.services.staff import staff

REMOTE = (RequestKind.work_from_home, RequestKind.on_duty)
KIND_LABELS = {RequestKind.correction: "Correction", RequestKind.work_from_home: "Work from home", RequestKind.on_duty: "Client site"}
REMOTE_DAYS_BACK = 30
REMOTE_DAYS_AHEAD = 90


def _prev_month_start(today: date) -> date:
    return (today.replace(day=1) - timedelta(days=1)).replace(day=1)


def _payroll_finalized(db: Session, d: date) -> bool:
    return db.scalar(select(PayrollRun.id).where(
        PayrollRun.month == d.replace(day=1),
        PayrollRun.status == RunStatus.finalized,
    ).limit(1)) is not None


# ---------------------------------------------------------------- time helpers

def _tz() -> timezone:
    return timezone(timedelta(minutes=get_settings().org_utc_offset_minutes))


def org_now() -> datetime:
    return datetime.now(_tz())


def org_today() -> date:
    return org_now().date()


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _local(dt: datetime) -> datetime:
    return dt.astimezone(_tz())


def _hhmm(value: time | datetime | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        value = _local(value).time()
    return value.strftime("%H:%M")


def _at(d: date, t: time) -> datetime:
    """An office-local date and time as a UTC timestamp."""
    return datetime.combine(d, t, tzinfo=_tz()).astimezone(timezone.utc)


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def parse_month(month: str | None) -> tuple[date, date]:
    if not month:
        today = org_today()
        start = today.replace(day=1)
    else:
        try:
            start = datetime.strptime(month, "%Y-%m").date()
        except ValueError:
            raise bad_request("invalid_month", "Use a month like 2026-11.") from None
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return start, end


def _dates(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


# ---------------------------------------------------------------- networks

def match_network(db: Session, ip: IPAddress | None) -> OfficeNetwork | None:
    if ip is None:
        return None
    for n in db.scalars(select(OfficeNetwork).where(OfficeNetwork.is_active.is_(True))).all():
        net = ipaddress.ip_network(n.cidr, strict=False)
        if ip.version == net.version and ip in net:
            return n
    return None


def _network_out(n: OfficeNetwork) -> NetworkOut:
    net = ipaddress.ip_network(n.cidr, strict=False)
    return NetworkOut(id=n.id, name=n.name, cidr=n.cidr, is_active=n.is_active, is_private=net.is_private or net.is_loopback,
                      created_at=n.created_at)


def networks_view(db: Session, ip: IPAddress | None) -> NetworksOut:
    nets = db.scalars(select(OfficeNetwork).order_by(OfficeNetwork.created_at)).all()
    matched = match_network(db, ip)
    since = _now_utc() - timedelta(days=7)
    logs = db.scalars(select(AuditLog).where(AuditLog.action == "attendance.rejected", AuditLog.occurred_at >= since)
                      .order_by(AuditLog.occurred_at.desc()).limit(2000)).all()
    grouped: dict[str, dict] = {}
    for log in logs:
        addr = (log.details or {}).get("ip") or "unknown"
        g = grouped.setdefault(addr, {"attempts": 0, "people": set(), "last_at": log.occurred_at})
        g["attempts"] += 1
        g["people"].add(log.actor_user_id)
    rejected = sorted(
        (RejectedAttempt(ip=k, attempts=v["attempts"], people=len(v["people"]), last_at=v["last_at"]) for k, v in grouped.items()),
        key=lambda r: r.last_at, reverse=True,
    )[:10]
    return NetworksOut(networks=[_network_out(n) for n in nets], your_ip=str(ip) if ip else None,
                       your_network=matched.name if matched else None, rejected_recently=rejected)


def add_network(db: Session, data: NetworkIn, actor: User, meta: RequestMeta) -> NetworkOut:
    if db.scalar(select(OfficeNetwork).where(OfficeNetwork.cidr == data.cidr)):
        raise conflict("network_exists", "That address is already in the list.", {"cidr": "Already in the list."})
    n = OfficeNetwork(name=data.name, cidr=data.cidr)
    db.add(n)
    db.flush()
    audit.record(db, "attendance.network.added", actor_id=actor.id, meta=meta, entity_type="office_network", entity_id=n.id,
                 details={"name": n.name, "cidr": n.cidr})
    db.commit()
    return _network_out(n)


def patch_network(db: Session, network_id: uuid.UUID, data: NetworkPatch, actor: User, meta: RequestMeta) -> NetworkOut:
    n = db.get(OfficeNetwork, network_id)
    if n is None:
        raise not_found("Network not found.")
    changes = {}
    if data.name is not None and data.name != n.name:
        changes["name"] = [n.name, data.name]
        n.name = data.name
    if data.is_active is not None and data.is_active != n.is_active:
        changes["is_active"] = [n.is_active, data.is_active]
        n.is_active = data.is_active
    if changes:
        audit.record(db, "attendance.network.updated", actor_id=actor.id, meta=meta, entity_type="office_network",
                     entity_id=n.id, details={"cidr": n.cidr, "changes": changes})
        db.commit()
    return _network_out(n)


def remove_network(db: Session, network_id: uuid.UUID, actor: User, meta: RequestMeta) -> None:
    n = db.get(OfficeNetwork, network_id)
    if n is None:
        raise not_found("Network not found.")
    audit.record(db, "attendance.network.removed", actor_id=actor.id, meta=meta, entity_type="office_network", entity_id=n.id,
                 details={"name": n.name, "cidr": n.cidr})
    db.delete(n)  # past days keep the network name they matched
    db.commit()


# ---------------------------------------------------------------- shifts and rules

@dataclass
class Rules:
    name: str
    start: time
    end: time
    full: int
    half: int
    grace: int
    early: int

    def out(self) -> ShiftTimes:
        return ShiftTimes(name=self.name, start=_hhmm(self.start), end=_hhmm(self.end), full_day_minutes=self.full,
                          half_day_minutes=self.half, grace_minutes=self.grace)


def default_shift(db: Session) -> Shift | None:
    return db.scalar(select(Shift).where(Shift.is_default.is_(True)))


def shift_for(emp: Employee, default: Shift | None) -> Shift | None:
    return emp.shift if emp.shift is not None and emp.shift.is_active else default


def rules_on(shift: Shift | None, d: date) -> Rules | None:
    if shift is None:
        return None
    sd = next((x for x in shift.days if x.weekday == d.weekday()), None)
    if sd is None:
        return None
    return Rules(shift.name, sd.start_time, sd.end_time, sd.full_day_minutes, sd.half_day_minutes, shift.grace_minutes,
                 shift.early_leave_minutes)


def _row_rules(row: AttendanceDay) -> Rules | None:
    if row.shift_start is None:
        return None
    return Rules(row.shift_name or "", row.shift_start, row.shift_end, row.full_day_minutes, row.half_day_minutes,
                 row.grace_minutes or 0, row.early_leave_minutes or 0)


def _snapshot(row: AttendanceDay, rules: Rules | None) -> None:
    row.shift_name = rules.name if rules else None
    row.shift_start = rules.start if rules else None
    row.shift_end = rules.end if rules else None
    row.full_day_minutes = rules.full if rules else None
    row.half_day_minutes = rules.half if rules else None
    row.grace_minutes = rules.grace if rules else None
    row.early_leave_minutes = rules.early if rules else None


def left_early_enabled(db: Session) -> bool:
    return bool(settings_service.get(db, "attendance")["left_early_enabled"])


def _shift_out(db: Session, s: Shift) -> ShiftOut:
    q = select(func.count(Employee.id)).where(Employee.employment_status == EmploymentStatus.active, staff())
    people = db.scalar(q.where(or_(Employee.shift_id == s.id, Employee.shift_id.is_(None)) if s.is_default
                               else Employee.shift_id == s.id)) or 0
    return ShiftOut(
        id=s.id, name=s.name, is_default=s.is_default, is_active=s.is_active, grace_minutes=s.grace_minutes,
        early_leave_minutes=s.early_leave_minutes, people=people,
        days=[ShiftDayOut(weekday=d.weekday, start_time=_hhmm(d.start_time), end_time=_hhmm(d.end_time),
                          full_day_minutes=d.full_day_minutes, half_day_minutes=d.half_day_minutes) for d in s.days],
    )


def list_shifts(db: Session) -> list[ShiftOut]:
    return [_shift_out(db, s) for s in db.scalars(select(Shift).order_by(Shift.is_default.desc(), Shift.name)).all()]


def _describe_days(days) -> str:
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    return ", ".join(f"{names[d.weekday]} {_hhmm(d.start_time)}-{_hhmm(d.end_time)}" for d in days)


def _name_taken(db: Session, name: str, exclude: uuid.UUID | None = None) -> bool:
    q = select(Shift.id).where(func.lower(Shift.name) == name.lower())
    if exclude:
        q = q.where(Shift.id != exclude)
    return db.scalar(q) is not None


def create_shift(db: Session, data: ShiftIn, actor: User, meta: RequestMeta) -> ShiftOut:
    if _name_taken(db, data.name):
        raise conflict("name_taken", "A shift with that name already exists.", {"name": "Already used."})
    s = Shift(name=data.name, grace_minutes=data.grace_minutes, early_leave_minutes=data.early_leave_minutes,
              is_default=default_shift(db) is None)
    s.days = [ShiftDay(weekday=d.weekday, start_time=d.start_time, end_time=d.end_time, full_day_minutes=d.full_day_minutes,
                       half_day_minutes=d.half_day_minutes) for d in data.days]
    db.add(s)
    db.flush()
    audit.record(db, "attendance.shift.created", actor_id=actor.id, meta=meta, entity_type="shift", entity_id=s.id,
                 details={"name": s.name, "days": _describe_days(s.days), "grace_minutes": s.grace_minutes})
    db.commit()
    return _shift_out(db, s)


def patch_shift(db: Session, shift_id: uuid.UUID, data: ShiftPatch, actor: User, meta: RequestMeta) -> ShiftOut:
    s = db.get(Shift, shift_id)
    if s is None:
        raise not_found("Shift not found.")
    changes: dict = {}
    if data.name is not None and data.name != s.name:
        if _name_taken(db, data.name, exclude=s.id):
            raise conflict("name_taken", "A shift with that name already exists.", {"name": "Already used."})
        changes["name"] = [s.name, data.name]
        s.name = data.name
    for field in ("grace_minutes", "early_leave_minutes"):
        new = getattr(data, field)
        if new is not None and new != getattr(s, field):
            changes[field] = [getattr(s, field), new]
            setattr(s, field, new)
    if data.days is not None:
        before = _describe_days(s.days)
        s.days.clear()
        db.flush()
        s.days.extend(ShiftDay(weekday=d.weekday, start_time=d.start_time, end_time=d.end_time,
                               full_day_minutes=d.full_day_minutes, half_day_minutes=d.half_day_minutes) for d in data.days)
        after = _describe_days(s.days)
        if before != after:
            changes["days"] = [before, after]
    if data.is_default and not s.is_default:
        if not (data.is_active if data.is_active is not None else s.is_active):
            raise conflict("inactive_default", "Switch the shift on before making it the default.")
        old = default_shift(db)
        if old is not None:
            old.is_default = False
            db.flush()
        s.is_default = True
        changes["is_default"] = [old.name if old else None, s.name]
    if data.is_active is not None and data.is_active != s.is_active:
        if not data.is_active:
            if s.is_default:
                raise conflict("default_shift", "Make another shift the default before switching this one off.")
            assigned = db.scalar(select(func.count(Employee.id)).where(
                Employee.shift_id == s.id, Employee.employment_status == EmploymentStatus.active)) or 0
            if assigned:
                raise conflict("shift_in_use", f"{assigned} {'person is' if assigned == 1 else 'people are'} on this shift. "
                               "Move them to another shift first.")
        changes["is_active"] = [s.is_active, data.is_active]
        s.is_active = data.is_active
    if changes:
        audit.record(db, "attendance.shift.updated", actor_id=actor.id, meta=meta, entity_type="shift", entity_id=s.id,
                     details={"name": s.name, "changes": changes})
        db.commit()
    return _shift_out(db, s)


def list_holidays(db: Session, year: int) -> list[HolidayOut]:
    rows = db.scalars(select(Holiday).where(Holiday.date >= date(year, 1, 1), Holiday.date <= date(year, 12, 31))
                      .order_by(Holiday.date)).all()
    return [HolidayOut(id=h.id, date=h.date, name=h.name) for h in rows]


def add_holiday(db: Session, data: HolidayIn, actor: User, meta: RequestMeta) -> HolidayOut:
    if existing := db.scalar(select(Holiday).where(Holiday.date == data.date)):
        msg = f"{existing.date.day} {existing.date:%b %Y} is already a holiday: {existing.name}."
        raise conflict("holiday_exists", msg, {"date": msg})
    h = Holiday(date=data.date, name=data.name)
    db.add(h)
    db.flush()
    audit.record(db, "attendance.holiday.added", actor_id=actor.id, meta=meta, entity_type="holiday", entity_id=h.id,
                 details={"date": h.date.isoformat(), "name": h.name})
    db.commit()
    return HolidayOut(id=h.id, date=h.date, name=h.name)


def remove_holiday(db: Session, holiday_id: uuid.UUID, actor: User, meta: RequestMeta) -> None:
    h = db.get(Holiday, holiday_id)
    if h is None:
        raise not_found("Holiday not found.")
    audit.record(db, "attendance.holiday.removed", actor_id=actor.id, meta=meta, entity_type="holiday", entity_id=h.id,
                 details={"date": h.date.isoformat(), "name": h.name})
    db.delete(h)
    db.commit()


# ---------------------------------------------------------------- working out a day

@dataclass
class Context:
    """Everything needed to judge many days for many people, loaded once."""

    today: date
    now: datetime
    left_early: bool
    default: Shift | None
    holidays: dict
    rows: dict  # (employee_id, date) -> AttendanceDay
    remote: dict  # (employee_id, date) -> RequestKind
    pending: set  # (employee_id, date)
    leave: dict  # (employee_id, date) -> (leave type name, half: "first" / "second" / None)


def load_context(db: Session, emp_ids: list, start: date, end: date) -> Context:
    rows = {}
    remote: dict = {}
    pending: set = set()
    if emp_ids:
        for r in db.scalars(select(AttendanceDay).where(AttendanceDay.employee_id.in_(emp_ids),
                                                        AttendanceDay.work_date.between(start, end))).all():
            rows[(r.employee_id, r.work_date)] = r
        reqs = db.scalars(select(AttendanceRequest).where(
            AttendanceRequest.employee_id.in_(emp_ids),
            AttendanceRequest.status.in_((RequestStatus.approved, RequestStatus.pending)),
            AttendanceRequest.start_date <= end, AttendanceRequest.end_date >= start)).unique().all()
        for q in reqs:
            for d in _dates(max(q.start_date, start), min(q.end_date, end)):
                if q.status == RequestStatus.pending:
                    pending.add((q.employee_id, d))
                elif q.kind in REMOTE:
                    remote[(q.employee_id, d)] = q.kind
    leave: dict = {}
    if emp_ids:
        from app.models import LeaveRequest, LeaveStatus

        waiting = (LeaveStatus.pending, LeaveStatus.manager_approved)  # not decided by HR yet
        for lr in db.scalars(select(LeaveRequest).where(
                LeaveRequest.employee_id.in_(emp_ids), LeaveRequest.status.in_((LeaveStatus.approved, *waiting)),
                LeaveRequest.start_date <= end, LeaveRequest.end_date >= start)).unique().all():
            for d in _dates(max(lr.start_date, start), min(lr.end_date, end)):
                if d in (lr.worked_dates or ()):
                    continue  # came to work that day after all
                if lr.status in waiting:
                    pending.add((lr.employee_id, d))
                else:
                    leave[(lr.employee_id, d)] = (lr.leave_type.name, lr.half_day.value if lr.half_day else None)
    holidays = dict(db.execute(select(Holiday.date, Holiday.name).where(Holiday.date.between(start, end))).all())
    return Context(today=org_today(), now=org_now(), left_early=left_early_enabled(db), default=default_shift(db),
                   holidays=holidays, rows=rows, remote=remote, pending=pending, leave=leave)


def _employed(emp: Employee, d: date) -> bool:
    if emp.date_of_joining and d < emp.date_of_joining:
        return False
    if emp.date_of_exit and d > emp.date_of_exit:
        return False
    return True


def build_day(emp: Employee, d: date, ctx: Context) -> DayOut:
    row: AttendanceDay | None = ctx.rows.get((emp.id, d))
    rules = _row_rules(row) if row is not None else rules_on(shift_for(emp, ctx.default), d)
    holiday = ctx.holidays.get(d)
    remote = ctx.remote.get((emp.id, d))
    leave_name, leave_half = ctx.leave.get((emp.id, d), (None, None))
    full_leave = leave_name is not None and leave_half is None
    day_type = "holiday" if holiday else ("working" if rules else "weekly_off")
    ci = row.check_in_at if row else None
    co = row.check_out_at if row else None

    worked = None
    if ci and co:
        worked = max(0, int((co - ci).total_seconds() // 60))
    elif ci and d == ctx.today:
        worked = max(0, int((ctx.now - ci).total_seconds() // 60))

    late_min = early_min = 0
    if rules and day_type == "working":
        if ci and leave_half != "first":  # a morning off isn't a late start
            after = _minutes(_local(ci).time()) - _minutes(rules.start)
            if after > rules.grace:
                late_min = after
        if co and ctx.left_early and leave_half != "second":
            before = _minutes(rules.end) - _minutes(_local(co).time())
            if before > rules.early:
                early_min = before

    if not _employed(emp, d):
        status = "not_employed"
    elif full_leave and day_type == "working":
        status = "on_leave"
    elif d > ctx.today:
        status = "upcoming"
    elif ci is None:
        if holiday:
            status = "holiday"
        elif not rules:
            status = "weekly_off"
        elif leave_name and d < ctx.today:
            status = "half_day"  # half a day of leave, nothing for the other half
        elif remote:
            status = "present"
        elif d == ctx.today:
            status = "not_checked_in"
        else:
            status = "absent"
    elif co is None:
        status = "working" if d == ctx.today else ("present" if remote else "missing_checkout")
    elif day_type != "working":
        status = "present"  # worked on a day off
    elif worked >= rules.full or remote or (leave_name and worked >= rules.half):
        status = "present"  # a half day of leave plus a half day worked is a full day
    elif worked >= rules.half or leave_name:
        status = "half_day"
    else:
        status = "absent"

    overtime_min = 0
    late_covered = False
    if rules and day_type == "working" and ci and co and worked is not None:
        overtime_min = max(0, worked - rules.full)
        if late_min > 0 and worked >= rules.full:
            late_covered = True

    return DayOut(
        date=d, day_type=day_type, holiday_name=holiday, status=status,
        check_in=_hhmm(ci), check_out=_hhmm(co), check_in_at=ci, check_out_at=co,
        check_in_network=row.check_in_network if row else None, check_out_network=row.check_out_network if row else None,
        remote=remote.value if remote else None,
        late=(late_min > 0) and not late_covered, late_minutes=late_min, late_covered=late_covered,
        left_early=early_min > 0, early_minutes=early_min,
        worked_minutes=worked, overtime_minutes=overtime_min,
        shift=rules.out() if rules and day_type == "working" else None,
        is_corrected=bool(row and row.is_corrected), note=row.note if row else None,
        has_pending_request=(emp.id, d) in ctx.pending,
        leave=leave_name, leave_half=leave_half,
    )


def summarise(days: list[DayOut]) -> Summary:
    today = org_today()
    counted = [d for d in days if d.status not in ("not_employed", "upcoming") and d.date <= today]  # planned leave isn't counted yet
    c = lambda s: sum(1 for d in counted if d.status == s)  # noqa: E731
    late_count = sum(1 for d in counted if d.late)
    return Summary(
        working_days=sum(1 for d in counted if d.day_type == "working"),
        on_leave=sum((0.5 if d.leave_half else 1.0) for d in counted if d.leave and d.day_type == "working"),
        present=c("present"), half_day=c("half_day"), absent=c("absent"), missing_checkout=c("missing_checkout"),
        late=late_count, late_covered=sum(1 for d in counted if d.late_covered),
        late_penalty_days=(late_count // 3) * 0.5,
        left_early=sum(1 for d in counted if d.left_early),
        remote=sum(1 for d in counted if d.remote and d.day_type == "working"),
        holidays=sum(1 for d in counted if d.day_type == "holiday"),
        weekly_offs=sum(1 for d in counted if d.day_type == "weekly_off"),
        worked_minutes=sum(d.worked_minutes or 0 for d in counted if d.status != "working"),
        overtime_minutes=sum(d.overtime_minutes for d in counted if d.status != "working"),
    )


# ---------------------------------------------------------------- who may see whom

MANAGE = "attendance.manage"


def relation(viewer: User, emp: Employee, db: Session | None = None) -> str | None:
    perms = viewer.permission_codes
    if viewer.employee_id == emp.id and "me.attendance" in perms:
        return "self"
    if MANAGE in perms:
        return "hr"
    if db is not None and APPROVE_HR in perms and approvals.goes_to_named(db, emp, MANAGE):
        return "approver"
    if "team.read" in perms and emp.reporting_manager_id == viewer.employee_id:
        return "manager"
    return None


def visible_employee(db: Session, viewer: User, employee_id: uuid.UUID) -> tuple[Employee, str]:
    emp = db.get(Employee, employee_id)
    rel = relation(viewer, emp, db) if emp else None
    if emp is None or rel is None:
        raise not_found("Employee not found.")
    return emp, rel


def month_for(db: Session, viewer: User, emp: Employee, rel: str, month: str | None) -> MonthOut:
    start, end = parse_month(month)
    ctx = load_context(db, [emp.id], start, end)
    days = [build_day(emp, d, ctx) for d in _dates(start, end)]
    return MonthOut(month=start.strftime("%Y-%m"), employee=emp_service.to_list_item(emp), days=days, summary=summarise(days),
                    can_edit=rel == "hr" and viewer.employee_id != emp.id)


def _people(db: Session, start: date, end: date) -> list[Employee]:
    stmt = select(Employee).where(
        staff(),
        or_(Employee.date_of_joining.is_(None), Employee.date_of_joining <= end),
        or_(Employee.employment_status == EmploymentStatus.active,
            and_(Employee.date_of_exit.is_not(None), Employee.date_of_exit >= start)),
    )
    return list(db.scalars(stmt.order_by(Employee.full_name)).unique().all())


def register(db: Session, viewer: User, d: date) -> list[RegisterRow]:
    people = [e for e in _people(db, d, d) if _employed(e, d)]
    ctx = load_context(db, [e.id for e in people], d, d)
    return [RegisterRow(employee=emp_service.to_list_item(e), day=build_day(e, d, ctx)) for e in people]


def report(db: Session, viewer: User, month: str | None) -> tuple[str, list[ReportRow]]:
    start, end = parse_month(month)
    people = _people(db, start, end)
    ctx = load_context(db, [e.id for e in people], start, end)
    rows = [ReportRow(employee=emp_service.to_list_item(e), summary=summarise([build_day(e, d, ctx) for d in _dates(start, end)]))
            for e in people]
    return start.strftime("%Y-%m"), rows


def report_csv(month: str, rows: list[ReportRow]) -> str:
    out = io.StringIO()
    w = csv_safe.writer(out)
    w.writerow(["Employee ID", "Name", "Department", "Working days", "Present", "Half days", "On leave", "Absent", "Missing check-out",
                "Late", "Late penalty (days)", "Left early", "Remote days", "Holidays", "Hours in office", "Overtime (h)"])
    for r in rows:
        s, e = r.summary, r.employee
        w.writerow([e.employee_id, e.full_name, e.department.name if e.department else "", s.working_days, s.present,
                    s.half_day, s.on_leave, s.absent, s.missing_checkout, s.late, s.late_penalty_days, s.left_early, s.remote, s.holidays,
                    f"{s.worked_minutes / 60:.1f}", f"{s.overtime_minutes / 60:.1f}"])
    return out.getvalue()


# ---------------------------------------------------------------- check-in and check-out

def _approved_remote(db: Session, emp_id: uuid.UUID, d: date) -> RequestKind | None:
    return db.scalar(select(AttendanceRequest.kind).where(
        AttendanceRequest.employee_id == emp_id, AttendanceRequest.status == RequestStatus.approved,
        AttendanceRequest.kind == RequestKind.work_from_home, AttendanceRequest.start_date <= d, AttendanceRequest.end_date >= d).limit(1))


def today_view(db: Session, user: User, ip: IPAddress | None) -> TodayOut:
    emp = user.employee
    today = org_today()
    ctx = load_context(db, [emp.id], today, today)
    day = build_day(emp, today, ctx)
    net = match_network(db, ip)
    allowed = net is not None or day.remote == RequestKind.work_from_home.value
    starts_on = emp.date_of_joining if emp.date_of_joining and emp.date_of_joining > today else None
    first_day = build_day(emp, starts_on, load_context(db, [emp.id], starts_on, starts_on)) if starts_on else None
    return TodayOut(
        day=day, network=NetworkCheck(ip=str(ip) if ip else None, network=net.name if net else None, allowed=allowed),
        can_check_in=day.check_in is None and day.status != "not_employed",
        # Not before the joining date, even if HR moved the date after a check-in (20 Nov 2026).
        can_check_out=day.check_in is not None and day.status != "not_employed", left_early_enabled=ctx.left_early,
        starts_on=starts_on, first_day=first_day,
    )


def _verify(db: Session, user: User, ip: IPAddress | None, today: date, action: str, meta: RequestMeta) -> tuple[str, AttendanceMode]:
    net = match_network(db, ip)
    if net is not None:
        return net.name, AttendanceMode.office
    remote = _approved_remote(db, user.employee_id, today)
    if remote is not None:
        return KIND_LABELS[remote], AttendanceMode.remote
    audit.record(db, "attendance.rejected", actor_id=user.id, meta=meta, entity_type="attendance", entity_id=user.employee_id,
                 details={"employee_id": user.employee.employee_code, "action": action, "ip": str(ip) if ip else None})
    db.commit()
    raise forbidden(
        "not_office_network",
        f"You can {action.replace('_', ' ')} only from the office network. This connection ({ip or 'unknown address'}) "
        "isn’t one of the office networks. If you are in the office, tell HR; otherwise request a correction.",
    )


def check_in(db: Session, user: User, ip: IPAddress | None, meta: RequestMeta) -> TodayOut:
    emp = user.employee
    today = org_today()
    if not _employed(emp, today):
        raise conflict("not_employed", "Your attendance starts on your joining date.")
    row = db.scalar(select(AttendanceDay).where(AttendanceDay.employee_id == emp.id, AttendanceDay.work_date == today)
                    .with_for_update())
    if row is not None and row.check_in_at is not None:
        raise conflict("already_checked_in", f"You checked in at {_hhmm(row.check_in_at)}.")
    network, mode = _verify(db, user, ip, today, "check_in", meta)
    if row is None:
        row = AttendanceDay(employee_id=emp.id, work_date=today)
        _snapshot(row, None if today in _holiday_dates(db, today) else rules_on(shift_for(emp, default_shift(db)), today))
        db.add(row)
    row.check_in_at = _now_utc()
    row.check_in_ip = str(ip) if ip else None
    row.check_in_network = network
    row.mode = mode
    audit.record(db, "attendance.check_in", actor_id=user.id, meta=meta, entity_type="attendance", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "network": network, "ip": row.check_in_ip})
    from app.services import leave as leave_service  # leave imports attendance; import here to avoid a cycle

    leave_service.return_on_check_in(db, user)  # checking in on an approved leave day gives the leave back
    try:
        db.commit()
    except IntegrityError:  # a second tab checked in at the same moment
        db.rollback()
        raise conflict("already_checked_in", "You’ve already checked in.") from None
    return today_view(db, user, ip)


def _holiday_dates(db: Session, d: date) -> set:
    return set(db.scalars(select(Holiday.date).where(Holiday.date == d)).all())


def check_out(db: Session, user: User, ip: IPAddress | None, meta: RequestMeta) -> TodayOut:
    emp = user.employee
    today = org_today()
    row = db.scalar(select(AttendanceDay).where(AttendanceDay.employee_id == emp.id, AttendanceDay.work_date == today)
                    .with_for_update())
    if row is None or row.check_in_at is None:
        raise conflict("not_checked_in", "Check in first.")
    network, _ = _verify(db, user, ip, today, "check_out", meta)
    now = _now_utc()
    if now <= row.check_in_at:
        raise conflict("too_soon", "Check-out must be after check-in.")
    row.check_out_at = now
    row.check_out_ip = str(ip) if ip else None
    row.check_out_network = network
    audit.record(db, "attendance.check_out", actor_id=user.id, meta=meta, entity_type="attendance", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "network": network, "ip": row.check_out_ip})
    db.commit()
    return today_view(db, user, ip)


# ---------------------------------------------------------------- requests

def _active_manager(db: Session, emp: Employee) -> User | None:
    if not emp.reporting_manager_id:
        return None
    mgr = db.scalar(select(User).where(User.employee_id == emp.reporting_manager_id, User.is_active.is_(True)))
    if (
        mgr
        and mgr.employee
        and mgr.employee.employment_status == EmploymentStatus.active
        and "team.approve" in mgr.permission_codes
        and mgr.employee_id != emp.id
    ):
        return mgr
    return None


def can_review(db: Session, viewer: User, req: AttendanceRequest) -> bool:
    if req.status not in (RequestStatus.pending, RequestStatus.manager_approved):
        return False
    if viewer.employee_id == req.employee_id:
        return False
    if approvals.goes_to_named(db, req.employee, MANAGE):
        return approvals.is_hr_request_approver(db, viewer)
    mode = getattr(req, "approver_mode", "either") or "either"
    if mode == "manager_only":
        mgr = _active_manager(db, req.employee)
        if mgr is not None:
            return viewer.id == mgr.id
        return MANAGE in viewer.permission_codes
    if mode == "hr_only":
        return MANAGE in viewer.permission_codes
    return approvals.can_decide(db, viewer, req.employee, MANAGE, status=req.status.value)


def request_out(db: Session, req: AttendanceRequest, viewer: User) -> RequestOut:
    reviewer = None
    if req.reviewer_id:
        reviewer = db.scalar(select(Employee.full_name).join(User, User.employee_id == Employee.id).where(User.id == req.reviewer_id))
    manager = None
    if req.manager_id:
        manager = db.scalar(select(Employee.full_name).join(User, User.employee_id == Employee.id).where(User.id == req.manager_id))
    return RequestOut(
        id=req.id, kind=req.kind, start_date=req.start_date, end_date=req.end_date,
        check_in_time=_hhmm(req.check_in_time), check_out_time=_hhmm(req.check_out_time), reason=req.reason,
        status=req.status, created_at=req.created_at, reviewed_by=reviewer, reviewed_at=req.reviewed_at,
        review_note=req.review_note,
        manager_id=req.manager_id, manager_name=manager, manager_action_at=req.manager_action_at, manager_note=req.manager_note,
        employee=emp_service.to_list_item(req.employee),
        can_review=can_review(db, viewer, req),
        can_cancel=req.status in (RequestStatus.pending, RequestStatus.manager_approved) and req.employee_id == viewer.employee_id,
        document_name=req.document_name,
        document_size=req.document_size,
    )


def my_requests(db: Session, user: User) -> list[RequestOut]:
    rows = db.scalars(select(AttendanceRequest).where(AttendanceRequest.employee_id == user.employee_id)
                      .order_by(AttendanceRequest.created_at.desc()).limit(100)).unique().all()
    return [request_out(db, r, user) for r in rows]


def _parallel_deciders(db: Session, emp: Employee) -> list[User]:
    """Both the reporting manager (if active with team.approve) and HR deciders; HR's own goes to named approver."""
    if approvals.goes_to_named(db, emp, MANAGE):
        return approvals.hr_deciders(db, emp, MANAGE)
    seen: dict[uuid.UUID, User] = {}
    mgr = _active_manager(db, emp)
    if mgr:
        seen[mgr.id] = mgr
    for u in approvals.hr_deciders(db, emp, MANAGE):
        seen.setdefault(u.id, u)
    return list(seen.values())


def _request_deciders(db: Session, emp: Employee, mode: str) -> list[User]:
    """Who to notify/email for a request based on its approver_mode."""
    if approvals.goes_to_named(db, emp, MANAGE):
        return approvals.hr_deciders(db, emp, MANAGE)
    if mode == "manager_only":
        mgr = _active_manager(db, emp)
        return [mgr] if mgr else approvals.hr_deciders(db, emp, MANAGE)
    if mode == "hr_only":
        return approvals.hr_deciders(db, emp, MANAGE)
    return _parallel_deciders(db, emp)


def _contact(emp: Employee | None) -> str | None:
    if emp is None:
        return None
    return emp.work_email or emp.personal_email


def timesheet_locked(db: Session, employee: Employee, day: date) -> bool:
    """True when corrections for this day are locked by an approved timesheet (monthly from Jan 2027)."""
    from app.services import monthly_timesheets as mts

    if day >= mts.SWITCHOVER_DATE:
        return mts.is_month_approved(db, employee.id, day.replace(day=1))
    return db.scalar(select(Timesheet.id).where(
        Timesheet.employee_id == employee.id, Timesheet.work_date == day,
        Timesheet.status == TimesheetStatus.approved).limit(1)) is not None


def create_request(db: Session, user: User, data: RequestIn, meta: RequestMeta) -> tuple[AttendanceRequest, list[OutgoingEmail]]:
    emp = user.employee
    today = org_today()
    if emp.date_of_joining and data.start_date < emp.date_of_joining:
        raise bad_request("invalid_date", "That’s before your joining date.", {"start_date": "Before your joining date."})
    if data.kind == RequestKind.correction:
        if data.start_date > today:
            raise bad_request("invalid_date", "You can correct only today or earlier.", {"start_date": "Choose today or earlier."})
        if data.start_date < _prev_month_start(today):
            raise bad_request("invalid_date", "Corrections are allowed for the current or previous month only. Ask HR for older days.",
                              {"start_date": "Current or previous month only."})
        if timesheet_locked(db, emp, data.start_date):
            raise conflict("timesheet_approved", "This month’s timesheet is approved. Ask HR to correct it.",
                           {"start_date": "Timesheet is approved."})
        row = db.scalar(select(AttendanceDay).where(AttendanceDay.employee_id == emp.id, AttendanceDay.work_date == data.start_date))
        if data.check_in_time is None and (row is None or row.check_in_at is None):
            raise bad_request("check_in_needed", "There’s no check-in that day, so give the check-in time too.",
                              {"check_in_time": "Needed for this day."})
        clash = db.scalar(select(AttendanceRequest.id).where(
            AttendanceRequest.employee_id == emp.id, AttendanceRequest.kind == RequestKind.correction,
            AttendanceRequest.status == RequestStatus.pending, AttendanceRequest.start_date == data.start_date))
    else:
        if data.kind == RequestKind.work_from_home:
            if not settings_service.get(db, "attendance").get("allow_wfh_requests", False):
                raise forbidden("wfh_disabled", "Work from home requests are currently switched off.")
            if data.end_date != data.start_date:
                raise bad_request("invalid_date", "Work from home requests cover one date only.", {"end_date": "One date only."})
        elif data.kind == RequestKind.on_duty and data.end_date != data.start_date:
            raise bad_request("invalid_date", "Client site requests cover one date only.", {"end_date": "One date only."})
        if data.start_date < today - timedelta(days=REMOTE_DAYS_BACK) or data.end_date > today + timedelta(days=REMOTE_DAYS_AHEAD):
            raise bad_request("invalid_date", f"Choose dates from {REMOTE_DAYS_BACK} days ago to {REMOTE_DAYS_AHEAD} days ahead.",
                              {"start_date": "Outside the allowed dates."})
        clash = db.scalar(select(AttendanceRequest.id).where(
            AttendanceRequest.employee_id == emp.id, AttendanceRequest.kind.in_(REMOTE),
            AttendanceRequest.status.in_((RequestStatus.pending, RequestStatus.approved)),
            AttendanceRequest.start_date <= data.end_date, AttendanceRequest.end_date >= data.start_date))
    if clash:
        raise conflict("request_exists", "You already have a request covering that date.", {"start_date": "Already requested."})
    approver_mode = settings_service.get(db, "attendance").get("request_approver", "either")
    req = AttendanceRequest(employee_id=emp.id, kind=data.kind, start_date=data.start_date, end_date=data.end_date,
                            check_in_time=data.check_in_time, check_out_time=data.check_out_time, reason=data.reason,
                            approver_mode=approver_mode)
    db.add(req)
    db.flush()
    audit.record(db, "attendance.request.created", actor_id=user.id, meta=meta, entity_type="attendance", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "kind": data.kind.value, "from": data.start_date.isoformat(),
                          "to": data.end_date.isoformat()})
    kind_label = KIND_LABELS[data.kind].lower()
    when = notif.short_date_range(data.start_date, data.end_date)
    named = approvals.goes_to_named(db, emp, MANAGE)
    emails: list[OutgoingEmail] = []
    seen_addrs: set[str] = set()
    for approver_user in _request_deciders(db, emp, approver_mode):
        if named:
            link = "/approvals"
        elif approver_user.employee_id == emp.reporting_manager_id and MANAGE not in approver_user.permission_codes:
            link = "/team/approvals"
        else:
            link = "/hr/attendance"
        notif.notify(
            db,
            approver_user.id,
            "attendance_request_created",
            "attendance",
            f"{emp.full_name} requested {kind_label} for {when}",
            link=link,
            entity=("attendance_request", req.id),
            actor_id=user.id,
        )
        addr = _contact(approver_user.employee)
        if addr and addr.lower() not in seen_addrs:
            seen_addrs.add(addr.lower())
            emails.append(queue_email(
                db, to=addr, template="attendance_request_created", related_user_id=approver_user.id,
                context={"full_name": approver_user.employee.full_name if approver_user.employee else "Approver",
                         "employee_name": emp.full_name, "employee_code": emp.employee_code,
                         "kind_label": kind_label, "when": when, "reason": data.reason},
            ))
    db.commit()
    db.refresh(req)
    return req, emails


def get_request(db: Session, viewer: User, req_id: uuid.UUID) -> AttendanceRequest:
    req = db.get(AttendanceRequest, req_id)
    if req is None or relation(viewer, req.employee, db) is None:
        raise not_found("Request not found.")
    return req


def review_queue(db: Session, viewer: User, status: str | None, hr_only: bool = False) -> list[RequestOut]:
    """HR: everyone but themselves. The named approver (without HR access): HR's own requests only."""
    stmt = select(AttendanceRequest).join(AttendanceRequest.employee).where(AttendanceRequest.employee_id != viewer.employee_id)
    if status == "pending":
        stmt = stmt.where(AttendanceRequest.status.in_((RequestStatus.pending, RequestStatus.manager_approved)))
    elif status:
        stmt = stmt.where(AttendanceRequest.status == RequestStatus(status))
    order = AttendanceRequest.created_at.asc() if status == "pending" else AttendanceRequest.updated_at.desc()
    rows = db.scalars(stmt.order_by(order).limit(300)).unique().all()
    if hr_only or MANAGE not in viewer.permission_codes:
        rows = [r for r in rows if approvals.goes_to_named(db, r.employee, MANAGE)]
    return [request_out(db, r, viewer) for r in rows]


def pending_count(db: Session, viewer: User) -> int:
    if MANAGE not in viewer.permission_codes:
        return len(review_queue(db, viewer, "pending"))
    return db.scalar(select(func.count(AttendanceRequest.id)).where(
        AttendanceRequest.status.in_((RequestStatus.pending, RequestStatus.manager_approved)),
        AttendanceRequest.employee_id != viewer.employee_id)) or 0


def _upsert_row(db: Session, emp: Employee, d: date) -> AttendanceDay:
    row = db.scalar(select(AttendanceDay).where(AttendanceDay.employee_id == emp.id, AttendanceDay.work_date == d).with_for_update())
    if row is None:
        row = AttendanceDay(employee_id=emp.id, work_date=d)
        _snapshot(row, None if d in _holiday_dates(db, d) else rules_on(shift_for(emp, default_shift(db)), d))
        db.add(row)
    return row


def _set_times(row: AttendanceDay, d: date, ci: time | None, co: time | None, *, clear_missing: bool, label: str) -> None:
    new_in = _at(d, ci) if ci else (None if clear_missing else row.check_in_at)
    new_out = _at(d, co) if co else (None if clear_missing else row.check_out_at)
    if new_out and not new_in:
        raise bad_request("check_in_needed", "Add a check-in time before a check-out time.", {"check_in_time": "Needed."})
    if new_in and new_out and new_out <= new_in:
        raise bad_request("invalid_times", "Check-out must be after check-in.", {"check_out_time": "Must be after check-in."})
    if ci or clear_missing:
        row.check_in_at = new_in
        row.check_in_network = label if new_in else None
        row.check_in_ip = None
    if co or clear_missing:
        row.check_out_at = new_out
        row.check_out_network = label if new_out else None
        row.check_out_ip = None
    row.is_corrected = True


def review(db: Session, viewer: User, req: AttendanceRequest, approve: bool, note: str | None, meta: RequestMeta) -> list[OutgoingEmail]:
    db.scalar(select(AttendanceRequest.id).where(AttendanceRequest.id == req.id).with_for_update())
    db.refresh(req)
    if not can_review(db, viewer, req):
        if req.status not in (RequestStatus.pending, RequestStatus.manager_approved):
            raise conflict("already_reviewed", "This request has already been dealt with.")
        raise forbidden("cannot_review", "You can’t review this request.")
    if not approve and not note:
        raise bad_request("note_required", "Say why you’re rejecting it.", {"note": "Add a short reason."})

    kind_label = KIND_LABELS[req.kind].lower()
    when = notif.short_date_range(req.start_date, req.end_date)

    if approve and req.kind == RequestKind.correction:
        if _payroll_finalized(db, req.start_date):
            raise conflict("payroll_finalized", "Payroll for this month is finalised. Reopen it first.")
        row = _upsert_row(db, req.employee, req.start_date)
        _set_times(row, req.start_date, req.check_in_time, req.check_out_time, clear_missing=False, label="Correction")
        row.note = f"Correction approved: {req.reason}"[:500]
    req.status = RequestStatus.approved if approve else RequestStatus.rejected
    req.reviewer_id = viewer.id
    req.reviewed_at = _now_utc()
    req.review_note = note
    audit.record(db, f"attendance.request.{'approved' if approve else 'rejected'}", actor_id=viewer.id, meta=meta,
                 entity_type="attendance", entity_id=req.employee_id,
                 details={"employee_id": req.employee.employee_code, "kind": req.kind.value, "from": req.start_date.isoformat(),
                          "to": req.end_date.isoformat(), "note": note})
    notif.notify(
        db,
        notif.active_user_id(req.employee),
        "attendance_request_approved" if approve else "attendance_request_rejected",
        "attendance",
        f"Your {kind_label} request for {when} was {'approved' if approve else 'not approved'}",
        link="/me/attendance",
        entity=("attendance_request", req.id),
        actor_id=viewer.id,
    )
    named = approvals.goes_to_named(db, req.employee, MANAGE)
    verb = "approved" if approve else "rejected"
    for other in _request_deciders(db, req.employee, getattr(req, "approver_mode", "either") or "either"):
        if other.id == viewer.id:
            continue
        link = "/approvals" if named else (
            "/team/approvals" if other.employee_id == req.employee.reporting_manager_id and MANAGE not in other.permission_codes else "/hr/attendance"
        )
        notif.notify(
            db,
            other.id,
            f"attendance_request_{verb}",
            "attendance",
            f"{req.employee.full_name}'s {kind_label} request for {when} was {verb}",
            link=link,
            entity=("attendance_request", req.id),
            actor_id=viewer.id,
        )
    emails: list[OutgoingEmail] = []
    emp_addr = _contact(req.employee)
    if emp_addr and req.employee_id != viewer.employee_id:
        emails.append(queue_email(
            db, to=emp_addr,
            template="attendance_request_approved" if approve else "attendance_request_rejected",
            related_user_id=notif.active_user_id(req.employee),
            context={"full_name": req.employee.full_name, "kind_label": kind_label, "when": when, "note": note or ""},
        ))
    db.commit()
    return emails


def attach_document(db: Session, user: User, req: AttendanceRequest, data: bytes, filename: str, meta: RequestMeta) -> None:
    if req.employee_id != user.employee_id:
        raise forbidden()
    if req.status not in (RequestStatus.pending, RequestStatus.manager_approved):
        raise conflict("closed", "You can’t add a document to this request any more.")
    limit = get_settings().max_upload_mb * 1024 * 1024
    if len(data) > limit:
        raise bad_request("file_too_large", "The file is too large.",
                          {"file": f"Files can be up to {get_settings().max_upload_mb} MB."})
    sniffed = emp_service._sniff(data)
    if sniffed is None:
        raise bad_request("unsupported_file", "Upload a PDF, JPG or PNG.", {"file": "Upload a PDF, JPG or PNG."})
    ctype, ext = sniffed
    old = req.document_key
    req.document_key = storage.save(data, f"attendance/{req.employee_id}", ext)
    req.document_name = emp_service._safe_filename(filename or f"document.{ext}")[:255]
    req.document_type = ctype
    req.document_size = len(data)
    audit.record(db, "attendance.request.document_added", actor_id=user.id, meta=meta, entity_type="attendance",
                 entity_id=req.employee_id, details={"employee_id": req.employee.employee_code, "file": req.document_name})
    db.commit()
    if old:
        storage.delete(old)


def get_document(db: Session, viewer: User, req: AttendanceRequest) -> tuple[bytes, str, str]:
    if not req.document_key:
        raise not_found("No document.")
    audit.record(db, "attendance.request.document_downloaded", actor_id=viewer.id, entity_type="attendance",
                 entity_id=req.employee_id, details={"employee_id": req.employee.employee_code, "file": req.document_name})
    db.commit()
    return storage.read(req.document_key), req.document_type or "application/octet-stream", req.document_name or "document"


def cancel_request(db: Session, user: User, req: AttendanceRequest, meta: RequestMeta) -> None:
    if req.employee_id != user.employee_id:
        raise forbidden()
    if req.status != RequestStatus.pending:
        raise conflict("already_reviewed", "This request has already been dealt with.")
    req.status = RequestStatus.cancelled
    audit.record(db, "attendance.request.cancelled", actor_id=user.id, meta=meta, entity_type="attendance",
                 entity_id=req.employee_id, details={"employee_id": req.employee.employee_code, "kind": req.kind.value})
    db.commit()


def edit_day(db: Session, actor: User, emp: Employee, rel: str, d: date, data: DayEditIn, meta: RequestMeta) -> None:
    if rel != "hr" or actor.employee_id == emp.id:
        raise forbidden("self_change_not_allowed" if actor.employee_id == emp.id else "forbidden",
                        "Another HR admin has to correct your own attendance." if actor.employee_id == emp.id else
                        "You don't have access to this.")
    if d > org_today():
        raise bad_request("invalid_date", "You can only correct today or earlier.")
    if not _employed(emp, d):
        raise bad_request("invalid_date", "They weren’t employed on that day.")
    if _payroll_finalized(db, d):
        raise conflict("payroll_finalized", "Payroll for this month is finalised. Reopen it first.")
    row = _upsert_row(db, emp, d)
    before = f"{_hhmm(row.check_in_at) or '-'} to {_hhmm(row.check_out_at) or '-'}"
    _set_times(row, d, data.check_in_time, data.check_out_time, clear_missing=True, label="Corrected by HR")
    row.note = data.note
    after = f"{_hhmm(row.check_in_at) or '-'} to {_hhmm(row.check_out_at) or '-'}"
    audit.record(db, "attendance.day.corrected", actor_id=actor.id, meta=meta, entity_type="attendance", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "date": d.isoformat(), "before": before, "after": after,
                          "note": data.note})
    db.commit()


def summary_counts(db: Session, viewer: User) -> dict:
    today = org_today()
    rows = register(db, viewer, today)
    in_now = sum(1 for r in rows if r.day.check_in)
    expected = sum(1 for r in rows if r.day.day_type == "working")
    return {
        "date": today, "expected": expected, "checked_in": in_now,
        "late": sum(1 for r in rows if r.day.late),
        "not_checked_in": sum(1 for r in rows if r.day.status == "not_checked_in"),
        "remote": sum(1 for r in rows if r.day.remote),
        "pending_requests": pending_count(db, viewer),
    }

