"""Leave: HR-defined leave types, balances kept as a ledger, applications and single-level approval.

Nothing about the policy is built in. Each leave type carries its own settings (days per year, how
they are credited, pro-rating, carry forward, half days, whether weekly offs and holidays count,
negative balances, backdating, documents, who it applies to). This module only applies them.

Workflow:
- The employee applies. HR approves or rejects (a reason is needed to reject); HR's own requests go
  to the person the System Admin names (see services/approvals.py). Nobody decides their own.
  Days are deducted from the balance on approval; requests waiting count as "booked".
- A waiting request can be cancelled by the employee. An approved leave that hasn't started can be
  cancelled by the employee or HR, and its days are refunded. Once it has started, HR cancels the
  remaining days.
- Credits, carry forward and lapses are added automatically (hourly job, and on reading a balance).
Every balance change takes a per-person-and-type lock so two approvals can't overspend.
"""

import io
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core import csv_safe, storage
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.core.permissions import APPROVE_HR
from app.models import (
    CarryForward,
    CreditMethod,
    Employee,
    EmploymentStatus,
    HalfDay,
    Holiday,
    LeaveLedger,
    LeaveRequest,
    LeaveStatus,
    LeaveType,
    LedgerKind,
    User,
)
from app.schemas.leave import (
    AdjustIn,
    ApplyIn,
    BalanceOut,
    CalendarLeave,
    CalendarRow,
    DayOff,
    EmployeeLeaveOut,
    LeaveRequestOut,
    LeaveSettingsOut,
    LeaveSummary,
    LeaveTypeIn,
    LeaveTypeOut,
    LeaveTypePatch,
    LedgerOut,
    MyLeaveOut,
    OffColleague,
    PreviewOut,
    ReportRow,
    ReviewContext,
)
from app.services import approvals, audit
from app.services import attendance as att
from app.services import employees as emp_service
from app.services import notifications as notif
from app.services import settings as settings_service
from app.services.audit import RequestMeta
from app.services.email import OutgoingEmail, queue_email
from app.services.staff import staff

ZERO = Decimal("0")
OPEN = (LeaveStatus.pending, LeaveStatus.manager_approved, LeaveStatus.approved)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _d(v) -> Decimal:
    return Decimal(v or 0).quantize(Decimal("0.01"))


def _opt(v) -> Decimal | None:
    return None if v is None else _d(v)


def _half_round(v: Decimal) -> Decimal:
    return (v * 2).quantize(Decimal("1"), rounding=ROUND_HALF_UP) / 2


def fmt_days(v: Decimal) -> str:
    v = v.normalize()
    s = format(v, "f")
    return f"{s} day" if v == 1 else f"{s} days"


# ---------------------------------------------------------------- leave year

def start_month(db: Session) -> int:
    return int(settings_service.get(db, "leave")["year_start_month"])


def year_of(d: date, sm: int) -> int:
    return d.year if d.month >= sm else d.year - 1


def year_range(y: int, sm: int) -> tuple[date, date]:
    start = date(y, sm, 1)
    end = date(y + 1, sm, 1) - timedelta(days=1)
    return start, end


def _months(start: date, end: date):
    """First day of every month from start's month to end's month."""
    m = start.replace(day=1)
    while m <= end:
        yield m
        m = (m.replace(day=28) + timedelta(days=4)).replace(day=1)


def settings_view(db: Session) -> LeaveSettingsOut:
    # Automatic credits don't fix the year (they are redone); real leave or HR adjustments do.
    used = db.scalar(select(LeaveRequest.id).limit(1)) is not None or db.scalar(select(LeaveLedger.id).where(
        LeaveLedger.kind.in_((LedgerKind.adjustment, LedgerKind.leave, LedgerKind.refund))).limit(1)) is not None
    return LeaveSettingsOut(year_start_month=start_month(db), can_change_year=not used)


def put_settings(db: Session, year_start_month: int, actor: User, meta: RequestMeta) -> LeaveSettingsOut:
    view = settings_view(db)
    if year_start_month == view.year_start_month:
        return view
    if not view.can_change_year:
        raise conflict("year_locked", "The leave year can’t change once leave has been taken or balances adjusted.")
    db.query(LeaveLedger).filter(LeaveLedger.kind.in_((LedgerKind.credit, LedgerKind.carry_forward, LedgerKind.lapse))) \
        .delete(synchronize_session=False)
    settings_service.put(db, "leave", {"year_start_month": year_start_month}, actor, meta)
    credit_everyone(db)  # credits again for the new leave year
    return settings_view(db)


# ---------------------------------------------------------------- leave types

def type_out(lt: LeaveType, in_use: bool = False) -> LeaveTypeOut:
    return LeaveTypeOut(
        id=lt.id, name=lt.name, code=lt.code, color=lt.color, description=lt.description, is_paid=lt.is_paid,
        credit_method=lt.credit_method, next_credit_method=lt.next_credit_method,
        next_credit_from_year=lt.next_credit_from_year, annual_days=_opt(lt.annual_days), prorate_on_joining=lt.prorate_on_joining,
        carry_forward=lt.carry_forward, carry_forward_cap=_opt(lt.carry_forward_cap), allow_half_day=lt.allow_half_day,
        count_non_working_days=lt.count_non_working_days, allow_negative=lt.allow_negative, backdate_days=lt.backdate_days,
        min_notice_days=lt.min_notice_days, document_after_days=_opt(lt.document_after_days),
        employment_types=lt.employment_types, is_active=lt.is_active, in_use=in_use,
    )


def list_types(db: Session) -> list[LeaveTypeOut]:
    used = set(db.scalars(select(LeaveLedger.leave_type_id).distinct()).all()) | set(
        db.scalars(select(LeaveRequest.leave_type_id).distinct()).all())
    return [type_out(t, t.id in used) for t in db.scalars(select(LeaveType).order_by(LeaveType.position, LeaveType.name)).all()]


def _check_unique(db: Session, data: LeaveTypeIn, exclude: uuid.UUID | None = None) -> None:
    for field, label in (("name", "name"), ("code", "short code")):
        if getattr(data, field) is None:
            continue
        q = select(LeaveType.id).where(func.lower(getattr(LeaveType, field)) == getattr(data, field).lower())
        if exclude:
            q = q.where(LeaveType.id != exclude)
        if db.scalar(q):
            raise conflict("leave_type_exists", f"Another leave type already uses that {label}.", {field: "Already used."})


_POLICY_FIELDS = ("name", "code", "color", "description", "is_paid", "credit_method", "annual_days", "prorate_on_joining",
                  "carry_forward", "carry_forward_cap", "allow_half_day", "count_non_working_days", "allow_negative",
                  "backdate_days", "min_notice_days", "document_after_days", "employment_types")


def _code_for(db: Session, name: str, exclude: uuid.UUID | None = None) -> str:
    """An internal code made from the name ("Sick leave" → SL), kept unique (SL2, SL3…). HR never sees it."""
    words = re.findall(r"[A-Za-z0-9]+", name)
    base = ("".join(w[0] for w in words) or "LT").upper()[:6]
    q = select(func.lower(LeaveType.code))
    if exclude:
        q = q.where(LeaveType.id != exclude)
    taken = set(db.scalars(q).all())
    code, n = base, 1
    while code.lower() in taken:
        n += 1
        code = f"{base}{n}"
    return code


def _plain(v):
    if hasattr(v, "value"):
        return v.value
    if isinstance(v, Decimal):
        return str(v.normalize())
    if isinstance(v, list):
        return [_plain(x) for x in v]
    return v


# Leave-type colours: a categorical set validated for colour blindness; each new type takes the next unused one.
TYPE_COLORS = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948")


def _next_color(db: Session) -> str:
    used = set(db.scalars(select(LeaveType.color)).all())
    return next((c for c in TYPE_COLORS if c not in used), TYPE_COLORS[len(used) % len(TYPE_COLORS)])


def create_type(db: Session, data: LeaveTypeIn, actor: User, meta: RequestMeta) -> LeaveTypeOut:
    _check_unique(db, data)
    if data.color is None:
        data = data.model_copy(update={"color": _next_color(db)})
    if data.code is None:
        data = data.model_copy(update={"code": _code_for(db, data.name)})
    lt = LeaveType(position=(db.scalar(select(func.max(LeaveType.position))) or 0) + 1)
    for f in _POLICY_FIELDS:
        setattr(lt, f, getattr(data, f) if f != "employment_types" else _plain(data.employment_types))
    db.add(lt)
    db.flush()
    audit.record(db, "leave.type.created", actor_id=actor.id, meta=meta, entity_type="leave_type", entity_id=lt.id,
                 details={f: _plain(getattr(data, f)) for f in _POLICY_FIELDS})
    db.commit()
    credit_everyone(db)
    return type_out(lt)


def update_type(db: Session, type_id: uuid.UUID, data: LeaveTypePatch, actor: User, meta: RequestMeta) -> LeaveTypeOut:
    lt = db.get(LeaveType, type_id)
    if lt is None:
        raise not_found("Leave type not found.")
    _check_unique(db, data, exclude=lt.id)
    changes = {}
    for f in (*_POLICY_FIELDS, "is_active"):
        if f == "credit_method" and data.credit_method_from_next_year and data.credit_method != lt.credit_method:
            target_year = year_of(att.org_today(), start_month(db)) + 1
            if lt.next_credit_method != data.credit_method or lt.next_credit_from_year != target_year:
                changes["next_credit_method"] = [_plain(lt.next_credit_method), _plain(data.credit_method)]
                changes["next_credit_from_year"] = [lt.next_credit_from_year, target_year]
                lt.next_credit_method = data.credit_method
                lt.next_credit_from_year = target_year
            continue
        new = getattr(data, f)
        if f in ("color", "code") and new is None:
            continue
        new = _plain(new) if f == "employment_types" else new
        if _plain(getattr(lt, f)) != _plain(new):
            changes[f] = [_plain(getattr(lt, f)), _plain(new)]
            setattr(lt, f, new)
        if f == "credit_method" and not data.credit_method_from_next_year and lt.next_credit_method is not None:
            lt.next_credit_method = None
            lt.next_credit_from_year = None
    if changes:
        audit.record(db, "leave.type.updated", actor_id=actor.id, meta=meta, entity_type="leave_type", entity_id=lt.id,
                     details={"name": lt.name, "changes": changes})
        db.commit()
        credit_everyone(db)
    return type_out(lt)


def eligible(lt: LeaveType, emp: Employee) -> bool:
    if not lt.employment_types:
        return True
    return emp.employment_type is not None and emp.employment_type.value in lt.employment_types


# ---------------------------------------------------------------- the ledger

def _lock(db: Session, emp_id: uuid.UUID, type_id: uuid.UUID) -> None:
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"leave:{emp_id}:{type_id}"))))


def _add_auto(db: Session, emp_id, type_id, year: int, kind: LedgerKind, days: Decimal, period: str, note: str) -> None:
    """Insert an automatic entry once; a second attempt for the same period does nothing."""
    db.execute(pg_insert(LeaveLedger).values(
        id=uuid.uuid4(), employee_id=emp_id, leave_type_id=type_id, leave_year=year, kind=kind, days=days, period=period,
        note=note,
    ).on_conflict_do_nothing(index_elements=["employee_id", "leave_type_id", "period"],
                             index_where=LeaveLedger.period.is_not(None)))


def _sum(db: Session, emp_id, type_id, year: int, *kinds: LedgerKind) -> Decimal:
    q = select(func.coalesce(func.sum(LeaveLedger.days), 0)).where(
        LeaveLedger.employee_id == emp_id, LeaveLedger.leave_type_id == type_id, LeaveLedger.leave_year == year)
    if kinds:
        q = q.where(LeaveLedger.kind.in_(kinds))
    return _d(db.scalar(q))


def _booked(db: Session, emp_id, type_id, year: int, exclude: uuid.UUID | None = None) -> Decimal:
    q = select(func.coalesce(func.sum(LeaveRequest.days), 0)).where(
        LeaveRequest.employee_id == emp_id, LeaveRequest.leave_type_id == type_id, LeaveRequest.leave_year == year,
        LeaveRequest.status.in_((LeaveStatus.pending, LeaveStatus.manager_approved)))
    if exclude:
        q = q.where(LeaveRequest.id != exclude)
    return _d(db.scalar(q))


def _effective_month(d: date) -> date:
    """Someone joining by the 15th earns that month; later in the month, from the next."""
    first = d.replace(day=1)
    return first if d.day <= 15 else (first.replace(day=28) + timedelta(days=4)).replace(day=1)


def _next_month(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def _full_yearly_credit(db: Session, emp: Employee, lt: LeaveType, y: int, annual: Decimal) -> bool:
    """True when a whole year's credit was already posted (the yearly method) for this leave year."""
    posted = db.scalar(select(LeaveLedger.days).where(
        LeaveLedger.employee_id == emp.id, LeaveLedger.leave_type_id == lt.id, LeaveLedger.kind == LedgerKind.credit,
        LeaveLedger.period == str(y)))
    return posted is not None and _d(posted) >= annual


def _carry(db: Session, emp: Employee, lt: LeaveType, y: int) -> None:
    prev = y - 1
    has_prev = db.scalar(select(LeaveLedger.id).where(LeaveLedger.employee_id == emp.id, LeaveLedger.leave_type_id == lt.id,
                                                      LeaveLedger.leave_year == prev).limit(1))
    if has_prev is None:
        return
    if db.scalar(select(LeaveLedger.id).where(LeaveLedger.employee_id == emp.id, LeaveLedger.leave_type_id == lt.id,
                                              LeaveLedger.period == f"cf:{y}")):
        return
    bal = _sum(db, emp.id, lt.id, prev)
    if bal < 0:
        carry, lapse = bal, ZERO  # a negative balance always follows the person
    elif lt.carry_forward == CarryForward.all:
        carry, lapse = bal, ZERO
    elif lt.carry_forward == CarryForward.capped:
        carry = min(bal, _d(lt.carry_forward_cap))
        lapse = bal - carry
    else:
        carry, lapse = ZERO, bal
    _add_auto(db, emp.id, lt.id, y, LedgerKind.carry_forward, carry, f"cf:{y}", f"Brought forward from {prev}")
    if lapse > 0:
        _add_auto(db, emp.id, lt.id, prev, LedgerKind.lapse, -lapse, f"lapse:{prev}", "Not carried forward")


def ensure_credits(db: Session, emp: Employee, today: date | None = None, types: list[LeaveType] | None = None) -> None:
    """Add any credits, carry forward and lapses due up to today. Safe to call any number of times."""
    today = today or att.org_today()
    sm = start_month(db)
    y = year_of(today, sm)
    ystart, yend = year_range(y, sm)
    if emp.date_of_joining and emp.date_of_joining > today:
        return
    if emp.employment_status == EmploymentStatus.exited and (emp.date_of_exit is None or emp.date_of_exit < ystart):
        return
    types = types if types is not None else db.scalars(select(LeaveType).where(LeaveType.is_active.is_(True))).all()
    for lt in types:
        if not lt.is_active or not eligible(lt, emp):
            continue
        if lt.next_credit_method is not None and lt.next_credit_from_year is not None and y >= lt.next_credit_from_year:
            lt.credit_method = lt.next_credit_method
            lt.next_credit_method = None
            lt.next_credit_from_year = None
        _carry(db, emp, lt, y)
        if lt.credit_method == CreditMethod.none or lt.annual_days is None:
            continue
        annual = _d(lt.annual_days)
        joined = _effective_month(emp.date_of_joining) if emp.date_of_joining else None
        first = max(ystart, joined) if (joined and lt.prorate_on_joining) else ystart
        last_month = min(yend, emp.date_of_exit) if emp.date_of_exit else yend
        if lt.credit_method == CreditMethod.yearly:
            months = sum(1 for _ in _months(first, yend))
            amount = annual if first == ystart else _half_round(annual * months / 12)
            if months and amount:
                note = "Yearly credit" if first == ystart else f"Yearly credit, pro-rated for {months} months"
                _add_auto(db, emp.id, lt.id, y, LedgerKind.credit, amount, str(y), note)
        elif lt.credit_method == CreditMethod.quarterly:
            if _full_yearly_credit(db, emp, lt, y, annual):
                continue
            per_quarter = (annual / 4).quantize(Decimal("0.01"))
            per_month = (annual / 12).quantize(Decimal("0.01"))
            q_start = ystart
            for q_idx in range(1, 5):
                q_next = q_start
                for _ in range(3):
                    q_next = _next_month(q_next)
                q_end = q_next - timedelta(days=1)
                if q_start <= min(today, last_month):
                    if emp.date_of_joining and emp.date_of_joining >= q_start and lt.prorate_on_joining:
                        if emp.date_of_joining <= q_end:
                            eff = _effective_month(emp.date_of_joining)
                            if eff <= q_end:
                                months_left = sum(1 for _ in _months(eff, q_end))
                                amt = (per_month * months_left).quantize(Decimal("0.01"))
                                if amt > 0:
                                    _add_auto(db, emp.id, lt.id, y, LedgerKind.credit, amt, f"{y}-Q{q_idx}",
                                              f"Quarterly credit · Q{q_idx} {y}")
                    else:
                        _add_auto(db, emp.id, lt.id, y, LedgerKind.credit, per_quarter, f"{y}-Q{q_idx}",
                                  f"Quarterly credit · Q{q_idx} {y}")
                q_start = q_next
        else:
            # Monthly: nothing in the month someone joins; the first credit is on the 1st of the next month.
            # A full yearly credit already posted for this leave year (the type was switched to monthly part-way
            # through) is not stacked on.
            if _full_yearly_credit(db, emp, lt, y, annual):
                continue
            per_month = (annual / 12).quantize(Decimal("0.01"))
            from_month = max(ystart, _next_month(emp.date_of_joining)) if emp.date_of_joining else ystart
            for m in _months(from_month, min(today, last_month)):
                _add_auto(db, emp.id, lt.id, y, LedgerKind.credit, per_month, m.strftime("%Y-%m"),
                          f"Monthly credit, {m.strftime('%b %Y')}")


def credit_everyone(db: Session, today: date | None = None) -> int:
    """The hourly job: bring every current employee's credits up to date."""
    today = today or att.org_today()
    types = db.scalars(select(LeaveType).where(LeaveType.is_active.is_(True))).all()
    if not types:
        return 0
    people = db.scalars(select(Employee).where(staff(), or_(Employee.employment_status == EmploymentStatus.active,
                                                   Employee.date_of_exit >= today - timedelta(days=400)))).unique().all()
    for emp in people:
        ensure_credits(db, emp, today, types)
        db.commit()
    return len(people)


def balance_for(db: Session, emp: Employee, lt: LeaveType, y: int) -> BalanceOut:
    credited = _sum(db, emp.id, lt.id, y, LedgerKind.credit)
    carried = _sum(db, emp.id, lt.id, y, LedgerKind.carry_forward)
    adjusted = _sum(db, emp.id, lt.id, y, LedgerKind.adjustment)
    used = -_sum(db, emp.id, lt.id, y, LedgerKind.leave, LedgerKind.refund)
    lapsed = -_sum(db, emp.id, lt.id, y, LedgerKind.lapse)
    booked = _booked(db, emp.id, lt.id, y)
    bal = credited + carried + adjusted - used - lapsed
    return BalanceOut(leave_type=type_out(lt), credited=credited, carried=carried, adjusted=adjusted, used=used, booked=booked,
                      balance=bal, available=bal - booked, year_total=_d(lt.annual_days) if lt.annual_days is not None else None)


def balances(db: Session, emp: Employee, y: int) -> list[BalanceOut]:
    types = db.scalars(select(LeaveType).order_by(LeaveType.position, LeaveType.name)).all()
    out = []
    for lt in types:
        has_entries = db.scalar(select(LeaveLedger.id).where(
            LeaveLedger.employee_id == emp.id, LeaveLedger.leave_type_id == lt.id, LeaveLedger.leave_year == y,
            LeaveLedger.kind.in_((LedgerKind.leave, LedgerKind.refund, LedgerKind.adjustment))).limit(1)) is not None
        if (lt.is_active and eligible(lt, emp)) or has_entries:  # a switched-off type still shows if it was used
            out.append(balance_for(db, emp, lt, y))
    return out


def my_leave(db: Session, user: User) -> MyLeaveOut:
    emp = user.employee
    ensure_credits(db, emp)
    db.commit()
    sm = start_month(db)
    y = year_of(att.org_today(), sm)
    ystart, yend = year_range(y, sm)
    bals = balances(db, emp, y)
    return MyLeaveOut(year=y, year_start=ystart, year_end=yend, balances=bals,
                      can_apply=any(b.leave_type.is_active for b in bals))


def ledger(db: Session, emp: Employee, y: int | None = None, limit: int = 200) -> list[LedgerOut]:
    q = select(LeaveLedger, LeaveType.name).join(LeaveType, LeaveType.id == LeaveLedger.leave_type_id).where(
        LeaveLedger.employee_id == emp.id)
    if y is not None:
        q = q.where(LeaveLedger.leave_year == y)
    rows = db.execute(q.order_by(LeaveLedger.created_at.desc(), LeaveLedger.period.desc().nulls_last(), LeaveLedger.id)
                      .limit(limit)).all()
    names = _names(db, {r.created_by_id for r, _ in rows})
    methods = dict(db.execute(select(LeaveType.id, LeaveType.credit_method)).all())
    return [LedgerOut(id=r.id, leave_type=n, leave_year=r.leave_year, kind=r.kind, days=_d(r.days),
                      note=_ledger_note(r, methods.get(r.leave_type_id)), by=names.get(r.created_by_id), created_at=r.created_at)
            for r, n in rows]


def _ledger_note(r: LeaveLedger, method: CreditMethod | None) -> str | None:
    """What people see for a line. Credits read 'Monthly credit · Dec 2026': how the days were worked out (yearly,
    pro-rated…) stays in the audit trail, not on the employee's screen."""
    if r.kind != LedgerKind.credit:
        return r.note
    if r.period and re.fullmatch(r"\d{4}-Q[1-4]", r.period):
        return f"Quarterly credit · {r.period[5:]} {r.period[:4]}"
    if r.period and re.fullmatch(r"\d{4}-\d{2}", r.period):
        return "Monthly credit · " + date(int(r.period[:4]), int(r.period[5:]), 1).strftime("%b %Y")
    if method == CreditMethod.monthly and r.created_at:  # a yearly-style credit on a type that is now monthly
        return "Monthly credit · " + r.created_at.strftime("%b %Y")
    return "Leave credit"


def _names(db: Session, user_ids: set) -> dict:
    ids = {i for i in user_ids if i}
    if not ids:
        return {}
    return dict(db.execute(select(User.id, Employee.full_name).join(Employee, Employee.id == User.employee_id)
                           .where(User.id.in_(ids))).all())


def adjust(db: Session, actor: User, emp: Employee, data: AdjustIn, meta: RequestMeta) -> None:
    if actor.employee_id == emp.id:
        raise forbidden("self_change_not_allowed", "Another HR admin has to adjust your own leave.")
    lt = db.get(LeaveType, data.leave_type_id)
    if lt is None:
        raise not_found("Leave type not found.")
    y = data.year if data.year is not None else year_of(att.org_today(), start_month(db))
    _lock(db, emp.id, lt.id)
    db.add(LeaveLedger(employee_id=emp.id, leave_type_id=lt.id, leave_year=y, kind=LedgerKind.adjustment, days=data.days,
                       note=data.note, created_by_id=actor.id))
    audit.record(db, "leave.balance.adjusted", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "leave_type": lt.name, "year": y, "days": str(data.days),
                          "note": data.note})
    db.commit()


# ---------------------------------------------------------------- counting days

def counted_dates(db: Session, emp: Employee, lt: LeaveType, start: date, end: date,
                  skip: set | list | None = None) -> list[date]:
    """Chronological list of dates counted for this leave."""
    shift = att.shift_for(emp, att.default_shift(db))
    holidays = set(db.scalars(select(Holiday.date).where(Holiday.date.between(start, end))).all())
    skip = set(skip or ())
    out: list[date] = []
    d = start
    while d <= end:
        if d not in skip and (lt.count_non_working_days or (d not in holidays and att.rules_on(shift, d) is not None)):
            out.append(d)
        d += timedelta(days=1)
    return out


def unpaid_days_in_period(db: Session, emp: Employee, lr: LeaveRequest, first: date, last: date) -> Decimal:
    """Count unpaid days of `lr` that fall within [first, last]; unpaid days are the LAST days of the leave."""
    unpaid = _d(getattr(lr, "unpaid_days", ZERO))
    if unpaid <= 0:
        return ZERO
    dates = counted_dates(db, emp, lr.leave_type, lr.start_date, lr.end_date, skip=lr.worked_dates)
    if not dates:
        return ZERO
    weight = Decimal("0.5") if lr.half_day else Decimal("1")
    total = ZERO
    rem = unpaid
    for d in reversed(dates):
        if rem <= 0:
            break
        take = min(rem, weight)
        rem -= take
        if first <= d <= last:
            total += take
    return total


def count_days(db: Session, emp: Employee, lt: LeaveType, start: date, end: date, half: HalfDay | None,
               skip: set | list | None = None) -> Decimal:
    """Days a leave counts for. `skip` are dates the person came to work after all (see return_on_check_in)."""
    n = len(counted_dates(db, emp, lt, start, end, skip=skip))
    days = Decimal(n)
    return days / 2 if half and n else days


def _validate(db: Session, emp: Employee, lt: LeaveType | None, data: ApplyIn, exclude: uuid.UUID | None = None) -> tuple[LeaveType, int, Decimal]:
    if lt is None or not lt.is_active or not eligible(lt, emp):
        raise bad_request("not_available", "That leave type isn’t available to you.", {"leave_type_id": "Not available to you."})
    today = att.org_today()
    if data.half_day and not lt.allow_half_day:
        raise bad_request("no_half_days", f"{lt.name} can’t be taken as a half day.", {"half_day": "Not allowed for this type."})
    if data.start_date < today - timedelta(days=lt.backdate_days):
        msg = "You can apply only for today or later." if lt.backdate_days == 0 else \
            f"You can apply for {lt.name} up to {lt.backdate_days} days back."
        raise bad_request("too_late", msg, {"start_date": msg})
    if lt.min_notice_days > 0 and data.start_date < today + timedelta(days=lt.min_notice_days):
        unit = "day" if lt.min_notice_days == 1 else "days"
        msg = f"{lt.name} must be applied at least {lt.min_notice_days} {unit} before."
        raise bad_request("insufficient_notice", msg, {"start_date": f"Apply at least {lt.min_notice_days} {unit} before."})
    if emp.date_of_joining and data.start_date < emp.date_of_joining:
        raise bad_request("invalid_date", "That’s before your joining date.", {"start_date": "Before your joining date."})
    if emp.date_of_exit and data.end_date > emp.date_of_exit:
        raise bad_request("invalid_date", "That’s after your last working day.", {"end_date": "After your last working day."})
    sm = start_month(db)
    y = year_of(data.start_date, sm)
    if year_of(data.end_date, sm) != y:
        _, yend = year_range(y, sm)
        raise bad_request("crosses_year", f"The leave year ends on {yend.strftime('%d %b %Y')}. Apply for each year separately.",
                          {"end_date": "Split it at the end of the leave year."})
    if y > year_of(today, sm) + 1:
        raise bad_request("too_far", "That’s too far ahead.", {"start_date": "Too far ahead."})
    clash = db.scalars(select(LeaveRequest).where(
        LeaveRequest.employee_id == emp.id, LeaveRequest.status.in_(OPEN), LeaveRequest.start_date <= data.end_date,
        LeaveRequest.end_date >= data.start_date, *( [LeaveRequest.id != exclude] if exclude else []))).unique().all()
    for c in clash:
        if not (c.half_day and data.half_day and c.half_day != data.half_day):  # two different halves of one day is fine
            raise conflict("overlaps", f"You already have leave from {c.start_date.strftime('%d %b')} to {c.end_date.strftime('%d %b')}.",
                           {"start_date": "Overlaps another leave."})
    days = count_days(db, emp, lt, data.start_date, data.end_date, data.half_day)
    if days == 0:
        raise bad_request("no_working_days", "Those dates are all weekly offs or holidays.", {"start_date": "No working days chosen."})
    return lt, y, days


def _document_required(lt: LeaveType, days: Decimal) -> bool:
    return lt.document_after_days is not None and days > lt.document_after_days


def preview(db: Session, user: User, data: ApplyIn) -> PreviewOut:
    emp = user.employee
    try:
        lt, y, days = _validate(db, emp, db.get(LeaveType, data.leave_type_id), data)
    except Exception as e:  # noqa: BLE001 - the same messages the apply call would give
        msg = getattr(e, "message", None) or "These dates can’t be used."
        return PreviewOut(days=ZERO, available=None, enough=False, document_required=False, message=msg)
    ensure_credits(db, emp)
    db.commit()
    b = balance_for(db, emp, lt, y)
    return PreviewOut(days=days, available=b.available, enough=lt.allow_negative or days <= b.available,
                      document_required=_document_required(lt, days), message=None)


# ---------------------------------------------------------------- applying

def _contact(emp: Employee) -> str:
    return emp.work_email or emp.personal_email


def _approvers(db: Session, emp: Employee) -> list[Employee]:
    return [u.employee for u in approvals.deciders(db, emp, MANAGE) if u.employee]


def _when(r: LeaveRequest) -> str:
    if r.start_date == r.end_date:
        half = f" ({'morning' if r.half_day == HalfDay.first else 'afternoon'})" if r.half_day else ""
        return r.start_date.strftime("%a %d %b %Y") + half
    return f"{r.start_date.strftime('%d %b')} to {r.end_date.strftime('%d %b %Y')}"


def _mail(db: Session, to: Employee, template: str, r: LeaveRequest, **extra) -> OutgoingEmail:
    return queue_email(db, to=_contact(to), template=template, related_user_id=to.user.id if to.user else None, context={
        "full_name": to.full_name, "employee_name": r.employee.full_name, "employee_code": r.employee.employee_code,
        "leave_type": r.leave_type.name, "when": _when(r), "days": fmt_days(_d(r.days)), "reason": r.reason, **extra})


def apply(db: Session, user: User, data: ApplyIn, meta: RequestMeta) -> tuple[LeaveRequest, list[OutgoingEmail]]:
    emp = user.employee
    lt, y, days = _validate(db, emp, db.get(LeaveType, data.leave_type_id), data)
    _lock(db, emp.id, lt.id)
    ensure_credits(db, emp)
    db.flush()
    available = _sum(db, emp.id, lt.id, y) - _booked(db, emp.id, lt.id, y)
    beyond_balance = days > max(available, ZERO) and not lt.allow_negative
    backdated = data.start_date < att.org_today()
    if beyond_balance and backdated:
        exception_reason = "Needs HR approval: beyond balance and backdated"
    elif beyond_balance:
        exception_reason = "Needs HR approval: beyond balance"
    elif backdated:
        exception_reason = "Needs HR approval: backdated"
    else:
        exception_reason = None
    r = LeaveRequest(employee_id=emp.id, leave_type_id=lt.id, leave_year=y, start_date=data.start_date, end_date=data.end_date,
                     half_day=data.half_day, days=days, exception_reason=exception_reason, reason=data.reason)
    db.add(r)
    db.flush()
    db.refresh(r)
    audit.record(db, "leave.requested", actor_id=user.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "leave_type": lt.name, "from": data.start_date.isoformat(),
                          "to": data.end_date.isoformat(), "days": str(days)})
    emails = [_mail(db, a, "leave_requested", r) for a in _approvers(db, emp)]
    when = notif.short_date_range(r.start_date, r.end_date)
    named = approvals.goes_to_named(db, emp, MANAGE)
    for approver_user in approvals.deciders(db, emp, MANAGE):
        if named:
            link = "/approvals"
        elif approver_user.employee_id == emp.reporting_manager_id and MANAGE not in approver_user.permission_codes:
            link = "/team/approvals"
        else:
            link = f"/hr/leave?request={r.id}"
        notif.notify(
            db,
            approver_user.id,
            "leave_requested",
            "leave",
            f"{emp.full_name} asked for {lt.name}, {when}",
            link=link,
            entity=("leave_request", r.id),
            actor_id=user.id,
        )
    db.commit()
    return r, emails


def attach(db: Session, user: User, r: LeaveRequest, data: bytes, filename: str) -> None:
    from app.core.config import get_settings

    if r.employee_id != user.employee_id:
        raise forbidden()
    if r.status not in OPEN or r.end_date < att.org_today() - timedelta(days=30):
        raise conflict("closed", "You can’t add a document to this leave any more.")
    limit = get_settings().max_upload_mb * 1024 * 1024
    if len(data) > limit:
        raise bad_request("file_too_large", "The file is too large.", {"file": f"Files can be up to {get_settings().max_upload_mb} MB."})
    sniffed = emp_service._sniff(data)
    if sniffed is None:
        raise bad_request("unsupported_file", "Upload a PDF, JPG or PNG.", {"file": "Upload a PDF, JPG or PNG."})
    ctype, ext = sniffed
    old = r.document_key
    r.document_key = storage.save(data, f"leave/{r.employee_id}", ext)
    r.document_name = (filename or f"document.{ext}")[:255]
    r.document_type = ctype
    r.document_size = len(data)
    audit.record(db, "leave.document.added", actor_id=user.id, entity_type="employee", entity_id=r.employee_id,
                 details={"employee_id": r.employee.employee_code, "file": r.document_name})
    db.commit()
    if old:
        storage.delete(old)


def document(db: Session, viewer: User, r: LeaveRequest) -> tuple[bytes, str, str]:
    if not r.document_key:
        raise not_found("No document.")
    audit.record(db, "leave.document.downloaded", actor_id=viewer.id, entity_type="employee", entity_id=r.employee_id,
                 details={"employee_id": r.employee.employee_code, "file": r.document_name})
    db.commit()
    return storage.read(r.document_key), r.document_type, r.document_name


# ---------------------------------------------------------------- who may do what

MANAGE = "leave.manage"


def relation(db: Session, viewer: User, emp: Employee) -> str | None:
    """self, hr, approver (for HR's requests), or manager (direct reports)."""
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


def get_request(db: Session, viewer: User, req_id: uuid.UUID) -> tuple[LeaveRequest, str]:
    r = db.get(LeaveRequest, req_id)
    rel = relation(db, viewer, r.employee) if r else None
    if r is None or rel is None:
        raise not_found("Leave not found.")
    return r, rel


def can_review(db: Session, viewer: User, r: LeaveRequest) -> bool:
    if r.status not in (LeaveStatus.pending, LeaveStatus.manager_approved):
        return False
    return approvals.can_decide(db, viewer, r.employee, MANAGE, status=r.status.value)


def _cancel_rule(viewer: User, r: LeaveRequest, rel: str) -> tuple[bool, bool]:
    """(can cancel, only the remaining days).

    The employee can withdraw a request that is still waiting. Once HR has approved it, only HR can cancel it, at
    any time (the person simply checking in on a leave day gives the day back by itself, see return_on_check_in).
    A leave that is under way is cancelled from a chosen date; one that is over or hasn't started is cancelled whole.
    """
    today = att.org_today()
    if r.status in (LeaveStatus.pending, LeaveStatus.manager_approved):
        return rel == "self", False
    if r.status != LeaveStatus.approved or rel == "self":
        return False, False
    return (rel in ("hr", "approver") or (rel == "manager" and "team.approve" in viewer.permission_codes)), r.start_date <= today <= r.end_date


def request_out(db: Session, r: LeaveRequest, viewer: User, rel: str | None = None) -> LeaveRequestOut:
    rel = rel or relation(db, viewer, r.employee) or "hr"
    names = _names(db, {r.reviewed_by_id, r.cancelled_by_id, r.manager_id})
    can_cancel, remaining = _cancel_rule(viewer, r, rel)
    return LeaveRequestOut(
        id=r.id, employee=emp_service.to_list_item(r.employee), leave_type=type_out(r.leave_type), leave_year=r.leave_year,
        start_date=r.start_date, end_date=r.end_date, half_day=r.half_day, days=_d(r.days),
        unpaid_days=_d(getattr(r, "unpaid_days", ZERO)), exception_reason=getattr(r, "exception_reason", None),
        reason=r.reason, status=r.status,
        created_at=r.created_at, reviewed_by=names.get(r.reviewed_by_id), reviewed_at=r.reviewed_at, review_note=r.review_note,
        manager_id=r.manager_id, manager_name=names.get(r.manager_id), manager_action_at=r.manager_action_at, manager_note=r.manager_note,
        cancelled_by=names.get(r.cancelled_by_id), cancelled_at=r.cancelled_at,
        cancel_note=r.cancel_note, original_end_date=r.original_end_date, document_name=r.document_name,
        document_required=_document_required(r.leave_type, _d(r.days)) and not r.document_key,
        can_review=(reviewable := can_review(db, viewer, r)), can_cancel=can_cancel, cancel_needs_date=remaining,
        can_attach=rel == "self" and r.status in OPEN and r.end_date >= att.org_today() - timedelta(days=30),
        review_context=review_context(db, r) if reviewable else None,
    )


def review_context(db: Session, r: LeaveRequest) -> ReviewContext:
    """Balance before and after, who else is off, and the holidays and weekly offs inside the dates."""
    lt, emp = r.leave_type, r.employee
    b = balance_for(db, emp, lt, r.leave_year)
    others = db.scalars(
        select(LeaveRequest).join(LeaveRequest.employee)
        .where(staff(), LeaveRequest.employee_id != emp.id, LeaveRequest.status.in_(OPEN),
               LeaveRequest.start_date <= r.end_date, LeaveRequest.end_date >= r.start_date)
        .order_by(LeaveRequest.start_date, Employee.full_name)).unique().all()
    holidays = db.scalars(select(Holiday).where(Holiday.date.between(r.start_date, r.end_date)).order_by(Holiday.date)).all()
    span = (r.end_date - r.start_date).days + 1
    not_counted = 0 if lt.count_non_working_days else span - int(count_days(db, emp, lt, r.start_date, r.end_date, None))
    return ReviewContext(
        available_before=b.available + _d(r.days),  # `available` already holds this waiting request back
        available_after=b.available, allow_negative=lt.allow_negative,
        others_off=[OffColleague(employee=emp_service.to_list_item(o.employee), start_date=o.start_date, end_date=o.end_date,
                                 half_day=o.half_day, type_name=o.leave_type.name, color=o.leave_type.color, status=o.status.value)
                    for o in others],
        holidays=[DayOff(date=h.date, name=h.name) for h in holidays],
        not_counted=not_counted,
    )


# ---------------------------------------------------------------- deciding

def decide(db: Session, viewer: User, r: LeaveRequest, approve: bool, note: str | None, meta: RequestMeta) -> list[OutgoingEmail]:
    if not can_review(db, viewer, r):
        if r.status not in (LeaveStatus.pending, LeaveStatus.manager_approved):
            raise conflict("already_decided", "This leave has already been dealt with.")
        raise forbidden("cannot_review", "You can’t decide this leave.")
    if not approve and not note:
        raise bad_request("note_required", "Say why you’re rejecting it.", {"note": "Add a short reason."})
    lt = r.leave_type

    is_manager_step = (
        r.employee.reporting_manager_id
        and viewer.employee_id == r.employee.reporting_manager_id
        and r.status == LeaveStatus.pending
    )

    if is_manager_step:
        reviewer = viewer.employee.full_name if viewer.employee else "Manager"
        r.manager_id = viewer.id
        r.manager_action_at = _now()
        r.manager_note = note
        when = notif.short_date_range(r.start_date, r.end_date)
        if not approve:
            r.status = LeaveStatus.rejected
            audit.record(db, "leave.manager_rejected", actor_id=viewer.id, meta=meta, entity_type="employee",
                         entity_id=r.employee_id, details={"employee_id": r.employee.employee_code, "leave_type": lt.name,
                                                           "from": r.start_date.isoformat(), "to": r.end_date.isoformat(),
                                                           "days": str(_d(r.days)), "note": note})
            emails = [_mail(db, r.employee, "leave_rejected", r, reviewer=reviewer, note=note or "")]
            notif.notify(
                db,
                notif.active_user_id(r.employee),
                "leave_rejected",
                "leave",
                f"Your {lt.name} for {when} was not approved",
                link=f"/me/leave?request={r.id}",
                entity=("leave_request", r.id),
                actor_id=viewer.id,
            )
            db.commit()
            return emails
        if r.exception_reason:
            r.status = LeaveStatus.manager_approved
            audit.record(db, "leave.manager_approved", actor_id=viewer.id, meta=meta, entity_type="employee",
                         entity_id=r.employee_id, details={"employee_id": r.employee.employee_code, "leave_type": lt.name,
                                                           "from": r.start_date.isoformat(), "to": r.end_date.isoformat(),
                                                           "days": str(_d(r.days)), "note": note})
            emails = [_mail(db, r.employee, "leave_manager_approved", r, reviewer=reviewer, note=note or "")]
            notif.notify(
                db,
                notif.active_user_id(r.employee),
                "leave_manager_approved",
                "leave",
                f"Your {lt.name} for {when} was approved by your manager and sent to HR",
                link=f"/me/leave?request={r.id}",
                entity=("leave_request", r.id),
                actor_id=viewer.id,
            )
            named = approvals.goes_to_named(db, r.employee, MANAGE)
            hr_link = "/approvals" if named else f"/hr/leave?request={r.id}"
            for hr_u in approvals.hr_deciders(db, r.employee, MANAGE):
                if hr_u.employee and hr_u.employee.personal_email:
                    emails.append(_mail(db, hr_u.employee, "leave_waiting_hr", r, reviewer=reviewer, note=note or ""))
                notif.notify(
                    db,
                    hr_u.id,
                    "leave_waiting_hr",
                    "leave",
                    f"{r.employee.full_name}'s {lt.name} for {when} is waiting for your final approval",
                    link=hr_link,
                    entity=("leave_request", r.id),
                    actor_id=viewer.id,
                )
            db.commit()
            return emails
        # Ordinary leave: manager's approval is final (falls through to deduct days & mark approved).

    # HR step (or HR stepping in at Step 1)
    if not is_manager_step and r.status == LeaveStatus.pending and r.employee.reporting_manager_id:
        if not r.manager_note:
            r.manager_note = "Skipped by HR"

    if approve:
        if _document_required(lt, _d(r.days)) and not r.document_key and not note:
            raise conflict("document_required", f"{lt.name} over {fmt_days(_d(lt.document_after_days))} needs a supporting "
                           "document. Ask them to attach it, or approve with a note explaining why not.")
        _lock(db, r.employee_id, lt.id)
        bal = _sum(db, r.employee_id, lt.id, r.leave_year) - _booked(db, r.employee_id, lt.id, r.leave_year, exclude=r.id)
        req_days = _d(r.days)
        if lt.allow_negative or req_days <= bal:
            paid_days = req_days
            lwp_days = ZERO
        else:
            paid_days = max(bal, ZERO)
            lwp_days = req_days - paid_days
        if paid_days > 0:
            db.add(LeaveLedger(employee_id=r.employee_id, leave_type_id=lt.id, leave_year=r.leave_year, kind=LedgerKind.leave,
                               days=-paid_days, leave_request_id=r.id, note=_when(r), created_by_id=viewer.id))
        r.unpaid_days = lwp_days
    r.status = LeaveStatus.approved if approve else LeaveStatus.rejected
    r.reviewed_by_id = viewer.id
    r.reviewed_at = _now()
    r.review_note = note
    if approve:
        db.flush()
        from app.services import payroll as payroll_svc
        m = r.start_date.replace(day=1)
        while m <= r.end_date.replace(day=1):
            payroll_svc.record_locked_month_adjustment(
                db, r.employee, m,
                cause_type="leave_approved", cause_id=r.id, reason=r.reason, actor=viewer,
            )
            m = date(m.year + 1, 1, 1) if m.month == 12 else date(m.year, m.month + 1, 1)
    audit.record(db, "leave.approved" if approve else "leave.rejected", actor_id=viewer.id, meta=meta, entity_type="employee",
                 entity_id=r.employee_id, details={"employee_id": r.employee.employee_code, "leave_type": lt.name,
                                                   "from": r.start_date.isoformat(), "to": r.end_date.isoformat(),
                                                   "days": str(_d(r.days)), "note": note})
    reviewer = viewer.employee.full_name if viewer.employee else "HR"
    emails = [_mail(db, r.employee, "leave_approved" if approve else "leave_rejected", r, reviewer=reviewer, note=note or "")]
    when = notif.short_date_range(r.start_date, r.end_date)
    notif.notify(
        db,
        notif.active_user_id(r.employee),
        "leave_approved" if approve else "leave_rejected",
        "leave",
        f"Your {lt.name} for {when} was {'approved' if approve else 'not approved'}",
        link=f"/me/leave?request={r.id}",
        entity=("leave_request", r.id),
        actor_id=viewer.id,
    )
    db.commit()
    return emails


def cancel(db: Session, viewer: User, r: LeaveRequest, rel: str, from_date: date | None, note: str | None,
           meta: RequestMeta) -> list[OutgoingEmail]:
    can, remaining = _cancel_rule(viewer, r, rel)
    if not can:
        if rel == "self" and r.status == LeaveStatus.approved:
            raise forbidden("leave_approved", "HR has approved this leave. If you come to work that day, the leave is given "
                            "back automatically; otherwise ask HR to cancel it.")
        raise conflict("cannot_cancel", "This leave can’t be cancelled.")
    if rel != "self" and not note:
        raise bad_request("note_required", "Say why you’re cancelling it.", {"note": "Add a short reason."})
    lt = r.leave_type
    today = att.org_today()
    partial = False
    if r.status == LeaveStatus.approved:
        _lock(db, r.employee_id, lt.id)
        # A leave that has started: cancel from the chosen date (default today); the days before it stay.
        cut = (from_date or today) if remaining else None
        if cut is not None and cut > r.end_date:
            raise bad_request("invalid_date", "That’s after the leave ends.", {"from_date": "After the leave ends."})
        if cut is not None and cut > r.start_date:
            new_days = count_days(db, r.employee, lt, r.start_date, cut - timedelta(days=1), None, skip=r.worked_dates)
            cancelled_days = _d(r.days) - new_days
            unpaid_cur = _d(getattr(r, "unpaid_days", ZERO))
            unpaid_removed = min(unpaid_cur, max(cancelled_days, ZERO))
            r.unpaid_days = unpaid_cur - unpaid_removed
            refund = max(cancelled_days - unpaid_removed, ZERO)
            r.original_end_date = r.original_end_date or r.end_date
            r.end_date = cut - timedelta(days=1)
            r.days = new_days
            partial = True
        else:
            refund = _d(r.days)
            r.unpaid_days = ZERO
        if refund:
            deducted = -_d(db.scalar(select(func.coalesce(func.sum(LeaveLedger.days), 0)).where(
                LeaveLedger.leave_request_id == r.id, LeaveLedger.kind.in_((LedgerKind.leave, LedgerKind.refund)))))
            refund = min(refund, max(deducted, ZERO))
        if refund:
            db.add(LeaveLedger(employee_id=r.employee_id, leave_type_id=lt.id, leave_year=r.leave_year, kind=LedgerKind.refund,
                               days=refund, leave_request_id=r.id, note="Remaining days cancelled" if partial else "Leave cancelled",
                               created_by_id=viewer.id))
    if not partial:
        r.status = LeaveStatus.cancelled
    r.cancelled_by_id = viewer.id
    r.cancelled_at = _now()
    r.cancel_note = note
    db.flush()
    from app.services import payroll as payroll_svc
    m = r.start_date.replace(day=1)
    while m <= r.end_date.replace(day=1):
        payroll_svc.record_locked_month_adjustment(
            db, r.employee, m,
            cause_type="leave_cancelled", cause_id=r.id, reason=note or "Leave cancelled", actor=viewer,
        )
        m = date(m.year + 1, 1, 1) if m.month == 12 else date(m.year, m.month + 1, 1)
    audit.record(db, "leave.shortened" if partial else "leave.cancelled", actor_id=viewer.id, meta=meta, entity_type="employee",
                 entity_id=r.employee_id, details={"employee_id": r.employee.employee_code, "leave_type": lt.name,
                                                   "from": r.start_date.isoformat(), "to": r.end_date.isoformat(), "note": note})
    emails = []
    if rel != "self":
        who = viewer.employee.full_name if viewer.employee else "HR"
        emails.append(_mail(db, r.employee, "leave_cancelled", r, reviewer=who, note=note or "",
                            partial="the remaining days of " if partial else ""))
        when = notif.short_date_range(r.start_date, r.end_date)
        text = f"The remaining days of your {lt.name} were cancelled" if partial else f"Your {lt.name} for {when} was cancelled"
        notif.notify(
            db,
            notif.active_user_id(r.employee),
            "leave_cancelled",
            "leave",
            text,
            link=f"/me/leave?request={r.id}",
            entity=("leave_request", r.id),
            actor_id=viewer.id,
        )
    db.commit()
    return emails


def return_on_check_in(db: Session, user: User) -> None:
    """Coming to work on a day of approved full-day leave gives that day back.

    The day counts as worked, the days deducted for it return to the balance (a refund line), and attendance and
    payroll stop treating it as leave. A leave that only covered that one day ends up cancelled. Half-day leave is not
    touched: the person is meant to work the other half. Called from check-in, in the same transaction.
    """
    emp = user.employee
    today = att.org_today()
    reqs = db.scalars(select(LeaveRequest).where(
        LeaveRequest.employee_id == emp.id, LeaveRequest.status == LeaveStatus.approved, LeaveRequest.half_day.is_(None),
        LeaveRequest.start_date <= today, LeaveRequest.end_date >= today)).unique().all()
    for r in reqs:
        if today in (r.worked_dates or []):
            continue
        lt = r.leave_type
        _lock(db, emp.id, lt.id)
        day = count_days(db, emp, lt, today, today, None)  # 0 when today is a weekly off or holiday for this type
        if day == 0:
            continue
        db.add(LeaveLedger(employee_id=emp.id, leave_type_id=lt.id, leave_year=r.leave_year, kind=LedgerKind.refund, days=day,
                           leave_request_id=r.id, note=f"Came to work, {today.strftime('%a %d %b')}", created_by_id=user.id))
        r.worked_dates = [*(r.worked_dates or []), today]
        r.days = _d(r.days) - day
        if r.days <= 0:
            r.status = LeaveStatus.cancelled
            r.cancelled_by_id = user.id
            r.cancelled_at = _now()
            r.cancel_note = "Came to work on the leave day"
        audit.record(db, "leave.returned_on_check_in", actor_id=user.id, entity_type="employee", entity_id=emp.id,
                     details={"employee_id": emp.employee_code, "leave_type": lt.name, "date": today.isoformat(), "days": str(day)})


# ---------------------------------------------------------------- lists

def my_requests(db: Session, user: User) -> list[LeaveRequestOut]:
    rows = db.scalars(select(LeaveRequest).where(LeaveRequest.employee_id == user.employee_id)
                      .order_by(LeaveRequest.start_date.desc()).limit(200)).unique().all()
    return [request_out(db, r, user, "self") for r in rows]


def queue(db: Session, viewer: User, status: str | None, q: str | None, hr_only: bool = False) -> list[LeaveRequestOut]:
    """HR: everyone's requests but their own. The named approver (without HR access): HR's requests only."""
    stmt = select(LeaveRequest).join(LeaveRequest.employee).where(LeaveRequest.employee_id != viewer.employee_id)
    if status == "pending":
        stmt = stmt.where(LeaveRequest.status.in_((LeaveStatus.pending, LeaveStatus.manager_approved)))
    elif status:
        stmt = stmt.where(LeaveRequest.status == LeaveStatus(status))
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(Employee.full_name).like(like), func.lower(Employee.employee_code).like(like)))
    order = LeaveRequest.start_date.asc() if status == "pending" else LeaveRequest.updated_at.desc()
    rows = db.scalars(stmt.order_by(order).limit(300)).unique().all()
    if hr_only or MANAGE not in viewer.permission_codes:
        rows = [r for r in rows if approvals.goes_to_named(db, r.employee, MANAGE)]
    return [request_out(db, r, viewer) for r in rows]


def calendar(db: Session, viewer: User, month: str | None) -> list[CalendarRow]:
    start, end = att.parse_month(month)
    people_stmt = select(Employee).where(
        staff(), or_(Employee.employment_status == EmploymentStatus.active, Employee.date_of_exit >= start))
    people = list(db.scalars(people_stmt.order_by(Employee.full_name)).unique().all())
    ids = [p.id for p in people]
    leaves: dict = {i: [] for i in ids}
    if ids:
        for r in db.scalars(select(LeaveRequest).where(LeaveRequest.employee_id.in_(ids), LeaveRequest.status.in_(OPEN),
                                                       LeaveRequest.start_date <= end, LeaveRequest.end_date >= start)
                            .order_by(LeaveRequest.start_date)).unique().all():
            leaves[r.employee_id].append(CalendarLeave(id=r.id, start_date=r.start_date, end_date=r.end_date, half_day=r.half_day,
                                                       code=r.leave_type.code, color=r.leave_type.color,
                                                       type_name=r.leave_type.name, status=r.status.value))
    return [CalendarRow(employee=emp_service.to_list_item(p), leaves=leaves[p.id]) for p in people]


def employee_view(db: Session, viewer: User, emp: Employee, rel: str, year: int | None) -> EmployeeLeaveOut:
    ensure_credits(db, emp)
    db.commit()
    sm = start_month(db)
    y = year if year is not None else year_of(att.org_today(), sm)
    reqs = db.scalars(select(LeaveRequest).where(LeaveRequest.employee_id == emp.id, LeaveRequest.leave_year == y)
                      .order_by(LeaveRequest.start_date.desc())).unique().all()
    return EmployeeLeaveOut(employee=emp_service.to_list_item(emp), year=y, balances=balances(db, emp, y),
                            requests=[request_out(db, r, viewer, rel) for r in reqs], ledger=ledger(db, emp, y),
                            can_adjust=rel == "hr" and viewer.employee_id != emp.id)


def report(db: Session, viewer: User, year: int | None) -> tuple[int, list[ReportRow]]:
    sm = start_month(db)
    y = year if year is not None else year_of(att.org_today(), sm)
    ystart, _ = year_range(y, sm)
    people = db.scalars(select(Employee).where(
        staff(), or_(Employee.employment_status == EmploymentStatus.active, Employee.date_of_exit >= ystart))
        .order_by(Employee.full_name)).unique().all()
    rows = []
    for p in people:
        ensure_credits(db, p)
        rows.append(ReportRow(employee=emp_service.to_list_item(p), balances=balances(db, p, y)))
    db.commit()
    return y, rows


def report_csv(rows: list[ReportRow]) -> str:
    out = io.StringIO()
    w = csv_safe.writer(out)
    w.writerow(["Employee ID", "Name", "Department", "Leave type", "Credited", "Brought forward", "Adjusted", "Used",
                "Waiting for approval", "Balance"])
    for r in rows:
        for b in r.balances:
            w.writerow([r.employee.employee_id, r.employee.full_name, r.employee.department.name if r.employee.department else "",
                        b.leave_type.name, b.credited, b.carried, b.adjusted, b.used, b.booked, b.balance])
    return out.getvalue()


def _needs_hr_decision(db: Session, viewer: User, r: LeaveRequest) -> bool:
    if approvals.goes_to_named(db, r.employee, MANAGE):
        return approvals.is_hr_request_approver(db, viewer)
    if r.status == LeaveStatus.manager_approved:
        return True
    return att._active_manager(db, r.employee) is None


def summary(db: Session, viewer: User) -> LeaveSummary:
    today = att.org_today()
    if MANAGE not in viewer.permission_codes:
        pending = len(queue(db, viewer, "pending", None))
    else:
        rows = db.scalars(
            select(LeaveRequest).where(
                LeaveRequest.status.in_((LeaveStatus.pending, LeaveStatus.manager_approved)),
                LeaveRequest.employee_id != viewer.employee_id,
            )
        ).unique().all()
        pending = sum(1 for r in rows if _needs_hr_decision(db, viewer, r))
    away = db.scalar(select(func.count(func.distinct(LeaveRequest.employee_id))).where(
        LeaveRequest.status == LeaveStatus.approved, LeaveRequest.start_date <= today, LeaveRequest.end_date >= today)) or 0
    return LeaveSummary(pending=pending, on_leave_today=away)
