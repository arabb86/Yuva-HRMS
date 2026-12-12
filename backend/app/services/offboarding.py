"""Offboarding: resignations, exits, the exit checklist, and switching off access.

Who does what:
- An employee can submit their resignation (status "requested") and withdraw it until HR acts.
- HR (offboarding.manage) starts exits, accepts resignations with an agreed last working day,
  changes or cancels exits, ticks any checklist item and can complete an exit from the last day on.
- Nobody processes their own exit.
After the last working day the job switches off the sign-in, ends every session and marks the
employee exited. Records are kept; nothing is deleted.
"""

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import storage
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.models import (
    AttendanceDay,
    AttendanceRequest,
    DocumentCategory,
    Employee,
    EmployeeDocument,
    EmploymentStatus,
    ExitCase,
    ExitChecklistItem,
    ExitChecklistTemplate,
    ExitStatus,
    ExitType,
    Holiday,
    LeaveRequest,
    LeaveStatus,
    RequestKind,
    RequestStatus,
    User,
)
from app.schemas.offboarding import (
    AbscondingFlagOut,
    ChecklistItemOut,
    ExitLetterOut,
    ExitListItem,
    ExitOut,
    ExitStartIn,
    ExitSummary,
    ExitUpdateIn,
    ExitViewer,
    SettlementDueOut,
    TemplateItemIn,
    TemplateItemOut,
    TemplateItemPatch,
)
from app.services import attendance as att_svc
from app.services import audit, exit_letter_pdf
from app.services import employees as emp_service
from app.services import notifications as notif
from app.services import settings as settings_svc
from app.services.audit import RequestMeta
from app.services.auth import revoke_all_refresh_tokens
from app.services.email import OutgoingEmail, queue_email
from app.services.onboarding import org_today
from app.services.staff import staff

OPEN = (ExitStatus.requested, ExitStatus.scheduled)
EXIT_LABELS = {ExitType.resignation: "Resignation", ExitType.termination: "Termination",
               ExitType.contract_end: "End of contract", ExitType.absconding: "Absconding", ExitType.other: "Other"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def notice_period_days(db: Session) -> int:
    return int(settings_svc.get(db, "offboarding").get("notice_period_days", 60))


def _can_decide_buyout(case: ExitCase, rel: str) -> bool:
    if case.status != ExitStatus.requested or case.buyout_status != "requested":
        return False
    has_mgr = case.employee.reporting_manager_id is not None
    return rel == "manager" if has_mgr else rel == "hr"


# ---------------------------------------------------------------- checklist template

def _tpl_out(t: ExitChecklistTemplate) -> TemplateItemOut:
    return TemplateItemOut(
        id=t.id, title=t.title, description=t.description,
        owner_role=t.owner_role, file_required_label=t.file_required_label, is_active=t.is_active,
    )


def list_template(db: Session) -> list[TemplateItemOut]:
    return [_tpl_out(t) for t in db.scalars(select(ExitChecklistTemplate).order_by(ExitChecklistTemplate.position)).all()]


def create_template_item(db: Session, data: TemplateItemIn, actor: User, meta: RequestMeta) -> TemplateItemOut:
    position = (db.scalar(select(func.max(ExitChecklistTemplate.position))) or 0) + 1
    t = ExitChecklistTemplate(
        title=data.title, description=data.description,
        owner_role=data.owner_role, file_required_label=data.file_required_label, position=position,
    )
    db.add(t)
    db.flush()
    audit.record(db, "offboarding.template.created", actor_id=actor.id, meta=meta, entity_type="exit_template", entity_id=t.id,
                 details={"title": t.title})
    db.commit()
    return _tpl_out(t)


def patch_template_item(db: Session, item_id: uuid.UUID, data: TemplateItemPatch, actor: User, meta: RequestMeta) -> TemplateItemOut:
    t = db.get(ExitChecklistTemplate, item_id)
    if t is None:
        raise not_found("Checklist item not found.")
    changes = {}
    for field in data.model_fields_set:
        new = getattr(data, field)
        if new is None and field != "description":
            continue
        old = getattr(t, field)
        if old != new:
            changes[field] = [old.value if hasattr(old, "value") else old, new.value if hasattr(new, "value") else new]
            setattr(t, field, new)
    if changes:
        audit.record(db, "offboarding.template.updated", actor_id=actor.id, meta=meta, entity_type="exit_template",
                     entity_id=t.id, details={"title": t.title, "changes": changes})
        db.commit()
    return _tpl_out(t)


# ---------------------------------------------------------------- access

def relation(viewer: User, case: ExitCase) -> str | None:
    perms = viewer.permission_codes
    if viewer.employee_id == case.employee_id:
        return "self"
    if "offboarding.manage" in perms:
        return "hr"
    if viewer.employee_id and case.employee.reporting_manager_id == viewer.employee_id:
        return "manager"
    return None


def get_visible(db: Session, viewer: User, case_id: uuid.UUID) -> tuple[ExitCase, str]:
    case = db.get(ExitCase, case_id)
    rel = relation(viewer, case) if case else None
    if case is None or rel is None:
        raise not_found("Exit not found.")
    return case, rel


def _require_hr(viewer: User, case: ExitCase, rel: str) -> None:
    if rel == "self":
        raise forbidden("self_change_not_allowed", "Another HR admin has to process your own exit.")
    if rel != "hr":
        raise forbidden()


def _require_hr_or_manager(viewer: User, case: ExitCase, rel: str) -> None:
    if rel == "self":
        raise forbidden("self_change_not_allowed", "Another HR admin has to process your own exit.")
    if rel not in ("hr", "manager"):
        raise forbidden()


def _can_view_file(rel: str, item: ExitChecklistItem) -> bool:
    """HR sees every checklist file; a manager only the files on Manager items; the leaver none (12 Dec 2026)."""
    if rel == "hr":
        return True
    return rel == "manager" and item.owner_role == "manager"


def _can_tick(viewer: User, case: ExitCase, rel: str, item: ExitChecklistItem) -> bool:
    if case.status not in (ExitStatus.scheduled, ExitStatus.completed):
        return False
    if rel == "hr":
        return True
    if rel == "manager":
        return item.owner_role == "manager"
    return False


# ---------------------------------------------------------------- serialising

def absconding_flags(db: Session, *, manager_employee_id: uuid.UUID | None = None) -> list[AbscondingFlagOut]:
    """Active employees (including during notice) with 7+ consecutive working days absent."""
    today = org_today()
    yesterday = today - timedelta(days=1)
    lookback_start = yesterday - timedelta(days=60)
    # Attendance go-live (12 Dec 2026): days before it never count, so nobody is flagged for the time before check-in.
    count_from = date.fromisoformat(str(settings_svc.get(db, "offboarding")["absconding_count_from"]))

    q = select(Employee).where(staff(), Employee.employment_status == EmploymentStatus.active)
    if manager_employee_id is not None:
        q = q.where(Employee.reporting_manager_id == manager_employee_id)
    employees = list(db.scalars(q.order_by(Employee.full_name)).unique().all())
    if not employees:
        return []

    emp_ids = [e.id for e in employees]
    # Exclude employees who already have an absconding exit case
    absconding_emp_ids = set(db.scalars(
        select(ExitCase.employee_id).where(
            ExitCase.employee_id.in_(emp_ids),
            ExitCase.exit_type == ExitType.absconding,
            ExitCase.status.in_(OPEN),
        )
    ).all())
    in_notice_ids = set(db.scalars(
        select(ExitCase.employee_id).where(
            ExitCase.employee_id.in_(emp_ids),
            ExitCase.status == ExitStatus.scheduled,
        )
    ).all())

    holidays = set(db.scalars(
        select(Holiday.date).where(Holiday.date >= lookback_start, Holiday.date <= yesterday)
    ).all())
    checked_in_days = set(db.execute(
        select(AttendanceDay.employee_id, AttendanceDay.work_date).where(
            AttendanceDay.employee_id.in_(emp_ids),
            AttendanceDay.work_date >= lookback_start,
            AttendanceDay.work_date <= yesterday,
            AttendanceDay.check_in_at.is_not(None),
        )
    ).all())
    leave_ranges = db.execute(
        select(LeaveRequest.employee_id, LeaveRequest.start_date, LeaveRequest.end_date).where(
            LeaveRequest.employee_id.in_(emp_ids),
            LeaveRequest.status.in_((LeaveStatus.approved, LeaveStatus.manager_approved)),
            LeaveRequest.end_date >= lookback_start,
            LeaveRequest.start_date <= yesterday,
        )
    ).all()
    wfh_ranges = db.execute(
        select(AttendanceRequest.employee_id, AttendanceRequest.start_date, AttendanceRequest.end_date).where(
            AttendanceRequest.employee_id.in_(emp_ids),
            AttendanceRequest.kind.in_((RequestKind.work_from_home, RequestKind.on_duty)),
            AttendanceRequest.status.in_((RequestStatus.approved, RequestStatus.manager_approved)),
            AttendanceRequest.end_date >= lookback_start,
            AttendanceRequest.start_date <= yesterday,
        )
    ).all()

    excused: dict[uuid.UUID, list[tuple[date, date]]] = {}
    for eid, s_d, e_d in [*leave_ranges, *wfh_ranges]:
        excused.setdefault(eid, []).append((s_d, e_d))

    def_shift = att_svc.default_shift(db)
    flags: list[AbscondingFlagOut] = []
    for emp in employees:
        if emp.id in absconding_emp_ids:
            continue
        sh = att_svc.shift_for(emp, def_shift)
        ranges = excused.get(emp.id, [])
        streak = 0
        d = yesterday
        join_date = emp.date_of_joining
        while d >= lookback_start:
            if (join_date and d < join_date) or d < count_from:
                break
            if d in holidays:
                d -= timedelta(days=1)
                continue
            is_working = (att_svc.rules_on(sh, d) is not None) if sh is not None else (d.weekday() < 5)
            if not is_working:
                d -= timedelta(days=1)
                continue
            if (emp.id, d) in checked_in_days or any(s_d <= d <= e_d for s_d, e_d in ranges):
                break
            streak += 1
            d -= timedelta(days=1)
        if streak >= 7:
            flags.append(AbscondingFlagOut(
                employee_id=emp.id,
                employee_code=emp.employee_code,
                full_name=emp.full_name,
                department=emp.department.name if emp.department else None,
                designation=emp.designation.name if emp.designation else None,
                absent_working_days=streak,
                in_notice=emp.id in in_notice_ids,
            ))
    return flags


def report_absconding(db: Session, manager_user: User, employee_id: uuid.UUID, note: str, meta: RequestMeta) -> None:
    if not manager_user.employee_id:
        raise forbidden()
    emp = db.get(Employee, employee_id)
    if emp is None or emp.reporting_manager_id != manager_user.employee_id:
        raise not_found("Employee not found in your team.")
    audit.record(db, "offboarding.absconding.reported", actor_id=manager_user.id, meta=meta, entity_type="employee",
                 entity_id=emp.id, details={"employee_id": emp.employee_code, "note": note})
    hr_users = notif.users_with_permission(db, "offboarding.manage", exclude_employee_id=emp.id)
    notif.notify_many(
        db,
        [u.id for u in hr_users],
        "absconding_reported",
        "offboarding",
        f"{emp.full_name} was reported for absconding by their manager: {note}",
        link=f"/hr/offboarding?absconding={emp.id}",
        entity=("employee", emp.id),
        actor_id=manager_user.id,
    )
    db.commit()


def _names(db: Session, ids: set) -> dict:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict(db.execute(select(User.id, Employee.full_name).join(Employee, Employee.id == User.employee_id)
                           .where(User.id.in_(ids))).all())


def _days_left(case: ExitCase) -> int | None:
    if case.status != ExitStatus.scheduled or case.last_working_day is None:
        return None
    return (case.last_working_day - org_today()).days


def to_out(db: Session, case: ExitCase, viewer: User, rel: str) -> ExitOut:
    names = _names(db, {
        case.initiated_by_id,
        case.letter_released_by_id,
        case.relieving_letter_released_by_id,
        case.experience_letter_released_by_id,
        *(i.done_by_id for i in case.items),
    })
    today = org_today()
    hr = rel == "hr"
    blockers = letter_blockers(case, viewer) if hr else []
    return ExitOut(
        id=case.id,
        status=case.status.value,
        exit_type=case.exit_type,
        requested_last_day=case.requested_last_day,
        last_working_day=case.last_working_day,
        notice_given_on=case.notice_given_on,
        reason=case.reason if rel in ("hr", "self") else None,
        initiated_by=names.get(case.initiated_by_id),
        accepted_at=case.accepted_at,
        completed_at=case.completed_at,
        cancelled_at=case.cancelled_at,
        cancel_reason=case.cancel_reason,
        buyout_status=case.buyout_status,
        buyout_decided_at=case.buyout_decided_at,
        withdraw_request_status=case.withdraw_request_status,
        withdraw_request_reason=case.withdraw_request_reason if rel in ("hr", "self") else None,
        withdraw_requested_at=case.withdraw_requested_at,
        withdraw_decline_reason=case.withdraw_decline_reason if rel in ("hr", "self") else None,
        settlement_status=case.settlement_status,
        settlement_due_date=(
            case.last_working_day + timedelta(days=60)
            if case.last_working_day and case.status != ExitStatus.cancelled
            else None
        ),
        created_at=case.created_at,
        days_left=_days_left(case),
        progress_done=sum(1 for i in case.items if i.done_at),
        progress_total=len(case.items),
        employee=emp_service.to_list_item(case.employee, personal=rel in ("hr", "self")),
        items=[
            ChecklistItemOut(
                id=i.id, title=i.title, description=i.description,
                owner_role=i.owner_role, file_required_label=i.file_required_label,
                file_name=i.file_name if _can_view_file(rel, i) else None, has_file=bool(i.file_storage_key),
                can_view_file=bool(i.file_storage_key) and _can_view_file(rel, i),
                can_upload_file=_can_tick(viewer, case, rel, i),
                done=i.done_at is not None, done_at=i.done_at, done_by=names.get(i.done_by_id),
                note=i.note, can_tick=_can_tick(viewer, case, rel, i),
            )
            for i in case.items
        ],
        viewer=ExitViewer(
            relation=rel,
            can_accept=(hr or rel == "manager") and case.status == ExitStatus.requested and case.buyout_status != "requested",
            can_decide_buyout=_can_decide_buyout(case, rel),
            can_edit=hr and case.status == ExitStatus.scheduled,
            can_cancel=hr and case.status in OPEN,
            can_complete=hr and case.status == ExitStatus.scheduled and case.last_working_day is not None
            and case.last_working_day <= today,
            can_withdraw=rel == "self" and case.status == ExitStatus.requested,
            can_request_withdraw=rel == "self" and case.status == ExitStatus.scheduled and case.withdraw_request_status != "requested",
            can_decide_withdraw=hr and case.status == ExitStatus.scheduled and case.withdraw_request_status == "requested",
            can_release_letter=hr and not blockers,
            letter_blockers=blockers,
            letter_warnings=[],
        ),
        letter=_letter_out(db, case, names) if hr else None,
        relieving_letter=_split_letter_out(db, case.relieving_letter_doc_id, case.relieving_letter_released_at,
                                           case.relieving_letter_released_by_id, case.relieving_letter_emailed_at, names) if hr else None,
        experience_letter=_split_letter_out(db, case.experience_letter_doc_id, case.experience_letter_released_at,
                                            case.experience_letter_released_by_id, case.experience_letter_emailed_at, names) if hr else None,
    )


# ---------------------------------------------------------------- the relieving and experience letter (19 Nov 2026)

def letter_blockers(case: ExitCase, actor: User) -> list[str]:
    """What stops HR releasing the letter. Unticked checklist items don't: they're shown as warnings."""
    out = []
    if case.exit_type == ExitType.absconding:
        out.append("Absconding exits do not receive relieving or experience letters.")
        return out
    if actor.employee_id == case.employee_id:
        out.append("Someone else in HR releases your own letter.")
    if case.status not in (ExitStatus.scheduled, ExitStatus.completed) or case.last_working_day is None:
        out.append("The exit needs an agreed last working day first.")
    elif case.last_working_day > org_today():
        out.append(f"You can release it from the last working day, {case.last_working_day:%-d %b %Y}.")
    if not case.employee.personal_email:
        out.append("Add a personal email to their profile; the letter is sent there.")
    if any(not i.done_at for i in case.items):
        out.append("Every exit checklist item must be ticked before releasing letters.")
    return out


def _letter_out(db: Session, case: ExitCase, names: dict) -> ExitLetterOut | None:
    if case.letter_released_at is None:
        return None
    doc = db.get(EmployeeDocument, case.letter_doc_id) if case.letter_doc_id else None
    return ExitLetterOut(doc_id=doc.id if doc else None, filename=doc.original_filename if doc else None,
                         released_at=case.letter_released_at, released_by=names.get(case.letter_released_by_id),
                         emailed_at=case.letter_emailed_at)


def _split_letter_out(db: Session, doc_id: uuid.UUID | None, released_at: datetime | None,
                      released_by_id: uuid.UUID | None, emailed_at: datetime | None, names: dict) -> ExitLetterOut | None:
    if released_at is None:
        return None
    doc = db.get(EmployeeDocument, doc_id) if doc_id else None
    return ExitLetterOut(doc_id=doc.id if doc else None, filename=doc.original_filename if doc else None,
                         released_at=released_at, released_by=names.get(released_by_id), emailed_at=emailed_at)


def _letter_filename(emp: Employee, kind: str = "combined") -> str:
    if kind == "relieving":
        return f"Relieving letter - {emp.full_name}.pdf"
    if kind == "experience":
        return f"Experience letter - {emp.full_name}.pdf"
    return f"Relieving and experience letter - {emp.full_name}.pdf"


def _director_signatory(db: Session) -> tuple[str | None, str | None, bytes | None]:
    ol = settings_svc.get(db, "offer_letter")
    sig_key = ol.get("signature_key")
    sig_bytes = None
    if sig_key:
        try:
            sig_bytes = storage.read(sig_key)
        except storage.StorageUnavailable:
            sig_bytes = None
    return ol.get("director_name") or None, ol.get("director_designation") or None, sig_bytes


def preview_letter(case: ExitCase, db: Session | None = None, kind: str = "relieving") -> tuple[bytes, str]:
    """The letter as it would go out today. Nothing is saved or sent."""
    emp = case.employee
    last_day = case.last_working_day or org_today()
    dir_name, dir_desig, sig_bytes = _director_signatory(db) if db is not None else (None, None, None)
    pdf = exit_letter_pdf.render(
        exit_letter_pdf.LetterDetails(
            name=emp.full_name, employee_code=emp.employee_code,
            designation=emp.designation.name if emp.designation else None,
            department=emp.department.name if emp.department else None,
            joined=emp.date_of_joining, last_day=last_day, issued_on=org_today(),
            director_name=dir_name, director_designation=dir_desig, signature_bytes=sig_bytes,
        ),
        kind=kind,
    )
    return pdf, _letter_filename(emp, kind)


def _send_letters(db: Session, case: ExitCase, attachments: list[tuple[str, bytes]]) -> OutgoingEmail:
    emp = case.employee
    return queue_email(db, to=emp.personal_email, template="exit_letter", context={"full_name": emp.full_name},
                       related_user_id=emp.user.id if emp.user else None, attachments=attachments)


def release_letter(db: Session, case: ExitCase, rel: str, actor: User, meta: RequestMeta, kind: str | None = None) -> OutgoingEmail:
    """HR releases (or reissues) the Relieving and/or Experience letter: saved as documents and emailed."""
    _require_hr(actor, case, rel)
    blockers = letter_blockers(case, actor)
    if blockers:
        raise conflict("cannot_release_letter", " ".join(blockers))
    kinds = [kind] if kind in ("relieving", "experience") else ["relieving", "experience"]
    now = _now()
    attachments: list[tuple[str, bytes]] = []
    reissue = False
    for k in kinds:
        title = "Relieving letter" if k == "relieving" else "Experience letter"
        pdf, filename = preview_letter(case, db=db, kind=k)
        doc = emp_service.upload_document(db, case.employee, data=pdf, filename=filename, category=DocumentCategory.exit_letter,
                                          title=title, actor=actor, meta=meta)
        attachments.append((filename, pdf))
        if k == "relieving":
            reissue = reissue or (case.relieving_letter_released_at is not None)
            case.relieving_letter_doc_id = doc.id
            case.relieving_letter_released_at = now
            case.relieving_letter_released_by_id = actor.id
            case.relieving_letter_emailed_at = now
        else:
            reissue = reissue or (case.experience_letter_released_at is not None)
            case.experience_letter_doc_id = doc.id
            case.experience_letter_released_at = now
            case.experience_letter_released_by_id = actor.id
            case.experience_letter_emailed_at = now
    case.letter_released_at = now
    case.letter_released_by_id = actor.id
    case.letter_emailed_at = now
    out = _send_letters(db, case, attachments)
    audit.record(db, "offboarding.letter.reissued" if reissue else "offboarding.letter.released", actor_id=actor.id, meta=meta,
                 entity_type="employee", entity_id=case.employee_id,
                 details={"employee_id": case.employee.employee_code, "kinds": kinds})
    db.commit()
    return out


def email_letter_again(db: Session, case: ExitCase, rel: str, actor: User, meta: RequestMeta, kind: str | None = None) -> OutgoingEmail:
    """Sends the released letter(s) again."""
    _require_hr(actor, case, rel)
    if not case.employee.personal_email:
        raise conflict("no_personal_email", "Add a personal email to their profile; the letter is sent there.")
    kinds = [kind] if kind in ("relieving", "experience") else ["relieving", "experience"]
    doc_ids = []
    for k in kinds:
        did = case.relieving_letter_doc_id if k == "relieving" else case.experience_letter_doc_id
        if did:
            doc_ids.append((k, did))
    if not doc_ids and kind is None and case.letter_doc_id:
        doc_ids.append(("combined", case.letter_doc_id))
    if not doc_ids:
        raise conflict("no_letter", "Release the letter first.")
    attachments: list[tuple[str, bytes]] = []
    now = _now()
    for k, did in doc_ids:
        doc = db.get(EmployeeDocument, did)
        if doc is None:
            raise conflict("no_letter", "Release the letter first.")
        try:
            pdf = storage.read(doc.storage_key)
        except storage.StorageUnavailable:
            raise emp_service.storage_unavailable(saving=False) from None
        attachments.append((doc.original_filename, pdf))
        if k == "relieving":
            case.relieving_letter_emailed_at = now
        elif k == "experience":
            case.experience_letter_emailed_at = now
        else:
            case.letter_emailed_at = now
    out = _send_letters(db, case, attachments)
    audit.record(db, "offboarding.letter.emailed", actor_id=actor.id, meta=meta, entity_type="employee",
                 entity_id=case.employee_id, details={"employee_id": case.employee.employee_code, "kinds": [k for k, _ in doc_ids]})
    db.commit()
    return out


def _list_item(case: ExitCase, *, personal: bool = True) -> ExitListItem:
    return ExitListItem(
        id=case.id, status=case.status.value, exit_type=case.exit_type, requested_last_day=case.requested_last_day,
        last_working_day=case.last_working_day, days_left=_days_left(case),
        progress_done=sum(1 for i in case.items if i.done_at), progress_total=len(case.items), created_at=case.created_at,
        employee=emp_service.to_list_item(case.employee, personal=personal),
        buyout_status=case.buyout_status,
        letter_released=case.letter_released_at is not None,
    )


def list_team_exits(db: Session, manager_user: User) -> list[ExitListItem]:
    if not manager_user.employee_id:
        return []
    stmt = (
        select(ExitCase)
        .join(Employee, Employee.id == ExitCase.employee_id)
        .where(Employee.reporting_manager_id == manager_user.employee_id)
        .order_by(ExitCase.created_at.desc())
    )
    return [_list_item(c, personal=False) for c in db.scalars(stmt).unique().all()]


# ---------------------------------------------------------------- creating exits

def _open_case(db: Session, employee_id: uuid.UUID) -> ExitCase | None:
    return db.scalar(select(ExitCase).where(ExitCase.employee_id == employee_id, ExitCase.status.in_(OPEN)))


def _check_last_day(emp: Employee, last_day: date, field: str) -> None:
    if emp.date_of_joining and last_day < emp.date_of_joining:
        raise bad_request("invalid_date", "The last working day can’t be before they joined.",
                          {field: f"They joined on {emp.date_of_joining.strftime('%d %b %Y')}."})


def _copy_checklist(db: Session, case: ExitCase) -> None:
    for i, t in enumerate(db.scalars(select(ExitChecklistTemplate).where(ExitChecklistTemplate.is_active.is_(True))
                                     .order_by(ExitChecklistTemplate.position)).all()):
        case.items.append(ExitChecklistItem(
            title=t.title, description=t.description,
            owner_role=t.owner_role, file_required_label=t.file_required_label, position=i,
            system_key=t.system_key,
        ))


def _commit_new(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict("exit_exists", "This person already has an exit in progress.") from None


def start_exit(db: Session, data: ExitStartIn, actor: User, meta: RequestMeta) -> ExitCase:
    emp = db.get(Employee, data.employee_id)
    if emp is None:
        raise not_found("Employee not found.")
    if emp.id == actor.employee_id:
        raise forbidden("self_change_not_allowed", "Another HR admin has to process your own exit.")
    if emp.employment_status != EmploymentStatus.active:
        raise conflict("not_active", "This person has already left.")
    if _open_case(db, emp.id):
        raise conflict("exit_exists", "This person already has an exit in progress.", {"employee_id": "Already has an exit in progress."})
    if data.exit_type == ExitType.resignation:
        notice_date = data.notice_given_on or org_today()
        default_last = notice_date + timedelta(days=notice_period_days(db))
        last_day = data.last_working_day or default_last
        _check_last_day(emp, last_day, "last_working_day")
        if last_day < default_last:
            case = ExitCase(employee_id=emp.id, exit_type=data.exit_type, status=ExitStatus.requested,
                            requested_last_day=last_day, notice_given_on=notice_date, reason=data.reason,
                            initiated_by_id=actor.id, buyout_status="requested")
            db.add(case)
            db.flush()
            audit.record(db, "offboarding.started", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                         details={"employee_id": emp.employee_code, "type": data.exit_type.value,
                                  "requested_last_day": last_day.isoformat(), "buyout_requested": True})
            if emp.reporting_manager_id and emp.reporting_manager_id != emp.id:
                mgr_emp = db.get(Employee, emp.reporting_manager_id)
                mgr_uid = notif.active_user_id(mgr_emp) if mgr_emp else None
                if mgr_uid:
                    notif.notify(
                        db, mgr_uid, "resignation_submitted", "offboarding",
                        f"{emp.full_name} requested an early last working day ({notif.short_date(last_day)}) — buy-out approval needed",
                        link=f"/team/exits/{case.id}", entity=("exit_case", case.id), actor_id=actor.id,
                    )
            _commit_new(db)
            return case
    else:
        if data.last_working_day is None:
            raise bad_request("invalid_date", "Choose their last working day.", {"last_working_day": "Required."})
        last_day = data.last_working_day
    _check_last_day(emp, last_day, "last_working_day")
    case = ExitCase(employee_id=emp.id, exit_type=data.exit_type, status=ExitStatus.scheduled,
                    last_working_day=last_day, notice_given_on=data.notice_given_on, reason=data.reason,
                    initiated_by_id=actor.id, accepted_by_id=actor.id, accepted_at=_now())
    db.add(case)
    _copy_checklist(db, case)
    emp.date_of_exit = last_day
    db.flush()
    audit.record(db, "offboarding.started", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "type": data.exit_type.value,
                          "last_working_day": last_day.isoformat()})
    _commit_new(db)
    return case


def resign(db: Session, actor: User, requested_last_day: date | None, reason: str | None, meta: RequestMeta) -> ExitCase:
    emp = actor.employee
    if _open_case(db, emp.id):
        raise conflict("exit_exists", "You already have a resignation or exit in progress.")
    notice_date = org_today()
    default_last = notice_date + timedelta(days=notice_period_days(db))
    req_day = requested_last_day or default_last
    if req_day < notice_date:
        raise bad_request("invalid_date", "Choose a date from today onwards.", {"requested_last_day": "Choose today or a later date."})
    buyout_status = "requested" if req_day < default_last else "none"
    case = ExitCase(employee_id=emp.id, exit_type=ExitType.resignation, status=ExitStatus.requested,
                    requested_last_day=req_day, notice_given_on=notice_date, reason=reason,
                    initiated_by_id=actor.id, buyout_status=buyout_status)
    db.add(case)
    db.flush()
    audit.record(db, "offboarding.resignation.submitted", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "requested_last_day": req_day.isoformat(),
                          "buyout_requested": buyout_status == "requested"})
    hr_users = notif.users_with_permission(db, "offboarding.manage", exclude_employee_id=emp.id)
    hr_ids = [u.id for u in hr_users]
    notif.notify_many(
        db,
        hr_ids,
        "resignation_submitted",
        "offboarding",
        f"{emp.full_name} submitted a resignation (requested last day {notif.short_date(req_day)})",
        link=f"/hr/offboarding/{case.id}",
        entity=("exit_case", case.id),
        actor_id=actor.id,
    )
    if emp.reporting_manager_id and emp.reporting_manager_id != emp.id:
        mgr_emp = db.get(Employee, emp.reporting_manager_id)
        mgr_uid = notif.active_user_id(mgr_emp) if mgr_emp else None
        if mgr_uid and mgr_uid not in hr_ids:
            notif.notify(
                db,
                mgr_uid,
                "resignation_submitted",
                "offboarding",
                f"{emp.full_name} submitted a resignation (requested last day {notif.short_date(req_day)})",
                link=f"/team/exits/{case.id}",
                entity=("exit_case", case.id),
                actor_id=actor.id,
            )
    _commit_new(db)
    return case


# ---------------------------------------------------------------- changing exits

def withdraw(db: Session, case: ExitCase, actor: User, meta: RequestMeta) -> None:
    if case.status != ExitStatus.requested or case.employee_id != actor.employee_id:
        raise conflict("cannot_withdraw", "HR has already accepted this. Ask HR if you want to change it.")
    case.status = ExitStatus.cancelled
    case.cancelled_at = _now()
    case.cancel_reason = "Withdrawn by the employee."
    audit.record(db, "offboarding.resignation.withdrawn", actor_id=actor.id, meta=meta, entity_type="employee",
                 entity_id=case.employee_id, details={"employee_id": case.employee.employee_code})
    db.commit()


def request_withdraw(db: Session, case: ExitCase, actor: User, reason: str, meta: RequestMeta) -> None:
    if case.employee_id != actor.employee_id or case.status != ExitStatus.scheduled:
        raise conflict("cannot_request_withdraw", "You can only request to withdraw an accepted exit.")
    if case.withdraw_request_status == "requested":
        raise conflict("already_requested", "Your withdrawal request is already waiting for HR.")
    case.withdraw_request_status = "requested"
    case.withdraw_request_reason = reason
    case.withdraw_requested_at = _now()
    case.withdraw_decline_reason = None
    audit.record(db, "offboarding.withdraw.requested", actor_id=actor.id, meta=meta, entity_type="employee",
                 entity_id=case.employee_id, details={"employee_id": case.employee.employee_code, "reason": reason})
    hr_users = notif.users_with_permission(db, "offboarding.manage", exclude_employee_id=case.employee_id)
    notif.notify_many(
        db,
        [u.id for u in hr_users],
        "withdraw_requested",
        "offboarding",
        f"{case.employee.full_name} requested to withdraw their accepted resignation",
        link=f"/hr/offboarding/{case.id}",
        entity=("exit_case", case.id),
        actor_id=actor.id,
    )
    db.commit()


def decide_withdraw(db: Session, case: ExitCase, rel: str, approved: bool, reason: str | None, actor: User, meta: RequestMeta) -> None:
    _require_hr(actor, case, rel)
    if case.status != ExitStatus.scheduled or case.withdraw_request_status != "requested":
        raise conflict("no_withdraw_request", "No withdrawal request is waiting for HR.")
    if not approved and (not reason or len(reason.strip()) < 3):
        raise bad_request("reason_required", "Give a reason for declining the withdrawal request.", {"reason": "Enter at least 3 characters."})
    case.withdraw_decided_by_id = actor.id
    case.withdraw_decided_at = _now()
    if approved:
        case.withdraw_request_status = "approved"
        case.status = ExitStatus.cancelled
        case.cancelled_at = _now()
        case.cancel_reason = f"Withdrawal request accepted: {case.withdraw_request_reason or ''}".strip()
        case.employee.date_of_exit = None
        audit.record(db, "offboarding.withdraw.accepted", actor_id=actor.id, meta=meta, entity_type="employee",
                     entity_id=case.employee_id, details={"employee_id": case.employee.employee_code})
        msg = "HR accepted your withdrawal request; your exit is cancelled and you remain active."
    else:
        case.withdraw_request_status = "declined"
        case.withdraw_decline_reason = reason
        audit.record(db, "offboarding.withdraw.declined", actor_id=actor.id, meta=meta, entity_type="employee",
                     entity_id=case.employee_id, details={"employee_id": case.employee.employee_code, "reason": reason})
        msg = f"HR declined your withdrawal request: {reason}"
    notif.notify(db, notif.active_user_id(case.employee), "withdraw_decided", "offboarding", msg,
                 link="/me/profile", entity=("exit_case", case.id), actor_id=actor.id)
    db.commit()


def decide_buyout(db: Session, case: ExitCase, rel: str, approved: bool, actor: User, meta: RequestMeta) -> None:
    _require_hr_or_manager(actor, case, rel)
    if case.status != ExitStatus.requested or case.buyout_status != "requested":
        raise conflict("no_buyout_request", "No buy-out request is waiting for a decision.")
    has_mgr = case.employee.reporting_manager_id is not None
    if has_mgr and rel != "manager":
        raise forbidden("manager_only", "Only the reporting manager can approve or reject this buy-out.")
    if not has_mgr and rel != "hr":
        raise forbidden()
    case.buyout_status = "approved" if approved else "rejected"
    case.buyout_decided_by_id = actor.id
    case.buyout_decided_at = _now()
    if not approved:
        notice_base = case.notice_given_on or org_today()
        case.requested_last_day = notice_base + timedelta(days=notice_period_days(db))
    audit.record(
        db,
        "offboarding.buyout.approved" if approved else "offboarding.buyout.rejected",
        actor_id=actor.id,
        meta=meta,
        entity_type="employee",
        entity_id=case.employee_id,
        details={
            "employee_id": case.employee.employee_code,
            "requested_last_day": case.requested_last_day.isoformat() if case.requested_last_day else None,
        },
    )
    msg = (
        f"Your notice buy-out was approved (requested last day {notif.short_date(case.requested_last_day)})"
        if approved
        else f"Your notice buy-out was rejected; last working day updated to {notif.short_date(case.requested_last_day)}"
    )
    notif.notify(
        db, notif.active_user_id(case.employee), "buyout_decided", "offboarding",
        msg, link="/me/profile", entity=("exit_case", case.id), actor_id=actor.id,
    )
    if rel == "manager":
        hr_users = notif.users_with_permission(db, "offboarding.manage", exclude_employee_id=case.employee_id)
        notif.notify_many(
            db,
            [u.id for u in hr_users if u.id != actor.id],
            "buyout_decided",
            "offboarding",
            f"Manager {'approved' if approved else 'rejected'} {case.employee.full_name}’s buy-out request",
            link=f"/hr/offboarding/{case.id}",
            entity=("exit_case", case.id),
            actor_id=actor.id,
        )
    db.commit()


def accept(
    db: Session, case: ExitCase, rel: str, last_day: date, notice_given_on: date | None,
    actor: User, meta: RequestMeta,
) -> OutgoingEmail | None:
    _require_hr_or_manager(actor, case, rel)
    if case.status != ExitStatus.requested:
        raise conflict("not_requested", "Only a resignation waiting for review can be accepted.")
    if case.buyout_status == "requested":
        raise conflict("buyout_pending", "The buy-out request must be approved or rejected first.")
    _check_last_day(case.employee, last_day, "last_working_day")
    case.status = ExitStatus.scheduled
    case.last_working_day = last_day
    if notice_given_on:
        case.notice_given_on = notice_given_on
    case.accepted_by_id = actor.id
    case.accepted_at = _now()
    _copy_checklist(db, case)
    case.employee.date_of_exit = last_day
    audit.record(db, "offboarding.resignation.accepted", actor_id=actor.id, meta=meta, entity_type="employee",
                 entity_id=case.employee_id, details={"employee_id": case.employee.employee_code, "last_working_day": last_day.isoformat(),
                                                        "by": rel})
    who = "Your manager" if rel == "manager" else "HR"
    notif.notify(
        db,
        notif.active_user_id(case.employee),
        "resignation_accepted",
        "offboarding",
        f"{who} accepted your resignation; last working day {notif.short_date(last_day)}",
        link="/me/profile",
        entity=("exit_case", case.id),
        actor_id=actor.id,
    )
    if rel == "manager":
        hr_users = notif.users_with_permission(db, "offboarding.manage", exclude_employee_id=case.employee_id)
        notif.notify_many(
            db,
            [u.id for u in hr_users if u.id != actor.id],
            "resignation_accepted",
            "offboarding",
            f"{case.employee.full_name}’s resignation was accepted by their manager (last day {notif.short_date(last_day)})",
            link=f"/hr/offboarding/{case.id}",
            entity=("exit_case", case.id),
            actor_id=actor.id,
        )
    elif case.employee.reporting_manager_id:
        mgr_emp = db.get(Employee, case.employee.reporting_manager_id)
        mgr_uid = notif.active_user_id(mgr_emp) if mgr_emp else None
        if mgr_uid and mgr_uid != actor.id:
            notif.notify(
                db,
                mgr_uid,
                "resignation_accepted",
                "offboarding",
                f"HR accepted {case.employee.full_name}’s resignation (last day {notif.short_date(last_day)})",
                link=f"/team/exits/{case.id}",
                entity=("exit_case", case.id),
                actor_id=actor.id,
            )
    to_addr = case.employee.work_email or case.employee.personal_email
    buyout_line = (
        "Notice buy-out: Approved."
        if case.buyout_status == "approved"
        else "Notice buy-out: Not approved (full notice period applies)."
        if case.buyout_status == "rejected"
        else "Notice buy-out: Not requested."
    )
    mail = (
        queue_email(
            db,
            to=to_addr,
            template="resignation_accepted",
            context={
                "full_name": case.employee.full_name,
                "last_working_day": last_day.strftime("%-d %b %Y"),
                "buyout_line": buyout_line,
            },
            related_user_id=case.employee.user.id if case.employee.user else None,
        )
        if to_addr
        else None
    )
    db.commit()
    return mail


_FIELD_LABELS = {"exit_type": "Exit type", "last_working_day": "Last working day", "notice_given_on": "Notice given on"}


def _fmt(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, ExitType):
        return EXIT_LABELS[v]
    if isinstance(v, date):
        return v.strftime("%d %b %Y")
    return str(v)


def update(db: Session, case: ExitCase, rel: str, data: ExitUpdateIn, actor: User, meta: RequestMeta) -> None:
    _require_hr(actor, case, rel)
    if case.status != ExitStatus.scheduled:
        raise conflict("not_scheduled", "Only an exit that hasn’t happened yet can be changed.")
    changes = []
    moved = False
    for field in ("exit_type", "last_working_day", "notice_given_on", "reason"):
        if field not in data.model_fields_set:
            continue
        new = getattr(data, field)
        if field in ("exit_type", "last_working_day") and new is None:
            continue
        if field == "last_working_day":
            _check_last_day(case.employee, new, field)
        old = getattr(case, field)
        if old != new:
            if field == "reason":
                changes.append({"field": "Internal note", "before": None, "after": "(changed)"})
            else:
                changes.append({"field": _FIELD_LABELS[field], "before": _fmt(old), "after": _fmt(new)})
            moved = moved or field == "last_working_day"
            setattr(case, field, new)
    if moved:
        case.employee.date_of_exit = case.last_working_day
    if changes:
        audit.record(db, "offboarding.updated", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=case.employee_id,
                     details={"employee_id": case.employee.employee_code, "changes": changes})
        db.commit()


def cancel(db: Session, case: ExitCase, rel: str, reason: str, actor: User, meta: RequestMeta) -> None:
    _require_hr(actor, case, rel)
    if case.status not in OPEN:
        raise conflict("not_open", "This exit has already finished.")
    case.status = ExitStatus.cancelled
    case.cancelled_at = _now()
    case.cancel_reason = reason
    case.employee.date_of_exit = None
    audit.record(db, "offboarding.cancelled", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=case.employee_id,
                 details={"employee_id": case.employee.employee_code, "note": reason})
    notif.notify(
        db,
        notif.active_user_id(case.employee),
        "offboarding_cancelled",
        "offboarding",
        "HR cancelled your resignation" if case.exit_type == ExitType.resignation else "HR cancelled your exit",
        link="/me/profile",
        entity=("exit_case", case.id),
        actor_id=actor.id,
    )
    db.commit()


def _finish(db: Session, case: ExitCase, actor: User | None, meta: RequestMeta | None) -> None:
    emp = case.employee
    case.status = ExitStatus.completed
    case.completed_at = _now()
    emp.employment_status = EmploymentStatus.exited
    emp.date_of_exit = case.last_working_day
    if emp.user is not None:
        emp.user.is_active = False
        emp.user.token_version += 1
        revoke_all_refresh_tokens(db, emp.user.id)
    audit.record(db, "offboarding.completed", actor_id=actor.id if actor else None, meta=meta, entity_type="employee",
                 entity_id=emp.id, details={"employee_id": emp.employee_code, "last_working_day": case.last_working_day.isoformat(),
                                            "automatic": actor is None})


def complete(db: Session, case: ExitCase, rel: str, actor: User, meta: RequestMeta) -> None:
    _require_hr(actor, case, rel)
    if case.status != ExitStatus.scheduled:
        raise conflict("not_scheduled", "Only a scheduled exit can be completed.")
    if case.last_working_day > org_today():
        raise conflict("too_early", "You can complete an exit from the last working day onwards.")
    _finish(db, case, actor, meta)
    db.commit()


def tick(db: Session, case: ExitCase, rel: str, item_id: uuid.UUID, done: bool, note: str | None, actor: User, meta: RequestMeta) -> None:
    item = next((i for i in case.items if i.id == item_id), None)
    if item is None:
        raise not_found("Checklist item not found.")
    if not _can_tick(actor, case, rel, item):
        raise forbidden("cannot_tick", "You can’t update this item.")
    if done and item.file_required_label and not item.file_storage_key:
        raise conflict("file_required", f"Upload {item.file_required_label} before ticking this item.")
    item.done_at = _now() if done else None
    item.done_by_id = actor.id if done else None
    if note is not None or not done:
        item.note = note
    audit.record(db, "offboarding.checklist.done" if done else "offboarding.checklist.reopened", actor_id=actor.id, meta=meta,
                 entity_type="employee", entity_id=case.employee_id,
                 details={"employee_id": case.employee.employee_code, "title": item.title})
    db.commit()


_MAX_CHECKLIST_BYTES = 10 * 1024 * 1024


def upload_item_file(db: Session, case: ExitCase, rel: str, item_id: uuid.UUID,
                     filename: str, content_type: str | None, data: bytes,
                     actor: User, meta: RequestMeta) -> None:
    item = next((i for i in case.items if i.id == item_id), None)
    if item is None:
        raise not_found("Checklist item not found.")
    if not _can_tick(actor, case, rel, item):
        raise forbidden("cannot_upload", "You can’t upload a file for this item.")
    if not data or len(data) > _MAX_CHECKLIST_BYTES:
        raise bad_request("invalid_file", "File must be non-empty and under 10 MB.")
    # Judge the file by its contents, not its name or the browser's label, as for every other upload.
    sniffed = emp_service._sniff(data)
    if sniffed is None:
        raise bad_request("invalid_file_type", "Only PDF, JPG, or PNG files are allowed.", {"file": "Upload a PDF, JPG or PNG."})
    ctype, ext = sniffed
    try:
        key = storage.save(data, f"exits/{case.id}", ext)
    except storage.StorageUnavailable:
        raise emp_service.storage_unavailable(saving=True) from None
    item.file_storage_key = key
    item.file_name = emp_service._safe_filename(filename)[:255]
    item.file_content_type = ctype
    audit.record(db, "offboarding.checklist.file_uploaded", actor_id=actor.id, meta=meta,
                 entity_type="employee", entity_id=case.employee_id,
                 details={"employee_id": case.employee.employee_code, "title": item.title, "filename": item.file_name})
    db.commit()


def download_item_file(case: ExitCase, rel: str, item_id: uuid.UUID) -> tuple[bytes, str, str]:
    item = next((i for i in case.items if i.id == item_id), None)
    if item is None or not item.file_storage_key or not _can_view_file(rel, item):
        raise not_found("Checklist file not found.")
    try:
        data = storage.read(item.file_storage_key)
    except storage.StorageUnavailable:
        raise emp_service.storage_unavailable(saving=False) from None
    return data, item.file_name or "attachment", item.file_content_type or "application/octet-stream"


# ---------------------------------------------------------------- lists

def list_exits(db: Session, *, status: str | None, q: str | None) -> list[ExitListItem]:
    stmt = select(ExitCase).join(ExitCase.employee)
    if status == "letters":
        stmt = stmt.where(*_LETTER_DUE())
    elif status:
        stmt = stmt.where(ExitCase.status == ExitStatus(status))
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(Employee.full_name).like(like), func.lower(Employee.employee_code).like(like)))
    order = {
        "requested": ExitCase.created_at.asc(),
        "scheduled": ExitCase.last_working_day.asc(),
        "letters": ExitCase.last_working_day.asc(),
    }.get(status or "", ExitCase.updated_at.desc())
    return [_list_item(c) for c in db.scalars(stmt.order_by(order).limit(200)).unique().all()]


def _LETTER_DUE():  # noqa: N802
    """Exits whose letter can go out but hasn't: last working day reached, no letter released, not absconding."""
    return (ExitCase.status.in_((ExitStatus.scheduled, ExitStatus.completed)), ExitCase.exit_type != ExitType.absconding,
            ExitCase.last_working_day <= org_today(), ExitCase.letter_released_at.is_(None))


def settlements_due(db: Session) -> list[SettlementDueOut]:
    """Final settlements due within the next 7 days or overdue, until the Final settlement item is ticked."""
    today = org_today()
    horizon = today + timedelta(days=7)
    cases = db.scalars(
        select(ExitCase)
        .where(
            ExitCase.status.in_((ExitStatus.scheduled, ExitStatus.completed)),
            ExitCase.last_working_day.is_not(None),
            ExitCase.last_working_day <= horizon - timedelta(days=60),
        )
        .order_by(ExitCase.last_working_day.asc())
    ).unique().all()
    out: list[SettlementDueOut] = []
    for c in cases:
        fs_items = [i for i in c.items if i.system_key == "final_settlement"]
        if fs_items and all(i.done_at is not None for i in fs_items):
            continue
        due = c.last_working_day + timedelta(days=60)
        out.append(SettlementDueOut(
            case_id=c.id,
            employee_id=c.employee_id,
            employee_code=c.employee.employee_code,
            full_name=c.employee.full_name,
            last_working_day=c.last_working_day,
            due_date=due,
            overdue=due < today,
        ))
    return out


def summary(db: Session) -> ExitSummary:
    today = org_today()
    count = lambda *w: db.scalar(select(func.count(ExitCase.id)).where(*w)) or 0  # noqa: E731
    return ExitSummary(
        requested=count(ExitCase.status == ExitStatus.requested),
        scheduled=count(ExitCase.status == ExitStatus.scheduled),
        leaving_in_30_days=count(ExitCase.status == ExitStatus.scheduled, ExitCase.last_working_day <= today + timedelta(days=30)),
        completed_last_30_days=count(ExitCase.status == ExitStatus.completed,
                                     ExitCase.completed_at >= datetime.now(timezone.utc) - timedelta(days=30)),
        letters_to_release=count(*_LETTER_DUE()),
    )


def my_open_exit(db: Session, actor: User) -> ExitCase | None:
    return _open_case(db, actor.employee_id)


def exit_for_employee(db: Session, employee_id: uuid.UUID) -> ExitCase | None:
    """The open exit, or failing that the most recent completed one."""
    return _open_case(db, employee_id) or db.scalar(
        select(ExitCase).where(ExitCase.employee_id == employee_id, ExitCase.status == ExitStatus.completed)
        .order_by(ExitCase.completed_at.desc()).limit(1))


# ---------------------------------------------------------------- the daily cut-off

def close_overdue_exit(db: Session, user: User) -> bool:
    """Called at sign-in, session renewal and on each request: if this person's last working day has passed,
    finish their exit now instead of waiting for the hourly job (which can be late if the server slept).
    Returns True if it switched the account off. Cheap: only looks further when a past exit date is set."""
    emp = user.employee
    if emp is None or emp.date_of_exit is None or emp.date_of_exit >= org_today():
        return False
    case = db.scalar(select(ExitCase).where(ExitCase.employee_id == emp.id, ExitCase.status == ExitStatus.scheduled,
                                            ExitCase.last_working_day < org_today())
                     .with_for_update(skip_locked=True, of=ExitCase))
    if case is None:
        return False
    _finish(db, case, None, None)
    db.commit()
    db.refresh(user)
    return True


def complete_due_exits(db: Session, today: date | None = None) -> int:
    """Switch off everyone whose last working day has passed. Safe to run often and in parallel."""
    today = today or org_today()
    ids = db.scalars(select(ExitCase.id).where(ExitCase.status == ExitStatus.scheduled, ExitCase.last_working_day < today)).all()
    done = 0
    for case_id in ids:
        case = db.scalar(select(ExitCase).where(ExitCase.id == case_id).with_for_update(skip_locked=True, of=ExitCase))
        if case is None or case.status != ExitStatus.scheduled:
            db.rollback()
            continue
        _finish(db, case, None, None)
        db.commit()
        done += 1
    return done
