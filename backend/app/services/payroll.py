"""Payroll: components, salaries (CTC, effective-dated), monthly runs and payslips.

Who: HR (payroll.manage) prepares and finalises; there is no separate approval (decided 10 Nov 2026).
Nobody changes their own salary or their own line in a run. Super Admin has no payroll access.

A month: HR starts the run, which works out a line for everyone employed that month with a salary.
HR can add manual amounts (bonus, TDS...), extra unpaid days, or put someone on hold, and
recalculate after leave or salaries change. Finalising locks the month and releases payslips (a
frozen copy). Reopening needs a reason; the payslips already released stay until the month is
finalised again, which releases a new version.
"""

import io
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import crypto, csv_safe
from app.core.config import get_settings
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.models import (
    ComponentKind,
    ComponentMethod,
    Employee,
    EmployeeSalary,
    EmploymentStatus,
    LeaveRequest,
    LeaveStatus,
    PayrollLine,
    PayrollRun,
    Payslip,
    RunEvent,
    RunStatus,
    SalaryComponent,
    User,
)
from app.models.payroll import (
    EDITABLE_RUN_STATUSES,
    LOCKED_RUN_STATUSES,
    PayrollAdjustment,
    PayrollReopenRequest,
    ReopenStatus,
    SalaryApprovalStatus,
)
from app.schemas.payroll import (
    AdjustmentOut,
    ComponentIn,
    ComponentOut,
    ComponentPatch,
    EventOut,
    LineIn,
    LineOut,
    Override,
    PayslipOut,
    PayslipSummary,
    PreviewOut,
    ReopenRequestOut,
    RunDetail,
    RunSummary,
    SalaryDetail,
    SalaryIn,
    SalaryOut,
    SalaryRow,
    Totals,
)
from app.services import attendance as att
from app.services import audit
from app.services import employees as emp_service
from app.services import notifications as notif
from app.services import settings as settings_service
from app.services.audit import RequestMeta
from app.services.email import OutgoingEmail, queue_email
from app.services.payroll_calc import Comp, basis_text, calculate, rupees
from app.services.staff import staff

ZERO = Decimal(0)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _names(db: Session, user_ids: set) -> dict:
    ids = {i for i in user_ids if i}
    if not ids:
        return {}
    return dict(db.execute(select(User.id, Employee.full_name).join(Employee, Employee.id == User.employee_id)
                           .where(User.id.in_(ids))).all())


def _not_self(actor: User, employee_id: uuid.UUID, what: str) -> None:
    if actor.employee_id == employee_id:
        raise forbidden("self_change_not_allowed", f"Another HR admin has to change your own {what}.")


# ---------------------------------------------------------------- components

def _comp(c: SalaryComponent) -> Comp:
    return Comp(id=str(c.id), name=c.name, code=c.code, kind=c.kind.value, method=c.method.value, value=c.value,
                base_code=c.base_code, base_cap=c.base_cap, gross_limit=c.gross_limit, slabs=c.slabs, prorate=c.prorate,
                position=c.position)


def component_out(c: SalaryComponent) -> ComponentOut:
    return ComponentOut(id=c.id, name=c.name, code=c.code, kind=c.kind, method=c.method, value=c.value, base_code=c.base_code,
                        base_cap=c.base_cap, gross_limit=c.gross_limit, slabs=c.slabs, prorate=c.prorate,
                        applies_by_default=c.applies_by_default, is_active=c.is_active, description=c.description,
                        basis=basis_text(_comp(c)), position=c.position)


def list_components(db: Session) -> list[ComponentOut]:
    return [component_out(c) for c in db.scalars(select(SalaryComponent).order_by(SalaryComponent.position, SalaryComponent.name)).all()]


def _validate_component(db: Session, data: ComponentIn, exclude: uuid.UUID | None = None) -> None:
    for field in ("code", "name"):
        q = select(SalaryComponent.id).where(func.lower(getattr(SalaryComponent, field)) == getattr(data, field).lower())
        if exclude:
            q = q.where(SalaryComponent.id != exclude)
        if db.scalar(q):
            raise conflict("component_exists", f"Another component already uses that {field}.", {field: "Already used."})
    if data.method == ComponentMethod.percent_of:
        base = db.scalar(select(SalaryComponent).where(func.lower(SalaryComponent.code) == data.base_code.lower()))
        if base is None or base.kind != ComponentKind.earning or base.id == exclude:
            raise bad_request("invalid_base", "Choose an earning to take the percentage of.", {"base_code": "Choose an earning."})
        if data.kind == ComponentKind.employer and base.method == ComponentMethod.remainder:
            raise bad_request("invalid_base", "An employer cost can’t be based on the earning that takes the rest of the CTC.",
                              {"base_code": "Not this one."})
    if data.method == ComponentMethod.remainder:
        q = select(SalaryComponent.id).where(SalaryComponent.method == ComponentMethod.remainder, SalaryComponent.is_active.is_(True))
        if exclude:
            q = q.where(SalaryComponent.id != exclude)
        if db.scalar(q):
            raise conflict("one_remainder", "Another earning already takes the rest of the CTC.", {"method": "Only one is allowed."})


def _set_fields(c: SalaryComponent, data: ComponentIn) -> None:
    for f in ("name", "code", "kind", "method", "value", "base_code", "base_cap", "gross_limit", "prorate",
              "applies_by_default", "description"):
        setattr(c, f, getattr(data, f))
    c.slabs = [{"up_to": str(s.up_to) if s.up_to is not None else None, "amount": str(s.amount)} for s in data.slabs] \
        if data.slabs else None


def create_component(db: Session, data: ComponentIn, actor: User, meta: RequestMeta) -> ComponentOut:
    _validate_component(db, data)
    c = SalaryComponent(position=(db.scalar(select(func.max(SalaryComponent.position))) or 0) + 1)
    _set_fields(c, data)
    db.add(c)
    db.flush()
    audit.record(db, "payroll.component.created", actor_id=actor.id, meta=meta, entity_type="salary_component", entity_id=c.id,
                 details={"name": c.name, "code": c.code, "basis": basis_text(_comp(c))})
    db.commit()
    return component_out(c)


def update_component(db: Session, comp_id: uuid.UUID, data: ComponentPatch, actor: User, meta: RequestMeta) -> ComponentOut:
    c = db.get(SalaryComponent, comp_id)
    if c is None:
        raise not_found("Component not found.")
    _validate_component(db, data, exclude=c.id)
    if c.code != data.code:
        dependents = db.scalars(select(SalaryComponent.name).where(SalaryComponent.base_code == c.code)).all()
        if dependents:
            raise conflict("in_use", f"{', '.join(dependents)} {'is' if len(dependents) == 1 else 'are'} worked out from this code.",
                           {"code": "Used by other components."})
    before = basis_text(_comp(c))
    _set_fields(c, data)
    c.is_active = data.is_active
    audit.record(db, "payroll.component.updated", actor_id=actor.id, meta=meta, entity_type="salary_component", entity_id=c.id,
                 details={"name": c.name, "before": before, "after": basis_text(_comp(c)), "active": c.is_active})
    db.commit()
    return component_out(c)


def reorder_components(db: Session, ids: list[uuid.UUID]) -> list[ComponentOut]:
    rows = {c.id: c for c in db.scalars(select(SalaryComponent)).all()}
    for i, cid in enumerate(ids):
        if cid in rows:
            rows[cid].position = i + 1
    db.commit()
    return list_components(db)


# A starting point HR can apply and then change. Statutory items are added switched off: the rates
# are examples to be confirmed with the company's accountant before use.
TEMPLATE = [
    dict(name="Basic", code="BASIC", kind="earning", method="percent_ctc", value=50, description="Example: half of CTC."),
    dict(name="House Rent Allowance", code="HRA", kind="earning", method="percent_of", value=40, base_code="BASIC"),
    dict(name="Special Allowance", code="SPECIAL", kind="earning", method="remainder"),
    dict(name="Bonus / incentive", code="BONUS", kind="earning", method="manual", prorate=False),
    dict(name="Employer PF", code="PF_ER", kind="employer", method="percent_of", value=12, base_code="BASIC", base_cap=15000,
         applies_by_default=False, description="Check the rate and wage ceiling with your accountant before switching on."),
    dict(name="Employer ESI", code="ESI_ER", kind="employer", method="percent_gross", value="3.25", gross_limit=21000,
         applies_by_default=False, description="Check the rate and gross limit with your accountant before switching on."),
    dict(name="Provident Fund", code="PF", kind="deduction", method="percent_of", value=12, base_code="BASIC", base_cap=15000,
         applies_by_default=False, description="Check the rate and wage ceiling with your accountant before switching on."),
    dict(name="ESI", code="ESI", kind="deduction", method="percent_gross", value="0.75", gross_limit=21000,
         applies_by_default=False, description="Check the rate and gross limit with your accountant before switching on."),
    dict(name="Professional Tax", code="PT", kind="deduction", method="slab", prorate=False, applies_by_default=False,
         slabs=[{"up_to": 15000, "amount": 0}, {"up_to": 20000, "amount": 150}, {"up_to": None, "amount": 200}],
         description="Telangana slabs as an example; confirm with your accountant before switching on."),
    dict(name="TDS (income tax)", code="TDS", kind="deduction", method="manual", prorate=False, applies_by_default=False,
         description="Enter each person’s monthly tax as worked out by your accountant."),
]


def apply_template(db: Session, actor: User, meta: RequestMeta) -> list[ComponentOut]:
    if db.scalar(select(SalaryComponent.id).limit(1)):
        raise conflict("not_empty", "The example can only be added when there are no components yet.")
    for i, t in enumerate(TEMPLATE):
        data = ComponentIn(**{k: v for k, v in t.items()})
        c = SalaryComponent(position=i + 1)
        _set_fields(c, data)
        db.add(c)
    audit.record(db, "payroll.component.template", actor_id=actor.id, meta=meta, entity_type="salary_component",
                 details={"count": len(TEMPLATE)})
    db.commit()
    return list_components(db)


# ---------------------------------------------------------------- one person's components

def comps_for(components: list[SalaryComponent], overrides: dict) -> list[Comp]:
    """The components that apply to someone, with their own values."""
    out = []
    for c in components:
        if not c.is_active:
            continue
        o = Override(**(overrides or {}).get(str(c.id), {}))
        if not (o.enabled if o.enabled is not None else c.applies_by_default):
            continue
        comp = _comp(c)
        if o.value is not None and c.method not in (ComponentMethod.remainder, ComponentMethod.slab, ComponentMethod.manual):
            comp.value = o.value
        out.append(comp)
    return out


def _active_components(db: Session) -> list[SalaryComponent]:
    return list(db.scalars(select(SalaryComponent).where(SalaryComponent.is_active.is_(True))
                           .order_by(SalaryComponent.position)).all())


def preview(db: Session, annual_ctc: Decimal, overrides: dict) -> PreviewOut:
    comps = db.scalars(select(SalaryComponent).order_by(SalaryComponent.position)).all()
    plain = {str(k): (v.model_dump() if hasattr(v, "model_dump") else v) for k, v in (overrides or {}).items()}
    manual = {c.id: Decimal(str(o.get("value"))) for c in comps_for(comps, plain) if c.method == "manual"
              for o in [plain.get(c.id, {})] if o.get("value") is not None}
    r = calculate(comps_for(comps, plain), annual_ctc, Decimal(1), manual)
    return PreviewOut(monthly_ctc=r.monthly_ctc, gross=r.gross, employer_costs=r.employer_costs, deductions=r.deductions,
                      net=r.net, lines=r.lines, exceptions=r.exceptions)


# ---------------------------------------------------------------- salaries

def _salary_out(db: Session, s: EmployeeSalary, names: dict, actor: User | None = None) -> SalaryOut:
    used = db.scalar(select(PayrollLine.id).where(PayrollLine.salary_id == s.id).limit(1)) is not None
    can_app = (
        actor is not None
        and "payroll.approve" in actor.permission_codes
        and actor.employee_id != s.employee_id
        and s.approval_status == SalaryApprovalStatus.waiting
    )
    return SalaryOut(
        id=s.id,
        effective_from=s.effective_from,
        annual_ctc=s.annual_ctc,
        monthly_ctc=(s.annual_ctc / 12).quantize(Decimal("1")),
        overrides={k: Override(**v) for k, v in (s.overrides or {}).items()},
        note=s.note,
        approval_status=s.approval_status.value,
        reviewed_by=names.get(s.reviewed_by_id),
        reviewed_at=s.reviewed_at,
        review_note=s.review_note,
        can_approve=can_app,
        created_by=names.get(s.created_by_id),
        created_at=s.created_at,
        can_delete=not used,
    )


def salary_on(db: Session, emp_id: uuid.UUID, d: date) -> EmployeeSalary | None:
    return db.scalar(
        select(EmployeeSalary)
        .where(
            EmployeeSalary.employee_id == emp_id,
            EmployeeSalary.effective_from <= d,
            EmployeeSalary.approval_status == SalaryApprovalStatus.approved,
        )
        .order_by(EmployeeSalary.effective_from.desc())
        .limit(1)
    )


def list_salaries(db: Session) -> list[SalaryRow]:
    today = att.org_today()
    comps = db.scalars(select(SalaryComponent).order_by(SalaryComponent.position)).all()
    people = db.scalars(select(Employee).where(Employee.employment_status == EmploymentStatus.active, staff())
                        .order_by(Employee.full_name)).unique().all()
    rows = []
    for p in people:
        cur = salary_on(db, p.id, today)
        nxt = db.scalar(
            select(EmployeeSalary)
            .where(
                EmployeeSalary.employee_id == p.id,
                EmployeeSalary.effective_from > today,
                EmployeeSalary.approval_status == SalaryApprovalStatus.approved,
            )
            .order_by(EmployeeSalary.effective_from)
            .limit(1)
        )
        waiting = db.scalar(
            select(EmployeeSalary.id)
            .where(EmployeeSalary.employee_id == p.id, EmployeeSalary.approval_status == SalaryApprovalStatus.waiting)
            .limit(1)
        ) is not None
        names = _names(db, {
            cur.created_by_id if cur else None,
            cur.reviewed_by_id if cur else None,
            nxt.created_by_id if nxt else None,
            nxt.reviewed_by_id if nxt else None,
        })
        gross = net = None
        if cur:
            r = calculate(comps_for(comps, cur.overrides), cur.annual_ctc)
            gross, net = r.gross, r.net
        rows.append(SalaryRow(
            employee=emp_service.to_list_item(p),
            current=_salary_out(db, cur, names) if cur else None,
            upcoming=_salary_out(db, nxt, names) if nxt else None,
            monthly_gross=gross,
            monthly_net=net,
            not_paid_through_payroll=bool(p.not_paid_through_payroll),
            waiting_approval=waiting,
        ))
    return rows


def salary_detail(db: Session, actor: User, emp: Employee) -> SalaryDetail:
    history = db.scalars(select(EmployeeSalary).where(EmployeeSalary.employee_id == emp.id)
                         .order_by(EmployeeSalary.effective_from.desc())).all()
    names = _names(db, {h.created_by_id for h in history} | {h.reviewed_by_id for h in history})
    cur = salary_on(db, emp.id, att.org_today()) or (history[-1] if history else None)
    return SalaryDetail(
        employee=emp_service.to_list_item(emp),
        history=[_salary_out(db, h, names, actor) for h in history],
        preview=preview(db, cur.annual_ctc, cur.overrides) if cur else None,
        can_edit=actor.employee_id != emp.id,
        not_paid_through_payroll=bool(emp.not_paid_through_payroll),
    )


def _finalized_month_covering(db: Session, d: date) -> PayrollRun | None:
    return db.scalar(select(PayrollRun).where(
        PayrollRun.status.in_(LOCKED_RUN_STATUSES),
        PayrollRun.month >= d.replace(day=1),
    ).limit(1))


def _notify_salary_perm(
    db: Session,
    permission: str,
    *,
    actor: User,
    emp: Employee,
    kind: str,
    text: str,
    email_template: str,
    email_context: dict,
) -> list[OutgoingEmail]:
    holders = notif.users_with_permission(db, permission)
    excluded = {uid for uid in (actor.employee_id, emp.id) if uid}
    targets = [u for u in holders if u.employee_id not in excluded]
    if not targets:
        targets = [u for u in holders if u.employee_id != emp.id]
    emails: list[OutgoingEmail] = []
    recipient_ids: list[uuid.UUID] = []
    for u in targets:
        u_emp = u.employee
        addr = (u_emp.work_email or u_emp.personal_email) if u_emp else u.email
        if addr:
            ctx = {**email_context, "full_name": u_emp.full_name if u_emp else u.email}
            emails.append(queue_email(db, to=addr, template=email_template, related_user_id=u.id, context=ctx))
        recipient_ids.append(u.id)
    if recipient_ids:
        notif.notify_many(
            db,
            recipient_ids,
            kind,
            "payroll",
            text,
            link=f"/hr/payroll/salaries?employee={emp.id}",
            entity=("employee", emp.id),
            actor_id=actor.id,
        )
    return emails


def add_salary(db: Session, actor: User, emp: Employee, data: SalaryIn, meta: RequestMeta) -> list[OutgoingEmail]:
    _not_self(actor, emp.id, "salary")
    locked = _finalized_month_covering(db, data.effective_from)
    if locked:
        raise conflict("month_finalized", f"Payroll for {locked.month.strftime('%B %Y')} is finalised. Choose a date after it, "
                       "or reopen that month first.", {"effective_from": "Inside a finalised month."})
    if emp.date_of_joining and data.effective_from < emp.date_of_joining:
        raise bad_request("invalid_date", "That’s before they joined.", {"effective_from": "Before the joining date."})
    known = {str(i) for i in db.scalars(select(SalaryComponent.id)).all()}
    overrides = {str(k): v.model_dump(mode="json", exclude_none=True) for k, v in data.overrides.items()
                 if str(k) in known and (v.enabled is not None or v.value is not None)}
    s = EmployeeSalary(
        employee_id=emp.id,
        effective_from=data.effective_from,
        annual_ctc=data.annual_ctc,
        overrides=overrides,
        note=data.note,
        approval_status=SalaryApprovalStatus.waiting,
        created_by_id=actor.id,
    )
    db.add(s)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict("date_taken", "There’s already a salary from that date. Choose another date.",
                       {"effective_from": "Already has a salary."}) from None
    prev = db.scalar(select(EmployeeSalary).where(EmployeeSalary.employee_id == emp.id, EmployeeSalary.effective_from < data.effective_from)
                     .order_by(EmployeeSalary.effective_from.desc()).limit(1))
    actor_name = actor.employee.full_name if actor.employee else actor.email
    emails = _notify_salary_perm(
        db,
        "payroll.approve",
        actor=actor,
        emp=emp,
        kind="salary_change_submitted",
        text=f"Pay change for {emp.full_name} ({emp.employee_code}) is waiting for approval",
        email_template="salary_change_submitted",
        email_context={
            "employee_name": emp.full_name,
            "employee_code": emp.employee_code,
            "effective_from": data.effective_from.isoformat(),
            "by": actor_name,
        },
    )
    audit.record(db, "payroll.salary.set", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "effective_from": data.effective_from.isoformat(),
                          "annual_ctc": str(data.annual_ctc), "previous_ctc": str(prev.annual_ctc) if prev else None,
                          "overrides": len(overrides)})
    db.commit()
    return emails


def review_salary(db: Session, actor: User, emp: Employee, salary_id: uuid.UUID, approve_sal: bool, note: str | None,
                  meta: RequestMeta) -> list[OutgoingEmail]:
    _not_self(actor, emp.id, "salary")
    s = db.get(EmployeeSalary, salary_id)
    if s is None or s.employee_id != emp.id:
        raise not_found("Salary not found.")
    if s.approval_status != SalaryApprovalStatus.waiting:
        raise conflict("already_reviewed", "This salary change has already been reviewed.")
    if not approve_sal and (not note or len(note.strip()) < 3):
        raise bad_request("note_required", "Add a short reason for returning this salary.", {"note": "Required when returning."})
    s.approval_status = SalaryApprovalStatus.approved if approve_sal else SalaryApprovalStatus.returned
    s.reviewed_by_id = actor.id
    s.reviewed_at = _now()
    s.review_note = note
    actor_name = actor.employee.full_name if actor.employee else actor.email
    if approve_sal:
        emails = _notify_salary_perm(
            db,
            "payroll.manage",
            actor=actor,
            emp=emp,
            kind="salary_change_approved",
            text=f"Pay change for {emp.full_name} ({emp.employee_code}) was approved",
            email_template="salary_change_approved",
            email_context={
                "employee_name": emp.full_name,
                "employee_code": emp.employee_code,
                "effective_from": s.effective_from.isoformat(),
                "by": actor_name,
            },
        )
        audit.record(db, "payroll.salary.approved", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                     details={"employee_id": emp.employee_code, "effective_from": s.effective_from.isoformat()})
    else:
        emails = _notify_salary_perm(
            db,
            "payroll.manage",
            actor=actor,
            emp=emp,
            kind="salary_change_returned",
            text=f"Pay change for {emp.full_name} ({emp.employee_code}) was returned",
            email_template="salary_change_returned",
            email_context={
                "employee_name": emp.full_name,
                "employee_code": emp.employee_code,
                "effective_from": s.effective_from.isoformat(),
                "by": actor_name,
                "note": note,
            },
        )
        audit.record(db, "payroll.salary.returned", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                     details={"employee_id": emp.employee_code, "effective_from": s.effective_from.isoformat(), "note": note})
    db.commit()
    return emails


def set_not_paid_through_payroll(db: Session, actor: User, emp: Employee, value: bool, meta: RequestMeta) -> None:
    _not_self(actor, emp.id, "salary")
    emp.not_paid_through_payroll = value
    audit.record(db, "payroll.employee.not_paid_toggled", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "not_paid_through_payroll": value})
    db.commit()


def delete_salary(db: Session, actor: User, emp: Employee, salary_id: uuid.UUID, meta: RequestMeta) -> None:
    _not_self(actor, emp.id, "salary")
    s = db.get(EmployeeSalary, salary_id)
    if s is None or s.employee_id != emp.id:
        raise not_found("Salary not found.")
    if db.scalar(select(PayrollLine.id).where(PayrollLine.salary_id == s.id).limit(1)):
        raise conflict("in_use", "This salary has been used in a payroll run, so it’s kept. Add a new revision instead.")
    audit.record(db, "payroll.salary.removed", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "effective_from": s.effective_from.isoformat(), "annual_ctc": str(s.annual_ctc)})
    db.delete(s)
    db.commit()


# ---------------------------------------------------------------- the month's inputs

def _month_range(month: date) -> tuple[date, date]:
    start = month.replace(day=1)
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return start, end


def _days(a: date, b: date):
    d = a
    while d <= b:
        yield d
        d += timedelta(days=1)


def third_working_day(next_month_start: date, holidays: set[date]) -> date:
    """3rd working day (Mon-Sat, not holidays) of the given month."""
    count = 0
    d = next_month_start
    while True:
        if d.weekday() < 6 and d not in holidays:
            count += 1
            if count == 3:
                return d
        d += timedelta(days=1)


def absences_deductible(db: Session, emp: Employee, month_start: date, holidays: set[date] | None = None) -> bool:
    """True when month_start's absences can be deducted (after monthly timesheet approval from Jan 2027)."""
    from app.services import monthly_timesheets as mts

    if month_start >= mts.SWITCHOVER_DATE:
        return mts.is_month_approved(db, emp.id, month_start)
    next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
    if holidays is None:
        holidays = set(att.load_context(db, [], next_month, next_month + timedelta(days=15)).holidays)
    return att.org_today() > third_working_day(next_month, holidays)


def _inputs(db: Session, emp: Employee, start: date, end: date, settings: dict, extra: Decimal,
            removed_auto: Decimal = ZERO) -> dict:
    from app.services import leave as leave_service  # leave imports attendance; keep payroll importable on its own

    first = max(start, emp.date_of_joining) if emp.date_of_joining else start
    last = min(end, emp.date_of_exit) if emp.date_of_exit else end
    working = settings["lop_basis"] == "working"
    if working:
        shift = att.shift_for(emp, att.default_shift(db))
        holidays = set(att.load_context(db, [], start, end).holidays)
        is_work = lambda d: d not in holidays and att.rules_on(shift, d) is not None  # noqa: E731
        period = Decimal(sum(1 for d in _days(start, end) if is_work(d)))
        employed = Decimal(sum(1 for d in _days(first, last) if is_work(d))) if first <= last else ZERO
    else:
        period = Decimal((end - start).days + 1)
        employed = Decimal((last - first).days + 1) if first <= last else ZERO
    leave_unpaid = ZERO
    absent_unpaid = ZERO
    correctable_absent = ZERO
    late_count = 0
    late_penalty = ZERO
    if first <= last:
        for lr in db.scalars(select(LeaveRequest).where(
                LeaveRequest.employee_id == emp.id, LeaveRequest.status == LeaveStatus.approved,
                LeaveRequest.start_date <= last, LeaveRequest.end_date >= first)).unique().all():
            if not lr.leave_type.is_paid:
                leave_unpaid += leave_service.count_days(db, emp, lr.leave_type, max(lr.start_date, first), min(lr.end_date, last),
                                                         lr.half_day, skip=lr.worked_dates)
            elif getattr(lr, "unpaid_days", ZERO) and lr.unpaid_days > 0:
                leave_unpaid += leave_service.unpaid_days_in_period(db, emp, lr, first, last)
        past_end = min(last, att.org_today() - timedelta(days=1))
        if first <= past_end:
            ctx = att.load_context(db, [emp.id], first, min(last, att.org_today()))
            deduct_absences = absences_deductible(db, emp, start)
            for d in _days(first, past_end):
                day_out = att.build_day(emp, d, ctx)
                if day_out.late:
                    late_count += 1
                if settings.get("absent_as_unpaid"):
                    day_absent = Decimal(1) if day_out.status == "absent" else (Decimal("0.5") if day_out.status == "half_day" else ZERO)
                    if deduct_absences:
                        absent_unpaid += day_absent
                    else:
                        correctable_absent += day_absent
            late_penalty = Decimal(late_count // 3) * Decimal("0.5")
    auto_unpaid = absent_unpaid + late_penalty
    removed = min(auto_unpaid, max(ZERO, removed_auto))
    unpaid = leave_unpaid + (auto_unpaid - removed)
    paid = max(ZERO, employed - unpaid - extra)
    return {"period": period, "employed": employed, "unpaid": unpaid, "paid": paid,
            "late_count": late_count, "late_penalty_days": late_penalty,
            "auto_unpaid_days": auto_unpaid, "auto_unpaid_removed_days": removed,
            "correctable_absent_days": correctable_absent,
            "factor": (paid / period) if period else ZERO}


def _snapshot(emp: Employee) -> dict:
    return {
        "id": str(emp.id), "employee_id": emp.employee_code, "full_name": emp.full_name,
        "designation": emp.designation.name if emp.designation else None, "department": emp.department.name if emp.department else None,
        "location": emp.location.name if emp.location else None,
        "date_of_joining": emp.date_of_joining.isoformat() if emp.date_of_joining else None,
        "date_of_exit": emp.date_of_exit.isoformat() if emp.date_of_exit else None,
        "pan": crypto.mask_pan(crypto.decrypt(emp.pan_encrypted)), "bank_name": emp.bank_name, "bank_ifsc": emp.bank_ifsc,
        "bank_account": crypto.mask_account(crypto.decrypt(emp.bank_account_encrypted)),
    }


def _fmt_days(days: Decimal) -> str:
    d = Decimal(days)
    if d == d.to_integral_value():
        return str(int(d))
    return str(d.normalize())


def _locked_month_per_day(db: Session, line: PayrollLine, run: PayrollRun) -> Decimal:
    """Per-day rate for prorated earnings in the locked month, using the same calculation as the run."""
    period = Decimal(line.period_days or 0)
    if period <= ZERO or not line.annual_ctc:
        return ZERO
    _, end = _month_range(run.month)
    sal = db.get(EmployeeSalary, line.salary_id) if line.salary_id else salary_on(db, line.employee_id, end)
    all_comps = _active_components(db)
    prorated_ids = {str(c.id) for c in all_comps if c.kind == ComponentKind.earning and c.prorate}
    comps = comps_for(all_comps, sal.overrides if sal else {})
    full = calculate(comps, line.annual_ctc, Decimal(1))
    prorated_total = sum((Decimal(item["amount"]) for item in full.lines if item["component_id"] in prorated_ids), ZERO)
    return prorated_total / period


def record_locked_month_adjustment(
    db: Session,
    emp: Employee,
    target_date: date,
    *,
    cause_type: str,
    cause_id: uuid.UUID | None,
    reason: str,
    actor: User,
) -> PayrollAdjustment | None:
    """Record a next-month payroll adjustment when an attendance or leave change alters unpaid days in a locked month."""
    month = target_date.replace(day=1)
    run = db.scalar(select(PayrollRun).where(PayrollRun.month == month, PayrollRun.status.in_(LOCKED_RUN_STATUSES)).limit(1))
    if run is None:
        return None
    line = next((x for x in run.lines if x.employee_id == emp.id), None)
    if line is None:
        return None
    start, end = _month_range(month)
    cur_inputs = _inputs(
        db,
        emp,
        start,
        end,
        run.settings,
        Decimal(line.extra_unpaid_days or 0),
        Decimal(line.auto_unpaid_removed_days or 0),
    )
    existing_days = Decimal(
        db.scalar(
            select(func.coalesce(func.sum(PayrollAdjustment.days), 0)).where(
                PayrollAdjustment.employee_id == emp.id,
                PayrollAdjustment.source_month == month,
            )
        )
        or 0
    )
    delta = cur_inputs["paid"] - (Decimal(line.paid_days) + existing_days)
    if delta == ZERO:
        return None
    per_day = _locked_month_per_day(db, line, run)
    amount = rupees(per_day * delta)
    adj = PayrollAdjustment(
        employee_id=emp.id,
        source_month=month,
        days=delta,
        amount=amount,
        cause_type=cause_type,
        cause_id=cause_id,
        reason=reason[:300],
    )
    db.add(adj)
    audit.record(
        db,
        "payroll.adjustment.created",
        actor_id=actor.id,
        entity_type="payroll_run",
        entity_id=run.id,
        details={
            "employee_id": emp.employee_code,
            "source_month": month.isoformat(),
            "days": str(delta),
            "cause_type": cause_type,
        },
    )
    return adj


def _waiting_adjustments_for(db: Session, emp_id: uuid.UUID, before_month: date) -> list[PayrollAdjustment]:
    return list(
        db.scalars(
            select(PayrollAdjustment)
            .where(
                PayrollAdjustment.employee_id == emp_id,
                PayrollAdjustment.settled_run_id.is_(None),
                PayrollAdjustment.settled_by_hand.is_(False),
                PayrollAdjustment.source_month < before_month,
            )
            .order_by(PayrollAdjustment.source_month, PayrollAdjustment.created_at)
        ).all()
    )


def _calc_line(db: Session, line: PayrollLine, run: PayrollRun, components: list[SalaryComponent]) -> None:
    start, end = _month_range(run.month)
    emp = line.employee
    sal = salary_on(db, emp.id, min(end, emp.date_of_exit) if emp.date_of_exit else end)
    inputs = _inputs(db, emp, start, end, run.settings, Decimal(line.extra_unpaid_days or 0),
                     Decimal(line.auto_unpaid_removed_days or 0))
    comps = comps_for(components, sal.overrides if sal else {})
    manual = {k: Decimal(str(v)) for k, v in (line.manual or {}).items()}
    from app.models.reimbursement import ReimbursementClaim, ReimbursementPayoutMode, ReimbursementStatus
    reimb_claims = db.scalars(
        select(ReimbursementClaim).where(
            ReimbursementClaim.employee_id == emp.id,
            ReimbursementClaim.status == ReimbursementStatus.verified,
            ReimbursementClaim.payout_mode == ReimbursementPayoutMode.payroll,
            ReimbursementClaim.payroll_month == run.month,
        )
    ).all()
    included_claims: dict[str, list[str]] = {}
    for rc in reimb_claims:
        if rc.payroll_component_id:
            cid = str(rc.payroll_component_id)
            manual[cid] = manual.get(cid, ZERO) + Decimal(rc.amount)
            included_claims.setdefault(cid, []).append(str(rc.id))
    adjs = _waiting_adjustments_for(db, emp.id, run.month)
    adj_items = [
        {
            "id": str(a.id),
            "code": f"ADJ_{a.source_month.strftime('%Y_%m')}",
            "name": f"Adjustment for {a.source_month.strftime('%B %Y')}: {_fmt_days(a.days)} day(s)",
            "amount": a.amount,
        }
        for a in adjs
    ]
    r = calculate(comps, sal.annual_ctc if sal else ZERO, inputs["factor"], manual, adjustments=adj_items)
    if included_claims:
        for item in r.lines:
            cids = included_claims.get(str(item.get("component_id")))
            if cids:
                item["claim_ids"] = cids
    issues = list(r.exceptions)
    if not emp.bank_account_encrypted or not emp.bank_ifsc:
        issues.append({"level": "warn", "message": "No bank account on file."})
    changed = db.scalar(select(EmployeeSalary.effective_from).where(
        EmployeeSalary.employee_id == emp.id,
        EmployeeSalary.effective_from > start,
        EmployeeSalary.effective_from <= end,
        EmployeeSalary.approval_status == SalaryApprovalStatus.approved,
    ))
    if changed:
        issues.append({"level": "warn", "message": f"Salary changed on {changed.strftime('%d %b')}; the whole month uses the new "
                                                   "salary. Add a manual amount if part of the month should differ."})
    waiting_sal = db.scalar(select(EmployeeSalary.id).where(
        EmployeeSalary.employee_id == emp.id,
        EmployeeSalary.effective_from <= end,
        EmployeeSalary.approval_status == SalaryApprovalStatus.waiting,
    ).limit(1)) is not None
    if waiting_sal:
        issues.append({"level": "warn", "message": "Salary change waiting for Director approval."})
    if inputs["correctable_absent_days"] > 0:
        issues.append({"level": "warn", "message": f"Absent, still correctable ({inputs['correctable_absent_days']} d)"})
    from app.services import monthly_timesheets as mts
    if start >= mts.SWITCHOVER_DATE and not mts.is_month_approved(db, emp.id, start):
        issues.append({"level": "warn", "message": "Monthly timesheet not approved."})
    if inputs["paid"] == 0 and inputs["employed"] > 0:
        issues.append({"level": "warn", "message": "No paid days this month."})
    line.salary_id = sal.id if sal else None
    line.annual_ctc = sal.annual_ctc if sal else ZERO
    line.monthly_ctc = r.monthly_ctc
    line.period_days, line.employed_days = inputs["period"], inputs["employed"]
    line.leave_unpaid_days, line.paid_days = inputs["unpaid"], inputs["paid"]
    line.late_count, line.late_penalty_days = inputs["late_count"], inputs["late_penalty_days"]
    line.auto_unpaid_days, line.auto_unpaid_removed_days = inputs["auto_unpaid_days"], inputs["auto_unpaid_removed_days"]
    line.gross, line.employer_costs, line.deductions, line.net = r.gross, r.employer_costs, r.deductions, r.net
    line.breakdown = r.lines
    line.exceptions = issues
    line.employee_snapshot = _snapshot(emp)


def _people_for(db: Session, start: date, end: date) -> tuple[list[Employee], list[Employee]]:
    people = db.scalars(select(Employee).where(
        staff(),
        or_(Employee.date_of_joining.is_(None), Employee.date_of_joining <= end),
        or_(Employee.date_of_exit.is_(None), Employee.date_of_exit >= start),
        or_(Employee.employment_status == EmploymentStatus.active, Employee.date_of_exit >= start),
    ).order_by(Employee.full_name)).unique().all()
    paid, missing = [], []
    for p in people:
        if p.not_paid_through_payroll:
            continue
        (paid if salary_on(db, p.id, min(end, p.date_of_exit) if p.date_of_exit else end) else missing).append(p)
    return paid, missing


# ---------------------------------------------------------------- runs

def _event(db: Session, run: PayrollRun, action: str, actor: User, note: str | None = None) -> None:
    db.add(RunEvent(run_id=run.id, action=action, note=note, actor_id=actor.id))


def get_run(db: Session, month: date) -> PayrollRun:
    run = db.scalar(select(PayrollRun).where(PayrollRun.month == month.replace(day=1)))
    if run is None:
        raise not_found("No payroll for that month yet.")
    return run


def start_run(db: Session, actor: User, month: date, meta: RequestMeta) -> PayrollRun:
    month = month.replace(day=1)
    if month > att.org_today().replace(day=1):
        raise bad_request("future_month", "Payroll can be run for this month or earlier.")
    if db.scalar(select(PayrollRun.id).where(PayrollRun.month == month)):
        raise conflict("run_exists", "Payroll for that month has already been started.")
    components = _active_components(db)
    if not any(c.kind == ComponentKind.earning for c in components):
        raise bad_request("no_components", "Set up salary components first (at least one earning).")
    run = PayrollRun(month=month, created_by_id=actor.id, settings=settings_service.get(db, "payroll"))
    db.add(run)
    db.flush()
    start, end = _month_range(month)
    people, _ = _people_for(db, start, end)
    for p in people:
        line = PayrollLine(run_id=run.id, employee_id=p.id, manual=_default_manual(db, p.id, end), extra_unpaid_days=ZERO)
        line.employee = p
        run.lines.append(line)
        _calc_line(db, line, run, components)
    run.calculated_at = _now()
    _event(db, run, "started", actor)
    audit.record(db, "payroll.run.started", actor_id=actor.id, meta=meta, entity_type="payroll_run", entity_id=run.id,
                 details={"month": month.isoformat(), "people": len(people)})
    db.commit()
    return run


def _default_manual(db: Session, emp_id: uuid.UUID, end: date) -> dict:
    """Manual items someone's salary carries a usual amount for (e.g. a fixed monthly TDS)."""
    sal = salary_on(db, emp_id, end)
    if not sal:
        return {}
    return {k: str(v["value"]) for k, v in (sal.overrides or {}).items() if v.get("value") is not None
            and db.scalar(select(SalaryComponent.method).where(SalaryComponent.id == uuid.UUID(k))) == ComponentMethod.manual}


def recalculate(db: Session, actor: User, run: PayrollRun, meta: RequestMeta) -> None:
    if run.status not in EDITABLE_RUN_STATUSES:
        raise conflict("locked", "This run is locked. Return or reopen it before recalculating.")
    components = _active_components(db)
    start, end = _month_range(run.month)
    people, _ = _people_for(db, start, end)
    existing = {line.employee_id: line for line in run.lines}
    for p in people:
        if p.id not in existing:
            line = PayrollLine(run_id=run.id, employee_id=p.id, manual=_default_manual(db, p.id, end), extra_unpaid_days=ZERO)
            line.employee = p
            run.lines.append(line)
            existing[p.id] = line
    keep = {p.id for p in people}
    for line in list(run.lines):
        if line.employee_id not in keep:
            run.lines.remove(line)
        else:
            _calc_line(db, line, run, components)
    run.settings = settings_service.get(db, "payroll")
    run.calculated_at = _now()
    _event(db, run, "recalculated", actor)
    audit.record(db, "payroll.run.recalculated", actor_id=actor.id, meta=meta, entity_type="payroll_run", entity_id=run.id,
                 details={"month": run.month.isoformat()})
    db.commit()


def update_line(db: Session, actor: User, run: PayrollRun, line_id: uuid.UUID, data: LineIn, meta: RequestMeta) -> PayrollLine:
    if run.status not in EDITABLE_RUN_STATUSES:
        raise conflict("locked", "This run is locked. Return or reopen it before changing it.")
    line = next((x for x in run.lines if x.id == line_id), None)
    if line is None:
        raise not_found("Line not found.")
    _not_self(actor, line.employee_id, "pay")
    manual_ids = {str(c.id) for c in _active_components(db) if c.method == ComponentMethod.manual}
    before = {"manual": line.manual, "extra_unpaid_days": str(line.extra_unpaid_days), "on_hold": line.on_hold}
    line.manual = {str(k): str(v) for k, v in data.manual.items() if str(k) in manual_ids and v > 0}
    line.extra_unpaid_days = data.extra_unpaid_days
    line.on_hold = data.on_hold
    line.note = data.note
    _calc_line(db, line, run, _active_components(db))
    audit.record(db, "payroll.line.updated", actor_id=actor.id, meta=meta, entity_type="payroll_run", entity_id=run.id,
                 details={"month": run.month.isoformat(), "employee_id": line.employee.employee_code, "before": before,
                          "after": {"manual": line.manual, "extra_unpaid_days": str(line.extra_unpaid_days), "on_hold": line.on_hold},
                          "note": data.note})
    db.commit()
    return line


def remove_auto_unpaid(db: Session, actor: User, run: PayrollRun, line_id: uuid.UUID, days: Decimal | None,
                       reason: str, meta: RequestMeta) -> PayrollLine:
    if run.status not in EDITABLE_RUN_STATUSES:
        raise conflict("locked", "This run is locked. Return or reopen it before changing it.")
    line = next((x for x in run.lines if x.id == line_id), None)
    if line is None:
        raise not_found("Payroll line not found.")
    if line.employee_id == actor.employee_id:
        raise forbidden("self_change_not_allowed", "Ask another HR admin to change your own pay.")
    auto = Decimal(line.auto_unpaid_days or 0)
    if auto <= ZERO:
        raise bad_request("no_auto_unpaid", "There are no automatically counted unpaid days to remove.")
    target = auto if days is None else min(auto, days)
    line.auto_unpaid_removed_days = target
    line.auto_unpaid_remove_reason = reason
    line.auto_unpaid_removed_by_id = actor.id
    _calc_line(db, line, run, _active_components(db))
    audit.record(db, "payroll.line.auto_unpaid_removed", actor_id=actor.id, meta=meta, entity_type="payroll_line",
                 entity_id=line.id, details={"month": run.month.isoformat(), "employee_id": line.employee.employee_code,
                                             "removed_days": str(target), "reason": reason})
    db.commit()
    return line


def _due_date(month: date) -> date:
    if month.month == 12:
        return date(month.year + 1, 1, 5)
    return date(month.year, month.month + 1, 5)


def _notify_perm(
    db: Session,
    permission: str,
    *,
    actor: User,
    kind: str,
    text: str,
    run: PayrollRun,
    email_template: str,
    email_context: dict,
    exclude_employee_ids: set[uuid.UUID] | None = None,
) -> list[OutgoingEmail]:
    holders = notif.users_with_permission(db, permission)
    excluded = exclude_employee_ids or set()
    targets = [u for u in holders if u.employee_id not in excluded]
    if not targets:
        targets = holders
    emails: list[OutgoingEmail] = []
    recipient_ids: list[uuid.UUID] = []
    for u in targets:
        emp = u.employee
        addr = (emp.work_email or emp.personal_email) if emp else u.email
        if addr:
            ctx = {**email_context, "full_name": emp.full_name if emp else u.email}
            emails.append(queue_email(db, to=addr, template=email_template, related_user_id=u.id, context=ctx))
        recipient_ids.append(u.id)
    if recipient_ids:
        notif.notify_many(
            db,
            recipient_ids,
            kind,
            "payroll",
            text,
            link=f"/hr/payroll/{run.month.strftime('%Y-%m')}",
            entity=("payroll_run", run.id),
            actor_id=actor.id,
        )
    return emails


def _validate_run_ready(run: PayrollRun) -> list[PayrollLine]:
    paid = [line for line in run.lines if not line.on_hold]
    blocked = [line for line in paid if any(e["level"] == "block" for e in line.exceptions)]
    if blocked:
        names = ", ".join(line.employee.full_name for line in blocked[:3])
        raise conflict("has_problems", f"Fix the problems first ({names}{' and others' if len(blocked) > 3 else ''}), "
                       "or put them on hold.")
    if not paid:
        raise conflict("nobody", "Nobody is being paid in this run.")
    return paid


def _line_adjustment_ids(line: PayrollLine) -> set[uuid.UUID]:
    ids: set[uuid.UUID] = set()
    for item in (line.breakdown or []):
        raw = item.get("adjustment_id")
        if raw:
            ids.add(uuid.UUID(str(raw)))
    return ids


def _line_claim_ids(line: PayrollLine) -> set[uuid.UUID]:
    ids: set[uuid.UUID] = set()
    for item in (line.breakdown or []):
        for raw in (item.get("claim_ids") or []):
            ids.add(uuid.UUID(str(raw)))
    return ids


def _check_run_not_stale(db: Session, run: PayrollRun, paid: list[PayrollLine]) -> None:
    from app.models.reimbursement import ReimbursementClaim, ReimbursementPayoutMode, ReimbursementStatus

    included_claims: set[uuid.UUID] = set()
    for line in paid:
        waiting_ids = {a.id for a in _waiting_adjustments_for(db, line.employee_id, run.month)}
        if waiting_ids - _line_adjustment_ids(line):
            raise conflict("stale_calculation", "Something changed since this run was calculated. Recalculate first.")
        included_claims |= _line_claim_ids(line)

    on_hold_ids = {line.employee_id for line in run.lines if line.on_hold}
    verified_claims = db.scalars(
        select(ReimbursementClaim.id).where(
            ReimbursementClaim.status == ReimbursementStatus.verified,
            ReimbursementClaim.payout_mode == ReimbursementPayoutMode.payroll,
            ReimbursementClaim.payroll_month == run.month,
            ReimbursementClaim.employee_id.notin_(on_hold_ids) if on_hold_ids else True,
        )
    ).all()
    if set(verified_claims) - included_claims:
        raise conflict("stale_calculation", "Something changed since this run was calculated. Recalculate first.")


def submit(db: Session, actor: User, run: PayrollRun, meta: RequestMeta) -> list[OutgoingEmail]:
    if run.status not in EDITABLE_RUN_STATUSES:
        raise conflict("locked", "Only a draft or returned run can be sent for verification.")
    paid = _validate_run_ready(run)
    _check_run_not_stale(db, run, paid)
    run.status = RunStatus.submitted
    run.submitted_by_id = actor.id
    run.submitted_at = _now()
    run.verified_by_id = None
    run.verified_at = None
    run.approved_by_id = None
    run.approved_at = None
    month_label = run.month.strftime("%B %Y")
    emails = _notify_perm(
        db,
        "payroll.verify",
        actor=actor,
        kind="payroll_submitted",
        text=f"Payroll for {month_label} is waiting for verification",
        run=run,
        email_template="payroll_submitted",
        email_context={"month": month_label},
        exclude_employee_ids={actor.employee_id} if actor.employee_id else None,
    )
    _event(db, run, "submitted", actor)
    audit.record(db, "payroll.run.submitted", actor_id=actor.id, meta=meta, entity_type="payroll_run", entity_id=run.id,
                 details={"month": run.month.isoformat()})
    db.commit()
    return emails


def verify(db: Session, actor: User, run: PayrollRun, meta: RequestMeta) -> list[OutgoingEmail]:
    if run.status != RunStatus.submitted:
        raise conflict("not_submitted", "Only a submitted run can be verified.")
    if run.submitted_by_id == actor.id:
        raise forbidden("same_person", "A different person must verify the run you prepared.")
    run.status = RunStatus.verified
    run.verified_by_id = actor.id
    run.verified_at = _now()
    month_label = run.month.strftime("%B %Y")
    excluded = {uid for uid in (actor.employee_id,) if uid}
    if run.submitted_by_id:
        sub_user = db.get(User, run.submitted_by_id)
        if sub_user and sub_user.employee_id:
            excluded.add(sub_user.employee_id)
    emails = _notify_perm(
        db,
        "payroll.approve",
        actor=actor,
        kind="payroll_verified",
        text=f"Payroll for {month_label} is waiting for your approval",
        run=run,
        email_template="payroll_verified",
        email_context={"month": month_label},
        exclude_employee_ids=excluded,
    )
    _event(db, run, "verified", actor)
    audit.record(db, "payroll.run.verified", actor_id=actor.id, meta=meta, entity_type="payroll_run", entity_id=run.id,
                 details={"month": run.month.isoformat()})
    db.commit()
    return emails


def approve(db: Session, actor: User, run: PayrollRun, meta: RequestMeta) -> list[OutgoingEmail]:
    if run.status != RunStatus.verified:
        raise conflict("not_verified", "Only a verified run can be approved.")
    if actor.id in (run.submitted_by_id, run.verified_by_id):
        raise forbidden("same_person", "Prepare, verify, and approve must be done by three different people.")
    run.status = RunStatus.approved
    run.approved_by_id = actor.id
    run.approved_at = _now()
    month_label = run.month.strftime("%B %Y")
    emails = _notify_perm(
        db,
        "payroll.verify",
        actor=actor,
        kind="payroll_approved",
        text=f"Payroll for {month_label} is approved and waiting for payment",
        run=run,
        email_template="payroll_approved",
        email_context={"month": month_label},
    )
    _event(db, run, "approved", actor)
    audit.record(db, "payroll.run.approved", actor_id=actor.id, meta=meta, entity_type="payroll_run", entity_id=run.id,
                 details={"month": run.month.isoformat()})
    db.commit()
    return emails


def return_run(db: Session, actor: User, run: PayrollRun, note: str, meta: RequestMeta) -> list[OutgoingEmail]:
    if run.status not in (RunStatus.submitted, RunStatus.verified, RunStatus.approved):
        raise conflict("cannot_return", "Only a submitted, verified, or approved run can be returned.")
    if run.status == RunStatus.submitted and "payroll.verify" not in actor.permission_codes:
        raise forbidden("forbidden", "Finance must return a submitted run.")
    if run.status == RunStatus.verified and "payroll.approve" not in actor.permission_codes:
        raise forbidden("forbidden", "The Director must return a verified run.")
    run.status = RunStatus.returned
    month_label = run.month.strftime("%B %Y")
    actor_name = actor.employee.full_name if actor.employee else actor.email
    emails = _notify_perm(
        db,
        "payroll.manage",
        actor=actor,
        kind="payroll_returned",
        text=f"Payroll for {month_label} was returned to HR",
        run=run,
        email_template="payroll_returned",
        email_context={"month": month_label, "by": actor_name, "note": note},
        exclude_employee_ids={actor.employee_id} if actor.employee_id else None,
    )
    _event(db, run, "returned", actor, note)
    audit.record(db, "payroll.run.returned", actor_id=actor.id, meta=meta, entity_type="payroll_run", entity_id=run.id,
                 details={"month": run.month.isoformat(), "note": note})
    db.commit()
    return emails


def record_payment(db: Session, actor: User, run: PayrollRun, transfer_date: date, bank_reference: str,
                   meta: RequestMeta) -> list[OutgoingEmail]:
    if run.status != RunStatus.approved:
        raise conflict("not_approved", "The Director must approve the run before payment can be recorded.")
    if transfer_date > att.org_today():
        raise bad_request("invalid_date", "Transfer date must be today or earlier.", {"transfer_date": "Cannot be in the future."})
    paid = _validate_run_ready(run)
    now = _now()
    run.version += 1
    run.status = RunStatus.paid
    run.paid_by_id = actor.id
    run.paid_at = now
    run.transfer_date = transfer_date
    run.bank_reference = bank_reference
    run.finalized_by_id = actor.id
    run.finalized_at = now
    emails = []
    recipient_ids: list[uuid.UUID] = []
    month_label = run.month.strftime("%B %Y")
    for line in paid:
        db.add(Payslip(run_id=run.id, employee_id=line.employee_id, month=run.month, version=run.version, data=_line_data(line)))
        adj_ids = _line_adjustment_ids(line)
        if adj_ids:
            for adj in db.scalars(
                select(PayrollAdjustment).where(
                    PayrollAdjustment.id.in_(adj_ids),
                    PayrollAdjustment.settled_run_id.is_(None),
                    PayrollAdjustment.settled_by_hand.is_(False),
                )
            ).all():
                adj.settled_run_id = run.id
                adj.settled_at = now
        claim_ids = _line_claim_ids(line)
        if claim_ids:
            from app.models.reimbursement import ReimbursementClaim, ReimbursementPayoutMode, ReimbursementStatus
            for rc in db.scalars(
                select(ReimbursementClaim).where(
                    ReimbursementClaim.id.in_(claim_ids),
                    ReimbursementClaim.status == ReimbursementStatus.verified,
                    ReimbursementClaim.payout_mode == ReimbursementPayoutMode.payroll,
                )
            ).all():
                rc.status = ReimbursementStatus.paid
                rc.payroll_run_id = run.id
                rc.paid_at = now
                rc.paid_by_id = actor.id
        emp = line.employee
        if emp.user is not None and emp.user.is_active:
            emails.append(queue_email(db, to=emp.work_email or emp.personal_email, template="payslip_ready",
                                      related_user_id=emp.user.id,
                                      context={"full_name": emp.full_name, "month": month_label,
                                               "corrected": run.version > 1}))
            recipient_ids.append(emp.user.id)
    if run.version > 1:
        adj_req = next(
            (req for req in run.reopen_requests if req.status == ReopenStatus.approved and req.changed_employees is None),
            None,
        )
        if adj_req is not None:
            prev_slips = {
                p.employee_id: p.data
                for p in db.scalars(
                    select(Payslip).where(Payslip.run_id == run.id, Payslip.version == run.version - 1)
                ).all()
            }
            changed: list[dict] = []
            seen_ids: set[uuid.UUID] = set()
            for line in paid:
                seen_ids.add(line.employee_id)
                cur_data = _line_data(line)
                prev = prev_slips.get(line.employee_id)
                if prev is None or (
                    prev.get("net") != cur_data["net"]
                    or prev.get("gross") != cur_data["gross"]
                    or prev.get("deductions") != cur_data["deductions"]
                    or prev.get("paid_days") != cur_data["paid_days"]
                    or prev.get("breakdown") != cur_data["breakdown"]
                ):
                    changed.append({
                        "employee_id": str(line.employee_id),
                        "employee_code": line.employee.employee_code,
                        "full_name": line.employee.full_name,
                    })
            for emp_id_prev in prev_slips:
                if emp_id_prev not in seen_ids:
                    line_obj = next((x for x in run.lines if x.employee_id == emp_id_prev), None)
                    if line_obj is not None:
                        changed.append({
                            "employee_id": str(emp_id_prev),
                            "employee_code": line_obj.employee.employee_code,
                            "full_name": line_obj.employee.full_name,
                        })
            adj_req.changed_employees = changed
    notif_text = (
        f"Your corrected payslip for {month_label} is ready"
        if run.version > 1
        else f"Your payslip for {month_label} is ready"
    )
    notif.notify_many(
        db,
        recipient_ids,
        "payslip_ready",
        "payroll",
        notif_text,
        link="/me/payslips",
        entity=("payroll_run", run.id),
        actor_id=actor.id,
    )
    _event(db, run, "paid", actor, f"Version {run.version} · Ref: {bank_reference}")
    audit.record(db, "payroll.run.paid", actor_id=actor.id, meta=meta, entity_type="payroll_run", entity_id=run.id,
                 details={"month": run.month.isoformat(), "version": run.version, "people": len(paid),
                          "transfer_date": transfer_date.isoformat(), "bank_reference": bank_reference})
    db.commit()
    return emails


def ask_reopen(db: Session, actor: User, run: PayrollRun, reason: str, meta: RequestMeta) -> list[OutgoingEmail]:
    if run.status != RunStatus.paid:
        raise conflict("not_paid", "Only a paid month can be reopened.")
    later = db.scalar(select(PayrollRun.month).where(PayrollRun.month > run.month, PayrollRun.status.in_(LOCKED_RUN_STATUSES)).limit(1))
    if later:
        raise conflict("later_locked", f"{later.strftime('%B %Y')} is already locked. Reopen it first.")
    if any(req.status == ReopenStatus.pending for req in run.reopen_requests):
        raise conflict("already_pending", "A reopen request is already waiting for Finance or the Director.")
    req = PayrollReopenRequest(
        run_id=run.id,
        version_before=run.version,
        reason=reason,
        requested_by_id=actor.id,
        requested_at=_now(),
    )
    db.add(req)
    month_label = run.month.strftime("%B %Y")
    actor_name = actor.employee.full_name if actor.employee else actor.email
    excl = {actor.employee_id} if actor.employee_id else set()
    emails = _notify_perm(
        db,
        "payroll.verify",
        actor=actor,
        kind="payroll_reopen_requested",
        text=f"{actor_name} asked to reopen {month_label} payroll",
        run=run,
        email_template="payroll_reopen_requested",
        email_context={"month": month_label, "by": actor_name, "reason": reason},
        exclude_employee_ids=excl,
    )
    emails += _notify_perm(
        db,
        "payroll.approve",
        actor=actor,
        kind="payroll_reopen_requested",
        text=f"{actor_name} asked to reopen {month_label} payroll",
        run=run,
        email_template="payroll_reopen_requested",
        email_context={"month": month_label, "by": actor_name, "reason": reason},
        exclude_employee_ids=excl,
    )
    _event(db, run, "reopen_requested", actor, reason)
    audit.record(db, "payroll.run.reopen_requested", actor_id=actor.id, meta=meta, entity_type="payroll_run", entity_id=run.id,
                 details={"month": run.month.isoformat(), "note": reason})
    db.commit()
    return emails


def decide_reopen(db: Session, actor: User, run: PayrollRun, approve_req: bool, note: str | None,
                  meta: RequestMeta) -> list[OutgoingEmail]:
    req = next((r for r in run.reopen_requests if r.status == ReopenStatus.pending), None)
    if req is None:
        raise conflict("no_pending_reopen", "No pending reopen request for this run.")
    if req.requested_by_id == actor.id:
        raise forbidden("same_person", "Nobody can approve their own reopen request.")
    if not approve_req and (not note or len(note.strip()) < 3):
        raise bad_request("note_required", "Add a short reason for refusing.", {"note": "Required when refusing."})
    req.decided_by_id = actor.id
    req.decided_at = _now()
    req.decision_note = note
    month_label = run.month.strftime("%B %Y")
    actor_name = actor.employee.full_name if actor.employee else actor.email
    excl = {actor.employee_id} if actor.employee_id else set()
    if approve_req:
        req.status = ReopenStatus.approved
        run.status = RunStatus.returned
        emails = _notify_perm(
            db,
            "payroll.manage",
            actor=actor,
            kind="payroll_reopen_approved",
            text=f"Reopen approved for {month_label} payroll",
            run=run,
            email_template="payroll_reopen_approved",
            email_context={"month": month_label, "by": actor_name},
            exclude_employee_ids=excl,
        )
        _event(db, run, "reopened", actor, req.reason)
        audit.record(db, "payroll.run.reopened", actor_id=actor.id, meta=meta, entity_type="payroll_run", entity_id=run.id,
                     details={"month": run.month.isoformat(), "note": req.reason})
    else:
        req.status = ReopenStatus.refused
        emails = _notify_perm(
            db,
            "payroll.manage",
            actor=actor,
            kind="payroll_reopen_refused",
            text=f"Reopen refused for {month_label} payroll",
            run=run,
            email_template="payroll_reopen_refused",
            email_context={"month": month_label, "by": actor_name, "note": note},
            exclude_employee_ids=excl,
        )
        _event(db, run, "reopen_refused", actor, note)
        audit.record(db, "payroll.run.reopen_refused", actor_id=actor.id, meta=meta, entity_type="payroll_run", entity_id=run.id,
                     details={"month": run.month.isoformat(), "note": note})
    db.commit()
    return emails


def delete_run(db: Session, actor: User, run: PayrollRun, meta: RequestMeta) -> None:
    if run.version > 0 or run.status in LOCKED_RUN_STATUSES:
        raise conflict("was_finalized", "A run that has been submitted or paid is kept.")
    audit.record(db, "payroll.run.deleted", actor_id=actor.id, meta=meta, entity_type="payroll_run", entity_id=run.id,
                 details={"month": run.month.isoformat()})
    db.delete(run)
    db.commit()


# ---------------------------------------------------------------- output

def _line_data(line: PayrollLine) -> dict:
    return {
        "employee": line.employee_snapshot, "annual_ctc": str(line.annual_ctc), "monthly_ctc": str(line.monthly_ctc),
        "period_days": str(line.period_days), "employed_days": str(line.employed_days),
        "leave_unpaid_days": str(line.leave_unpaid_days), "extra_unpaid_days": str(line.extra_unpaid_days),
        "paid_days": str(line.paid_days), "gross": str(line.gross), "employer_costs": str(line.employer_costs),
        "deductions": str(line.deductions), "net": str(line.net), "breakdown": line.breakdown,
    }


def _totals(lines: list[PayrollLine]) -> Totals:
    paid = [x for x in lines if not x.on_hold]
    s = lambda f: sum((getattr(x, f) for x in paid), ZERO)  # noqa: E731
    return Totals(people=len(paid), on_hold=len(lines) - len(paid), gross=s("gross"), employer_costs=s("employer_costs"),
                  deductions=s("deductions"), net=s("net"), ctc=s("gross") + s("employer_costs"),
                  blocking=sum(1 for x in paid if any(e["level"] == "block" for e in x.exceptions)),
                  warnings=sum(1 for x in paid if any(e["level"] == "warn" for e in x.exceptions)))


def run_summary(db: Session, run: PayrollRun) -> RunSummary:
    names = _names(db, {run.submitted_by_id, run.verified_by_id, run.approved_by_id, run.paid_by_id, run.finalized_by_id})
    return RunSummary(
        id=run.id,
        month=run.month,
        status=run.status,
        version=run.version,
        due_date=_due_date(run.month),
        submitted_at=run.submitted_at,
        submitted_by=names.get(run.submitted_by_id),
        verified_at=run.verified_at,
        verified_by=names.get(run.verified_by_id),
        approved_at=run.approved_at,
        approved_by=names.get(run.approved_by_id),
        paid_at=run.paid_at,
        paid_by=names.get(run.paid_by_id),
        transfer_date=run.transfer_date,
        bank_reference=run.bank_reference,
        finalized_at=run.finalized_at,
        finalized_by=names.get(run.finalized_by_id),
        totals=_totals(run.lines),
    )


def list_runs(db: Session) -> list[RunSummary]:
    return [run_summary(db, r) for r in db.scalars(select(PayrollRun).order_by(PayrollRun.month.desc())).all()]


def _adj_out(a: PayrollAdjustment) -> AdjustmentOut:
    return AdjustmentOut(
        id=a.id,
        employee=emp_service.to_list_item(a.employee),
        source_month=a.source_month,
        days=a.days,
        amount=a.amount,
        cause_type=a.cause_type,
        cause_id=a.cause_id,
        reason=a.reason,
        created_at=a.created_at,
        settled_run_id=a.settled_run_id,
        settled_at=a.settled_at,
        settled_by_hand=a.settled_by_hand,
        settled_by_hand_note=a.settled_by_hand_note,
    )


def list_manual_settlement_adjustments(db: Session) -> list[AdjustmentOut]:
    """Unsettled adjustments for employees who have left and have no open run to settle them."""
    today = att.org_today()
    rows = db.scalars(
        select(PayrollAdjustment)
        .where(PayrollAdjustment.settled_run_id.is_(None), PayrollAdjustment.settled_by_hand.is_(False))
        .order_by(PayrollAdjustment.source_month, PayrollAdjustment.created_at)
    ).all()
    open_runs = db.scalars(select(PayrollRun).where(PayrollRun.status.in_(EDITABLE_RUN_STATUSES))).all()
    open_emp_ids = {line.employee_id for r in open_runs for line in r.lines}
    out = []
    for a in rows:
        emp = a.employee
        has_left = emp.employment_status == EmploymentStatus.exited or (emp.date_of_exit is not None and emp.date_of_exit <= today)
        if has_left and emp.id not in open_emp_ids:
            out.append(_adj_out(a))
    return out


def settle_adjustment_by_hand(db: Session, actor: User, adj_id: uuid.UUID, note: str | None, meta: RequestMeta) -> AdjustmentOut:
    adj = db.get(PayrollAdjustment, adj_id)
    if adj is None:
        raise not_found("Adjustment not found.")
    if adj.settled_run_id is not None or adj.settled_by_hand:
        raise conflict("already_settled", "This adjustment is already settled.")
    adj.settled_by_hand = True
    adj.settled_by_hand_at = _now()
    adj.settled_by_hand_by_id = actor.id
    adj.settled_by_hand_note = note
    audit.record(
        db,
        "payroll.adjustment.settled_by_hand",
        actor_id=actor.id,
        meta=meta,
        entity_type="payroll_adjustment",
        entity_id=adj.id,
        details={"employee_id": adj.employee.employee_code, "source_month": adj.source_month.isoformat(), "note": note},
    )
    db.commit()
    return _adj_out(adj)


def run_detail(db: Session, actor: User, run: PayrollRun) -> RunDetail:
    start, end = _month_range(run.month)
    _, missing = _people_for(db, start, end)
    events = db.scalars(select(RunEvent).where(RunEvent.run_id == run.id).order_by(RunEvent.created_at)).all()
    reopen_reqs = list(run.reopen_requests)
    names = _names(db, {e.actor_id for e in events} | {r.requested_by_id for r in reopen_reqs} | {r.decided_by_id for r in reopen_reqs})
    editable = run.status in EDITABLE_RUN_STATUSES
    perms = actor.permission_codes
    pending_reopen = next((r for r in reopen_reqs if r.status == ReopenStatus.pending), None)
    waiting_adjs = [
        _adj_out(a)
        for a in db.scalars(
            select(PayrollAdjustment)
            .where(
                PayrollAdjustment.settled_run_id.is_(None),
                PayrollAdjustment.settled_by_hand.is_(False),
                PayrollAdjustment.source_month < run.month,
            )
            .order_by(PayrollAdjustment.source_month, PayrollAdjustment.created_at)
        ).all()
        if any(line.employee_id == a.employee_id for line in run.lines)
    ]
    lines = sorted(run.lines, key=lambda x: x.employee.full_name)
    s = run_summary(db, run)
    ready = s.totals.blocking == 0 and s.totals.people > 0
    return RunDetail(
        **s.model_dump(),
        lines=[LineOut(id=x.id, employee=emp_service.to_list_item(x.employee), on_hold=x.on_hold,
                       manual={k: Decimal(v) for k, v in (x.manual or {}).items()}, extra_unpaid_days=x.extra_unpaid_days, note=x.note,
                       annual_ctc=x.annual_ctc, monthly_ctc=x.monthly_ctc, period_days=x.period_days, employed_days=x.employed_days,
                       leave_unpaid_days=x.leave_unpaid_days, late_count=x.late_count, late_penalty_days=x.late_penalty_days,
                       auto_unpaid_days=x.auto_unpaid_days, auto_unpaid_removed_days=x.auto_unpaid_removed_days,
                       auto_unpaid_remove_reason=x.auto_unpaid_remove_reason,
                       paid_days=x.paid_days, gross=x.gross, employer_costs=x.employer_costs,
                       deductions=x.deductions, net=x.net, breakdown=x.breakdown, exceptions=x.exceptions,
                       can_edit=editable and "payroll.manage" in perms and x.employee_id != actor.employee_id) for x in lines],
        not_included=[emp_service.to_list_item(p) for p in missing],
        manual_components=[component_out(c) for c in _active_components(db) if c.method == ComponentMethod.manual],
        events=[EventOut(action=e.action, note=e.note, by=names.get(e.actor_id), at=e.created_at) for e in events],
        reopen_requests=[
            ReopenRequestOut(
                id=rq.id,
                version_before=rq.version_before,
                reason=rq.reason,
                requested_by=names.get(rq.requested_by_id),
                requested_at=rq.requested_at,
                status=rq.status.value,
                decided_by=names.get(rq.decided_by_id),
                decided_at=rq.decided_at,
                decision_note=rq.decision_note,
                changed_employees=rq.changed_employees,
            )
            for rq in reopen_reqs
        ],
        waiting_adjustments=waiting_adjs,
        settings=run.settings,
        can_edit=editable and "payroll.manage" in perms,
        can_submit=editable and "payroll.manage" in perms and ready,
        can_verify=run.status == RunStatus.submitted and "payroll.verify" in perms and run.submitted_by_id != actor.id,
        can_approve=run.status == RunStatus.verified and "payroll.approve" in perms and actor.id not in (run.submitted_by_id, run.verified_by_id),
        can_pay=run.status == RunStatus.approved and "payroll.verify" in perms,
        can_return=(
            (run.status == RunStatus.submitted and "payroll.verify" in perms)
            or (run.status == RunStatus.verified and "payroll.approve" in perms)
            or (run.status == RunStatus.approved and ("payroll.verify" in perms or "payroll.approve" in perms))
        ),
        can_reopen=run.status == RunStatus.paid and "payroll.manage" in perms and pending_reopen is None,
        can_decide_reopen=(
            pending_reopen is not None
            and pending_reopen.requested_by_id != actor.id
            and ("payroll.verify" in perms or "payroll.approve" in perms)
        ),
        can_download_bank=run.status in (RunStatus.approved, RunStatus.paid) and ("payroll.manage" in perms or "payroll.verify" in perms),
    )


def register_csv(run: PayrollRun) -> str:
    """Every line with each component as a column, for the accountant."""
    lines = sorted(run.lines, key=lambda x: x.employee.full_name)
    cols: list[tuple[str, str]] = []
    for line in lines:
        for b in line.breakdown:
            if (b["code"], b["kind"]) not in cols:
                cols.append((b["code"], b["kind"]))
    out = io.StringIO()
    w = csv_safe.writer(out)
    w.writerow(["Employee ID", "Name", "Department", "On hold", "Annual CTC", "Monthly CTC", "Period days", "Unpaid days",
                "Paid days", *[f"{code} ({kind})" for code, kind in cols], "Gross", "Employer costs", "Deductions", "Net pay"])
    for x in lines:
        amounts = {(b["code"], b["kind"]): b["amount"] for b in x.breakdown}
        w.writerow([x.employee.employee_code, x.employee.full_name, (x.employee_snapshot or {}).get("department") or "",
                    "yes" if x.on_hold else "", x.annual_ctc, x.monthly_ctc, x.period_days,
                    x.leave_unpaid_days + x.extra_unpaid_days, x.paid_days, *[amounts.get(c, "") for c in cols], x.gross,
                    x.employer_costs, x.deductions, x.net])
    return out.getvalue()


def bank_csv(db: Session, actor: User, run: PayrollRun, meta: RequestMeta) -> str:
    if run.status not in (RunStatus.approved, RunStatus.paid):
        raise conflict("not_approved", "Approve the month first.")
    out = io.StringIO()
    w = csv_safe.writer(out)
    w.writerow(["Employee ID", "Name", "Bank", "IFSC", "Account number", "Net pay"])
    for x in sorted(run.lines, key=lambda x: x.employee.full_name):
        if x.on_hold:
            continue
        e = x.employee
        w.writerow([e.employee_code, e.full_name, e.bank_name or "", e.bank_ifsc or "", crypto.decrypt(e.bank_account_encrypted) or "", x.net])
    audit.record(db, "payroll.bank_file.downloaded", actor_id=actor.id, meta=meta, entity_type="payroll_run", entity_id=run.id,
                 details={"month": run.month.isoformat()})
    db.commit()
    return out.getvalue()


# ---------------------------------------------------------------- payslips

def _latest_payslips(db: Session, emp_id: uuid.UUID) -> list[Payslip]:
    rows = db.scalars(select(Payslip).where(Payslip.employee_id == emp_id).order_by(Payslip.month.desc(), Payslip.version.desc())).all()
    seen, out = set(), []
    for p in rows:
        if p.month not in seen:
            seen.add(p.month)
            out.append(p)
    return out


def my_payslips(db: Session, user: User) -> list[PayslipSummary]:
    return [PayslipSummary(month=p.month, version=p.version, released_at=p.released_at, gross=Decimal(p.data["gross"]),
                           net=Decimal(p.data["net"])) for p in _latest_payslips(db, user.employee_id)]


def payslip(db: Session, emp_id: uuid.UUID, month: date) -> PayslipOut:
    p = db.scalar(select(Payslip).where(Payslip.employee_id == emp_id, Payslip.month == month.replace(day=1))
                  .order_by(Payslip.version.desc()).limit(1))
    if p is None:
        raise not_found("No payslip for that month.")
    d = p.data
    return PayslipOut(month=p.month, version=p.version, released_at=p.released_at, company=get_settings().organization_name,
                      employee=d["employee"], annual_ctc=d["annual_ctc"], monthly_ctc=d["monthly_ctc"], period_days=d["period_days"],
                      employed_days=d["employed_days"], leave_unpaid_days=d["leave_unpaid_days"],
                      extra_unpaid_days=d["extra_unpaid_days"], paid_days=d["paid_days"], gross=d["gross"],
                      employer_costs=d["employer_costs"], deductions=d["deductions"], net=d["net"], breakdown=d["breakdown"])
