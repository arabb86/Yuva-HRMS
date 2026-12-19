"""Monthly timesheets (Part C, from January 2027 onwards)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict, forbidden, not_found
from app.models import (
    Employee,
    EmploymentStatus,
    Holiday,
    MonthlyTimesheet,
    MonthlyTimesheetEvent,
    MonthlyTimesheetStatus,
    Timesheet,
    TimesheetEntry,
    User,
)
from app.schemas.timesheets import (
    EntryOut,
    Flag,
    HistoryItem,
    LateTimesheetItem,
    MonthlyDayRow,
    MonthlyQueueItem,
    MonthlyTimesheetOut,
    MonthlyWarning,
    SaveIn,
)
from app.services import approvals, audit
from app.services import attendance as att
from app.services import employees as emp_service
from app.services import notifications as notif
from app.services.audit import RequestMeta
from app.services.email import OutgoingEmail, queue_email
from app.services.employees import staff
from app.services.payroll import third_working_day

SWITCHOVER_DATE = date(2027, 1, 1)
MANAGE = "timesheets.manage"
EDITABLE_MONTHLY = (MonthlyTimesheetStatus.draft, MonthlyTimesheetStatus.returned)
WAITING_MONTHLY = (MonthlyTimesheetStatus.submitted, MonthlyTimesheetStatus.manager_approved)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _next_month(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def _month_end(start: date) -> date:
    return _next_month(start) - timedelta(days=1)


def monthly_deadline(db: Session, month_start: date) -> date:
    nm = _next_month(month_start)
    holidays = set(db.scalars(select(Holiday.date).where(Holiday.date.between(nm, nm + timedelta(days=15)))).all())
    return third_working_day(nm, holidays)


def _effective_deadline(db: Session, emp: Employee, month_start: date, mt: MonthlyTimesheet | None = None) -> date:
    if mt is not None and mt.due_date is not None:
        return mt.due_date
    if emp.date_of_exit and month_start <= emp.date_of_exit <= _month_end(month_start):
        return emp.date_of_exit
    return monthly_deadline(db, month_start)


def _is_leaver_final_month(emp: Employee, month_start: date) -> bool:
    return bool(emp.date_of_exit and month_start <= emp.date_of_exit <= _month_end(month_start))


def is_month_approved(db: Session, employee_id: uuid.UUID, month_start: date) -> bool:
    return db.scalar(select(MonthlyTimesheet.id).where(
        MonthlyTimesheet.employee_id == employee_id,
        MonthlyTimesheet.month == month_start,
        MonthlyTimesheet.status == MonthlyTimesheetStatus.approved,
    ).limit(1)) is not None


def _names(db: Session, user_ids: set) -> dict[uuid.UUID, str]:
    ids = {i for i in user_ids if i}
    if not ids:
        return {}
    rows = db.execute(select(User.id, Employee.full_name).join(Employee, User.employee_id == Employee.id)
                      .where(User.id.in_(ids))).all()
    return {uid: name for uid, name in rows}


def _can_review(db: Session, viewer: User, mt: MonthlyTimesheet) -> bool:
    if mt.status not in WAITING_MONTHLY:
        return False
    return approvals.can_decide(db, viewer, mt.employee, MANAGE, status=mt.status.value)


def _live_day_dict(day) -> dict:
    return {
        "date": day.date.isoformat(),
        "day_type": day.day_type,
        "status": day.status,
        "late": day.late,
        "remote": day.remote,
        "check_in": day.check_in,
        "check_out": day.check_out,
        "office_minutes": day.worked_minutes,
        "is_corrected": day.is_corrected,
        "has_pending_request": day.has_pending_request,
        "leave_name": day.leave,
        "holiday_name": day.holiday_name,
    }


def _build_rows(
    db: Session, emp: Employee, start: date, end: date, mt: MonthlyTimesheet | None, limit: int, today: date
) -> tuple[list[MonthlyDayRow], list[MonthlyWarning]]:
    from app.schemas.timesheets import Attendance
    from app.services.timesheets import _category_out, _project_out, flag_for

    sheets = {t.work_date: t for t in db.scalars(select(Timesheet).where(
        Timesheet.employee_id == emp.id, Timesheet.work_date.between(start, end))).unique().all()}

    if mt is not None and mt.status == MonthlyTimesheetStatus.approved and mt.day_rows_snapshot is not None:
        base_days = mt.day_rows_snapshot
    else:
        ctx = att.load_context(db, [emp.id], start, end)
        base_days = []
        d = start
        while d <= end:
            base_days.append(_live_day_dict(att.build_day(emp, d, ctx)))
            d += timedelta(days=1)

    rows: list[MonthlyDayRow] = []
    warnings: list[MonthlyWarning] = []
    for bd in base_days:
        d = date.fromisoformat(bd["date"])
        ts = sheets.get(d)
        entries = [
            EntryOut(
                id=e.id, project=_project_out(e.project) if e.project else None,
                category=_category_out(e.category), minutes=e.minutes, description=e.description,
            )
            for e in (ts.entries if ts else [])
        ]
        act_min = ts.total_minutes if ts else 0
        office_min = bd["office_minutes"]
        flag: Flag | None = None
        if act_min > 0 or office_min:
            a_info = Attendance(
                status=bd["status"], day_type=bd["day_type"], minutes=office_min,
                leave=bd["leave_name"], remote=bd["remote"],
            )
            flag = flag_for(act_min, a_info, limit)

        worked_day = (
            d <= today
            and bd["day_type"] == "working"
            and bd["status"] in ("present", "half_day", "late", "missing_checkout")
        )
        no_act = worked_day and act_min == 0
        if bd["status"] == "missing_checkout" and d <= today:
            warnings.append(MonthlyWarning(kind="missed_checkout", date=d, message=f"Missed check-out on {d.isoformat()}."))
        if bd["has_pending_request"]:
            warnings.append(MonthlyWarning(kind="pending_correction", date=d, message=f"Pending attendance request on {d.isoformat()}."))
        if no_act:
            warnings.append(MonthlyWarning(kind="no_activities", date=d, message=f"No activities logged on {d.isoformat()}."))
        if flag is not None:
            warnings.append(MonthlyWarning(kind="discrepancy", date=d, message=f"{d.isoformat()}: {flag.message}"))

        rows.append(MonthlyDayRow(
            date=d, day_type=bd["day_type"], status=bd["status"], late=bd["late"], remote=bd["remote"],
            check_in=bd["check_in"], check_out=bd["check_out"], office_minutes=office_min,
            is_corrected=bd["is_corrected"], has_pending_request=bd["has_pending_request"],
            leave_name=bd["leave_name"], holiday_name=bd["holiday_name"],
            activity_minutes=act_min, entries=entries, flag=flag, no_activities=no_act,
        ))
    return rows, warnings


def _to_out(db: Session, viewer: User, emp: Employee, start: date, mt: MonthlyTimesheet | None, rel: str) -> MonthlyTimesheetOut:
    from app.services.timesheets import threshold

    end = _month_end(start)
    today = att.org_today()
    deadline = _effective_deadline(db, emp, start, mt)
    rows, warnings = _build_rows(db, emp, start, end, mt, threshold(db), today)
    status = mt.status if mt else MonthlyTimesheetStatus.draft
    editable = status in EDITABLE_MONTHLY
    is_leaver_final = _is_leaver_final_month(emp, start)
    can_hr_submit = (
        MANAGE in viewer.permission_codes
        and viewer.employee_id != emp.id
        and editable
        and is_leaver_final
        and today > emp.date_of_exit  # type: ignore[operator]
    )
    names = _names(db, {
        mt.manager_id if mt else None,
        mt.reviewed_by_id if mt else None,
        mt.reopened_by_id if mt else None,
        *(ev.actor_id for ev in (mt.events if mt else [])),
    })
    history = [
        HistoryItem(action=ev.action, by=names.get(ev.actor_id), note=ev.note, at=ev.created_at)
        for ev in (mt.events if mt else [])
    ]
    return MonthlyTimesheetOut(
        id=mt.id if mt else None,
        month=start.strftime("%Y-%m"),
        employee=emp_service.to_list_item(emp),
        status=status,
        deadline=deadline,
        can_submit=(rel == "self" and editable and (today >= _next_month(start) or is_leaver_final)),
        can_hr_submit=can_hr_submit,
        can_edit=(rel == "self" and editable),
        can_review=(mt is not None and _can_review(db, viewer, mt)),
        can_reopen=(mt is not None and MANAGE in viewer.permission_codes and status == MonthlyTimesheetStatus.approved
                    and viewer.employee_id != emp.id),
        submitted_at=mt.submitted_at if mt else None,
        manager_name=names.get(mt.manager_id) if mt else None,
        manager_action_at=mt.manager_action_at if mt else None,
        manager_note=mt.manager_note if mt else None,
        reviewed_by=names.get(mt.reviewed_by_id) if mt else None,
        reviewed_at=mt.reviewed_at if mt else None,
        review_note=mt.review_note if mt else None,
        reopened_by=names.get(mt.reopened_by_id) if mt else None,
        reopened_at=mt.reopened_at if mt else None,
        reopen_reason=mt.reopen_reason if mt else None,
        office_minutes_total=sum(r.office_minutes or 0 for r in rows),
        activity_minutes_total=sum(r.activity_minutes for r in rows),
        days=rows,
        warnings=warnings,
        history=history,
    )


def _get_mt(db: Session, emp_id: uuid.UUID, start: date) -> MonthlyTimesheet | None:
    return db.scalar(select(MonthlyTimesheet).where(
        MonthlyTimesheet.employee_id == emp_id, MonthlyTimesheet.month == start))


def get_monthly(db: Session, viewer: User, emp: Employee, rel: str, month: str | None) -> MonthlyTimesheetOut:
    start, _ = att.parse_month(month)
    if start < SWITCHOVER_DATE:
        raise bad_request("before_switchover", "Monthly timesheets start from January 2027.")
    mt = _get_mt(db, emp.id, start)
    return _to_out(db, viewer, emp, start, mt, rel)


def save_activities(db: Session, user: User, d: date, data: SaveIn, meta: RequestMeta) -> None:
    """Save daily activities for a day from Jan 2027 onwards (until the month is submitted)."""
    from app.models import Project, TaskCategory, TimesheetStatus

    emp = user.employee
    if d > att.org_today():
        raise bad_request("future_date", "You can’t log activities for future dates.", {"work_date": "Choose today or earlier."})
    if emp.date_of_joining and d < emp.date_of_joining:
        raise bad_request("invalid_date", "That’s before your joining date.")
    month_start = d.replace(day=1)
    mt = _get_mt(db, emp.id, month_start)
    if mt is not None and mt.status not in EDITABLE_MONTHLY:
        raise conflict("month_locked", "This month’s timesheet has been submitted.")

    proj_ids = {e.project_id for e in data.entries if e.project_id}
    cat_ids = {e.category_id for e in data.entries}
    if proj_ids and len(
        db.scalars(select(Project.id).where(Project.id.in_(proj_ids), Project.is_active.is_(True))).all()
    ) != len(proj_ids):
        raise bad_request("invalid_project", "One of those projects isn’t available.")
    if cat_ids and len(
        db.scalars(select(TaskCategory.id).where(TaskCategory.id.in_(cat_ids), TaskCategory.is_active.is_(True))).all()
    ) != len(cat_ids):
        raise bad_request("invalid_category", "One of those categories isn’t available.")

    ts = db.scalar(select(Timesheet).where(Timesheet.employee_id == emp.id, Timesheet.work_date == d))
    if ts is None:
        ts = Timesheet(employee_id=emp.id, work_date=d, status=TimesheetStatus.draft)
        db.add(ts)
        db.flush()
    ts.entries.clear()
    db.flush()
    for i, e in enumerate(data.entries):
        ts.entries.append(TimesheetEntry(
            position=i, project_id=e.project_id, category_id=e.category_id,
            minutes=e.minutes, description=e.description,
        ))
    ts.total_minutes = sum(e.minutes for e in data.entries)
    audit.record(db, "timesheet.activities.saved", actor_id=user.id, meta=meta, entity_type="timesheet", entity_id=ts.id,
                 details={"employee_id": emp.employee_code, "date": d.isoformat(), "minutes": ts.total_minutes})
    db.commit()


def _notify_email(db: Session, to_user: User, subject: str, body: str, template: str, **ctx) -> OutgoingEmail | None:
    if not to_user.employee:
        return None
    addr = to_user.employee.work_email or to_user.employee.personal_email
    if not addr:
        return None
    return queue_email(db, to=addr, template=template, related_user_id=to_user.id,
                       context={"full_name": to_user.employee.full_name, "subject": subject, "body": body, **ctx})


def submit_month(db: Session, user: User, month: str, meta: RequestMeta) -> tuple[MonthlyTimesheetOut, list[OutgoingEmail]]:
    emp = user.employee
    start, _ = att.parse_month(month)
    if start < SWITCHOVER_DATE:
        raise bad_request("before_switchover", "Monthly timesheets start from January 2027.")
    if att.org_today() < _next_month(start) and not _is_leaver_final_month(emp, start):
        raise bad_request("month_not_ended", "You can submit a month once it has ended.")

    mt = _get_mt(db, emp.id, start)
    if mt is None:
        mt = MonthlyTimesheet(employee_id=emp.id, month=start, status=MonthlyTimesheetStatus.draft,
                              due_date=emp.date_of_exit if _is_leaver_final_month(emp, start) else None)
        db.add(mt)
        db.flush()
    elif mt.status not in EDITABLE_MONTHLY:
        raise conflict("already_submitted", "This month’s timesheet has already been submitted.")

    mt.status = MonthlyTimesheetStatus.submitted
    mt.submitted_at = _now()
    mt.submitted_by_id = user.id
    mt.events.append(MonthlyTimesheetEvent(action="submitted", actor_id=user.id))
    audit.record(db, "monthly_timesheet.submitted", actor_id=user.id, meta=meta, entity_type="monthly_timesheet",
                 entity_id=mt.id, details={"employee_id": emp.employee_code, "month": start.strftime("%Y-%m")})

    emails: list[OutgoingEmail] = []
    m_label = start.strftime("%B %Y")
    named = approvals.goes_to_named(db, emp, MANAGE)
    for decider in approvals.deciders(db, emp, MANAGE):
        link = "/approvals" if named else (
            "/team/approvals" if decider.employee_id == emp.reporting_manager_id and MANAGE not in decider.permission_codes
            else "/hr/timesheets"
        )
        notif.notify(db, decider.id, "monthly_timesheet_submitted", "timesheets",
                     f"{emp.full_name} submitted {m_label} timesheet", link=link,
                     entity=("monthly_timesheet", mt.id), actor_id=user.id)
        em = _notify_email(db, decider, f"{emp.full_name} submitted {m_label} timesheet",
                           f"{emp.full_name} submitted their {m_label} timesheet for review.",
                           "monthly_timesheet_submitted", employee_name=emp.full_name, month=m_label)
        if em:
            emails.append(em)
    db.commit()
    db.refresh(mt)
    return _to_out(db, user, emp, start, mt, "self"), emails


def hr_submit_leaver_month(
    db: Session, actor: User, employee_id: uuid.UUID, month: str, note: str | None, meta: RequestMeta
) -> tuple[MonthlyTimesheetOut, list[OutgoingEmail]]:
    """HR submits a leaver's missed final month with a required note."""
    if MANAGE not in actor.permission_codes or actor.employee_id == employee_id:
        raise forbidden("cannot_submit", "Only HR can submit a leaver’s missed final month.")
    emp = db.get(Employee, employee_id)
    if emp is None:
        raise not_found("Employee not found.")
    start, _ = att.parse_month(month)
    if start < SWITCHOVER_DATE:
        raise bad_request("before_switchover", "Monthly timesheets start from January 2027.")
    if not _is_leaver_final_month(emp, start) or att.org_today() <= emp.date_of_exit:  # type: ignore[operator]
        raise bad_request("not_missed_leaver", "HR can submit only after a leaver misses their last working day.")
    if not note:
        raise bad_request("note_required", "Add a note explaining why HR is submitting this month.", {"note": "Note is required."})

    mt = _get_mt(db, emp.id, start)
    if mt is None:
        mt = MonthlyTimesheet(employee_id=emp.id, month=start, status=MonthlyTimesheetStatus.draft, due_date=emp.date_of_exit)
        db.add(mt)
        db.flush()
    elif mt.status not in EDITABLE_MONTHLY:
        raise conflict("already_submitted", "This month’s timesheet has already been submitted.")

    mt.status = MonthlyTimesheetStatus.submitted
    mt.submitted_at = _now()
    mt.submitted_by_id = actor.id
    mt.events.append(MonthlyTimesheetEvent(action="submitted", actor_id=actor.id, note=f"Submitted by HR: {note}"))
    audit.record(db, "monthly_timesheet.hr_submitted", actor_id=actor.id, meta=meta, entity_type="monthly_timesheet",
                 entity_id=mt.id, details={"employee_id": emp.employee_code, "month": start.strftime("%Y-%m"), "note": note})

    emails: list[OutgoingEmail] = []
    m_label = start.strftime("%B %Y")
    for decider in approvals.deciders(db, emp, MANAGE):
        notif.notify(db, decider.id, "monthly_timesheet_submitted", "timesheets",
                     f"HR submitted {emp.full_name}’s final {m_label} timesheet", link="/hr/timesheets",
                     entity=("monthly_timesheet", mt.id), actor_id=actor.id)
        em = _notify_email(db, decider, f"HR submitted {emp.full_name}’s {m_label} timesheet",
                           f"HR submitted {emp.full_name}’s final {m_label} timesheet: {note}",
                           "monthly_timesheet_submitted", employee_name=emp.full_name, month=m_label)
        if em:
            emails.append(em)
    db.commit()
    db.refresh(mt)
    return _to_out(db, actor, emp, start, mt, "hr"), emails


def _get_mt_by_id(db: Session, mt_id: uuid.UUID) -> MonthlyTimesheet:
    mt = db.scalar(select(MonthlyTimesheet).where(MonthlyTimesheet.id == mt_id).with_for_update(of=MonthlyTimesheet))
    if mt is None:
        raise not_found("Monthly timesheet not found.")
    return mt


def decide_month(
    db: Session, viewer: User, mt_id: uuid.UUID, approve: bool, note: str | None, meta: RequestMeta
) -> tuple[MonthlyTimesheetOut, list[OutgoingEmail]]:
    from app.services.timesheets import relation

    mt = _get_mt_by_id(db, mt_id)
    rel = relation(db, viewer, mt.employee)
    if rel is None:
        raise not_found("Monthly timesheet not found.")
    if not _can_review(db, viewer, mt):
        if mt.status not in WAITING_MONTHLY:
            raise conflict("already_decided", "This month’s timesheet has already been decided.")
        raise forbidden("cannot_review", "You can’t review this timesheet.")
    if not approve and not note:
        raise bad_request("note_required", "Add a comment explaining what needs fixing.", {"note": "Comment is required."})

    emp = mt.employee
    m_label = mt.month.strftime("%B %Y")
    emails: list[OutgoingEmail] = []
    is_manager_step = (
        emp.reporting_manager_id
        and viewer.employee_id == emp.reporting_manager_id
        and mt.status == MonthlyTimesheetStatus.submitted
        and not approvals.goes_to_named(db, emp, MANAGE)
    )

    if not approve:
        mt.status = MonthlyTimesheetStatus.returned
        if is_manager_step:
            mt.manager_id = viewer.id
            mt.manager_action_at = _now()
            mt.manager_note = note
        else:
            mt.reviewed_by_id = viewer.id
            mt.reviewed_at = _now()
            mt.review_note = note
        mt.events.append(MonthlyTimesheetEvent(action="returned", actor_id=viewer.id, note=note))
        audit.record(db, "monthly_timesheet.returned", actor_id=viewer.id, meta=meta, entity_type="monthly_timesheet",
                     entity_id=mt.id, details={"employee_id": emp.employee_code, "month": mt.month.strftime("%Y-%m"), "note": note})
        notif.notify(db, notif.active_user_id(emp), "monthly_timesheet_returned", "timesheets",
                     f"Your {m_label} timesheet was returned: {note}", link=f"/me/timesheets?month={mt.month.strftime('%Y-%m')}",
                     entity=("monthly_timesheet", mt.id), actor_id=viewer.id)
        if emp.user:
            em = _notify_email(db, emp.user, f"{m_label} timesheet returned",
                               f"Your {m_label} timesheet was returned: {note}",
                               "monthly_timesheet_returned", month=m_label, note=note)
            if em:
                emails.append(em)
        db.commit()
        db.refresh(mt)
        rel = relation(db, viewer, emp) or "hr"
        return _to_out(db, viewer, emp, mt.month, mt, rel), emails

    if is_manager_step:
        mt.status = MonthlyTimesheetStatus.manager_approved
        mt.manager_id = viewer.id
        mt.manager_action_at = _now()
        mt.manager_note = note
        mt.events.append(MonthlyTimesheetEvent(action="manager_approved", actor_id=viewer.id, note=note))
        audit.record(db, "monthly_timesheet.manager_approved", actor_id=viewer.id, meta=meta, entity_type="monthly_timesheet",
                     entity_id=mt.id, details={"employee_id": emp.employee_code, "month": mt.month.strftime("%Y-%m"), "note": note})
        for hr_u in approvals.hr_deciders(db, emp, MANAGE):
            notif.notify(db, hr_u.id, "monthly_timesheet_waiting_hr", "timesheets",
                         f"{emp.full_name}’s {m_label} timesheet is waiting for HR approval",
                         link="/hr/timesheets", entity=("monthly_timesheet", mt.id), actor_id=viewer.id)
            em = _notify_email(db, hr_u, f"{emp.full_name}’s {m_label} timesheet waiting for HR",
                               f"{emp.full_name}’s {m_label} timesheet was approved by their manager and needs HR approval.",
                               "monthly_timesheet_waiting_hr", employee_name=emp.full_name, month=m_label)
            if em:
                emails.append(em)
        db.commit()
        db.refresh(mt)
        rel = relation(db, viewer, emp) or "manager"
        return _to_out(db, viewer, emp, mt.month, mt, rel), emails

    # Final HR approval (or HR stepping in / no manager): freeze the day rows snapshot.
    end = _month_end(mt.month)
    ctx = att.load_context(db, [emp.id], mt.month, end)
    snapshot = []
    d = mt.month
    while d <= end:
        snapshot.append(_live_day_dict(att.build_day(emp, d, ctx)))
        d += timedelta(days=1)
    mt.day_rows_snapshot = snapshot
    mt.status = MonthlyTimesheetStatus.approved
    mt.reviewed_by_id = viewer.id
    mt.reviewed_at = _now()
    mt.review_note = note
    mt.events.append(MonthlyTimesheetEvent(action="approved", actor_id=viewer.id, note=note))
    audit.record(db, "monthly_timesheet.approved", actor_id=viewer.id, meta=meta, entity_type="monthly_timesheet",
                 entity_id=mt.id, details={"employee_id": emp.employee_code, "month": mt.month.strftime("%Y-%m"), "note": note})
    notif.notify(db, notif.active_user_id(emp), "monthly_timesheet_approved", "timesheets",
                 f"Your {m_label} timesheet was approved", link=f"/me/timesheets?month={mt.month.strftime('%Y-%m')}",
                 entity=("monthly_timesheet", mt.id), actor_id=viewer.id)
    if emp.user:
        em = _notify_email(db, emp.user, f"{m_label} timesheet approved",
                           f"Your {m_label} timesheet has been approved.",
                           "monthly_timesheet_approved", month=m_label)
        if em:
            emails.append(em)
    db.commit()
    db.refresh(mt)
    rel = relation(db, viewer, emp) or "hr"
    return _to_out(db, viewer, emp, mt.month, mt, rel), emails


def reopen_month(db: Session, viewer: User, mt_id: uuid.UUID, note: str | None, meta: RequestMeta) -> MonthlyTimesheetOut:
    from app.services.timesheets import relation

    mt = _get_mt_by_id(db, mt_id)
    rel = relation(db, viewer, mt.employee)
    if rel is None:
        raise not_found("Monthly timesheet not found.")
    if MANAGE not in viewer.permission_codes or viewer.employee_id == mt.employee_id:
        raise forbidden("cannot_reopen", "Only HR can reopen someone else’s approved timesheet.")
    if mt.status != MonthlyTimesheetStatus.approved:
        raise conflict("not_approved", "Only an approved timesheet can be reopened.")
    if not note:
        raise bad_request("note_required", "Say why you’re reopening it.", {"note": "Reason is required."})

    mt.status = MonthlyTimesheetStatus.returned
    mt.day_rows_snapshot = None
    mt.reopened_by_id = viewer.id
    mt.reopened_at = _now()
    mt.reopen_reason = note
    mt.events.append(MonthlyTimesheetEvent(action="reopened", actor_id=viewer.id, note=note))
    audit.record(db, "monthly_timesheet.reopened", actor_id=viewer.id, meta=meta, entity_type="monthly_timesheet",
                 entity_id=mt.id, details={"employee_id": mt.employee.employee_code, "month": mt.month.strftime("%Y-%m"), "reason": note})
    m_label = mt.month.strftime("%B %Y")
    notif.notify(db, notif.active_user_id(mt.employee), "monthly_timesheet_reopened", "timesheets",
                 f"Your {m_label} timesheet was reopened: {note}", link=f"/me/timesheets?month={mt.month.strftime('%Y-%m')}",
                 entity=("monthly_timesheet", mt.id), actor_id=viewer.id)
    db.commit()
    db.refresh(mt)
    rel = relation(db, viewer, mt.employee) or "hr"
    return _to_out(db, viewer, mt.employee, mt.month, mt, rel)


def monthly_queue(db: Session, viewer: User, status_filter: str | None, month: str | None) -> list[MonthlyQueueItem]:
    from app.services.timesheets import threshold

    stmt = select(MonthlyTimesheet).join(MonthlyTimesheet.employee).where(MonthlyTimesheet.employee_id != viewer.employee_id)
    if status_filter == "submitted":
        stmt = stmt.where(MonthlyTimesheet.status.in_(WAITING_MONTHLY))
    elif status_filter and status_filter != "all":
        stmt = stmt.where(MonthlyTimesheet.status == MonthlyTimesheetStatus(status_filter))
    if month:
        start, _ = att.parse_month(month)
        stmt = stmt.where(MonthlyTimesheet.month == start)
    rows = db.scalars(stmt.order_by(MonthlyTimesheet.month.desc(), Employee.full_name).limit(300)).unique().all()

    is_hr = MANAGE in viewer.permission_codes
    if not is_hr:
        rows = [
            r for r in rows
            if (r.employee.reporting_manager_id == viewer.employee_id and "team.approve" in viewer.permission_codes)
            or approvals.goes_to_named(db, r.employee, MANAGE)
        ]

    today = att.org_today()
    limit = threshold(db)
    out: list[MonthlyQueueItem] = []
    for mt in rows:
        end = _month_end(mt.month)
        d_rows, warnings = _build_rows(db, mt.employee, mt.month, end, mt, limit, today)
        out.append(MonthlyQueueItem(
            id=mt.id,
            month=mt.month.strftime("%Y-%m"),
            employee=emp_service.to_list_item(mt.employee),
            status=mt.status,
            deadline=mt.due_date or monthly_deadline(db, mt.month),
            submitted_at=mt.submitted_at,
            office_minutes_total=sum(r.office_minutes or 0 for r in d_rows),
            activity_minutes_total=sum(r.activity_minutes for r in d_rows),
            warning_count=len(warnings),
            can_review=_can_review(db, viewer, mt),
        ))
    return out


def monthly_pending_count(db: Session, viewer: User) -> int:
    if MANAGE not in viewer.permission_codes:
        return len([x for x in monthly_queue(db, viewer, "submitted", None) if x.can_review])
    return db.scalar(select(func.count(MonthlyTimesheet.id)).where(
        MonthlyTimesheet.status.in_(WAITING_MONTHLY),
        MonthlyTimesheet.employee_id != viewer.employee_id,
    )) or 0


def _ended_months_since_switchover(today: date) -> list[date]:
    cur = today.replace(day=1)
    m = SWITCHOVER_DATE
    months: list[date] = []
    while m < cur:
        months.append(m)
        m = _next_month(m)
    return months


def late_timesheets(db: Session, viewer: User, today: date | None = None) -> list[LateTimesheetItem]:
    today = today or att.org_today()
    if today < _next_month(SWITCHOVER_DATE):
        return []
    is_hr = MANAGE in viewer.permission_codes
    if is_hr:
        people = db.scalars(select(Employee).where(
            staff(), Employee.employment_status == EmploymentStatus.active, Employee.id != viewer.employee_id
        ).order_by(Employee.full_name)).unique().all()
    elif "team.read" in viewer.permission_codes and viewer.employee_id:
        people = db.scalars(select(Employee).where(
            staff(), Employee.employment_status == EmploymentStatus.active,
            Employee.reporting_manager_id == viewer.employee_id,
        ).order_by(Employee.full_name)).unique().all()
    else:
        return []

    ids = [p.id for p in people]
    if not ids:
        return []
    mts = {(m.employee_id, m.month): m for m in db.scalars(select(MonthlyTimesheet).where(
        MonthlyTimesheet.employee_id.in_(ids), MonthlyTimesheet.month >= SWITCHOVER_DATE)).all()}

    out: list[LateTimesheetItem] = []
    for m_start in _ended_months_since_switchover(today):
        dl = monthly_deadline(db, m_start)
        if today <= dl:
            continue
        for p in people:
            if p.date_of_joining and p.date_of_joining > _month_end(m_start):
                continue
            mt = mts.get((p.id, m_start))
            st = mt.status if mt else MonthlyTimesheetStatus.draft
            if st in EDITABLE_MONTHLY:
                out.append(LateTimesheetItem(
                    month=m_start.strftime("%Y-%m"),
                    deadline=dl,
                    employee=emp_service.to_list_item(p),
                    status=st,
                ))
    return out


def send_deadline_reminders(db: Session, today: date | None = None) -> list[OutgoingEmail]:
    """On the 3rd working day of a month, email active employees who haven't submitted the previous month."""
    today = today or att.org_today()
    prev = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    if prev < SWITCHOVER_DATE:
        return []
    dl = monthly_deadline(db, prev)
    if today != dl:
        return []

    people = db.scalars(select(Employee).where(staff(), Employee.employment_status == EmploymentStatus.active)).unique().all()
    mts = {m.employee_id: m for m in db.scalars(select(MonthlyTimesheet).where(MonthlyTimesheet.month == prev)).all()}
    emails: list[OutgoingEmail] = []
    m_label = prev.strftime("%B %Y")
    for p in people:
        if p.date_of_joining and p.date_of_joining > _month_end(prev):
            continue
        mt = mts.get(p.id)
        if mt and mt.status not in EDITABLE_MONTHLY:
            continue
        if mt and mt.deadline_reminded_at is not None:
            continue
        if mt is None:
            mt = MonthlyTimesheet(employee_id=p.id, month=prev, status=MonthlyTimesheetStatus.draft)
            db.add(mt)
        mt.deadline_reminded_at = _now()
        if p.user:
            em = _notify_email(db, p.user, f"Reminder: submit your {m_label} timesheet today",
                               f"Today ({dl.isoformat()}) is the deadline to submit your {m_label} timesheet.",
                               "monthly_timesheet_deadline", month=m_label, deadline=dl.isoformat())
            if em:
                emails.append(em)
            notif.notify(db, p.user.id, "monthly_timesheet_deadline", "timesheets",
                         f"Reminder: submit your {m_label} timesheet today",
                         link=f"/me/timesheets?month={prev.strftime('%Y-%m')}", entity=("monthly_timesheet", mt.id))
    db.commit()
    return emails


def unsubmitted_months_for(db: Session, emp: Employee, today: date | None = None) -> list[date]:
    today = today or att.org_today()
    ended = _ended_months_since_switchover(today)
    if not ended:
        return []
    mts = {m.month: m for m in db.scalars(select(MonthlyTimesheet).where(
        MonthlyTimesheet.employee_id == emp.id, MonthlyTimesheet.month >= SWITCHOVER_DATE)).all()}
    out = []
    for m_start in ended:
        if emp.date_of_joining and emp.date_of_joining > _month_end(m_start):
            continue
        mt = mts.get(m_start)
        if mt is None or mt.status in EDITABLE_MONTHLY:
            out.append(m_start)
    return out
