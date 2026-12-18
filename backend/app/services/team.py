import uuid
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, not_found
from app.models import (
    AttendanceDay,
    AttendanceRequest,
    Employee,
    EmploymentStatus,
    LeaveRequest,
    LeaveStatus,
    RequestStatus,
    Timesheet,
    TimesheetStatus,
    User,
)
from app.schemas.employees import Ref
from app.schemas.team import (
    TeamApprovalsOut,
    TeamCandidateOut,
    TeamMemberOut,
    TeamSummaryOut,
    UpcomingPerson,
)
from app.services import attendance as att_svc
from app.services import audit
from app.services import leave as leave_svc
from app.services import timesheets as ts_svc
from app.services.audit import RequestMeta
from app.services.staff import staff


def _team_employees(db: Session, manager_id: uuid.UUID) -> list[Employee]:
    return list(db.scalars(
        select(Employee).where(
            staff(),
            Employee.reporting_manager_id == manager_id,
            Employee.employment_status == EmploymentStatus.active,
        ).order_by(Employee.full_name)
    ).unique().all())


def get_summary(db: Session, manager_user: User) -> TeamSummaryOut:
    if not manager_user.employee_id:
        return TeamSummaryOut(team_count=0, present_today=0, on_leave_today=0, pending_approvals=0)

    today = att_svc.org_today()
    members = _team_employees(db, manager_user.employee_id)
    team_ids = [m.id for m in members]

    if not team_ids:
        return TeamSummaryOut(team_count=0, present_today=0, on_leave_today=0, pending_approvals=0)

    # 1. Present today (check-in recorded)
    present_today = db.scalar(
        select(func.count(AttendanceDay.id)).where(
            AttendanceDay.employee_id.in_(team_ids),
            AttendanceDay.work_date == today,
            AttendanceDay.check_in_at.is_not(None),
        )
    ) or 0

    # 2. On leave today
    on_leave_today = db.scalar(
        select(func.count(LeaveRequest.id)).where(
            LeaveRequest.employee_id.in_(team_ids),
            LeaveRequest.status.in_((LeaveStatus.approved, LeaveStatus.manager_approved)),
            LeaveRequest.start_date <= today,
            LeaveRequest.end_date >= today,
        )
    ) or 0

    # 3. Pending approvals for team
    pending_leave = db.scalar(
        select(func.count(LeaveRequest.id)).where(
            LeaveRequest.employee_id.in_(team_ids),
            LeaveRequest.status == LeaveStatus.pending,
        )
    ) or 0

    from app.models import MonthlyTimesheet, MonthlyTimesheetStatus
    from app.services import attendance as att
    from app.services import monthly_timesheets as mts

    if att.org_today() >= mts.SWITCHOVER_DATE:
        pending_ts = db.scalar(
            select(func.count(MonthlyTimesheet.id)).where(
                MonthlyTimesheet.employee_id.in_(team_ids),
                MonthlyTimesheet.status == MonthlyTimesheetStatus.submitted,
            )
        ) or 0
    else:
        pending_ts = db.scalar(
            select(func.count(Timesheet.id)).where(
                Timesheet.employee_id.in_(team_ids),
                Timesheet.status == TimesheetStatus.submitted,
            )
        ) or 0

    pending_att = db.scalar(
        select(func.count(AttendanceRequest.id)).where(
            AttendanceRequest.employee_id.in_(team_ids),
            AttendanceRequest.status == RequestStatus.pending,
        )
    ) or 0

    pending_total = pending_leave + pending_ts + pending_att

    # 4. Upcoming joiners (next 30 days)
    joiners = [
        UpcomingPerson(
            id=m.id,
            employee_code=m.employee_code,
            employee_id=m.employee_code,
            full_name=m.full_name,
            department=m.department.name if m.department else None,
            designation=m.designation.name if m.designation else None,
            date=m.date_of_joining,
        )
        for m in members
        if m.date_of_joining and today <= m.date_of_joining <= today + timedelta(days=30)
    ]

    # 5. Upcoming leavers (next 30 days)
    leavers = [
        UpcomingPerson(
            id=m.id,
            employee_code=m.employee_code,
            employee_id=m.employee_code,
            full_name=m.full_name,
            department=m.department.name if m.department else None,
            designation=m.designation.name if m.designation else None,
            date=m.date_of_exit,
        )
        for m in members
        if m.date_of_exit and today <= m.date_of_exit <= today + timedelta(days=30)
    ]

    return TeamSummaryOut(
        team_count=len(members),
        present_today=present_today,
        on_leave_today=on_leave_today,
        pending_approvals=pending_total,
        upcoming_joiners=joiners,
        upcoming_leavers=leavers,
    )


def list_members(db: Session, manager_user: User) -> list[TeamMemberOut]:
    if not manager_user.employee_id:
        return []

    today = att_svc.org_today()
    members = _team_employees(db, manager_user.employee_id)
    team_ids = [m.id for m in members]
    if not team_ids:
        return []

    # Map today's attendance
    att_rows = {
        row.employee_id: row
        for row in db.scalars(
            select(AttendanceDay).where(
                AttendanceDay.employee_id.in_(team_ids),
                AttendanceDay.work_date == today,
            )
        ).all()
    }

    # Map today's approved/manager_approved leaves
    leave_rows = {
        r.employee_id: r
        for r in db.scalars(
            select(LeaveRequest).where(
                LeaveRequest.employee_id.in_(team_ids),
                LeaveRequest.status.in_((LeaveStatus.approved, LeaveStatus.manager_approved)),
                LeaveRequest.start_date <= today,
                LeaveRequest.end_date >= today,
            )
        ).all()
    }

    res: list[TeamMemberOut] = []
    for m in members:
        day_att = att_rows.get(m.id)
        att_status = None
        if day_att and day_att.check_in_at:
            att_status = "present"
            if day_att.shift_start and day_att.grace_minutes is not None:
                ci_time = att_svc._local(day_att.check_in_at).time()
                after = att_svc._minutes(ci_time) - att_svc._minutes(day_att.shift_start)
                if after > day_att.grace_minutes:
                    att_status = "late"
        elif m.id in leave_rows:
            att_status = "on_leave"
        else:
            att_status = "not_checked_in"

        leave_today = leave_rows[m.id].leave_type.name if m.id in leave_rows else None

        res.append(
            TeamMemberOut(
                id=m.id,
                employee_code=m.employee_code,
                employee_id=m.employee_code,
                full_name=m.full_name,
                work_email=m.work_email,
                mobile=m.mobile,
                date_of_joining=m.date_of_joining,
                department=Ref(id=m.department.id, name=m.department.name) if m.department else None,
                designation=Ref(id=m.designation.id, name=m.designation.name) if m.designation else None,
                employment_type=m.employment_type.value if m.employment_type else None,
                employment_status=m.employment_status.value,
                attendance_today=att_status,
                leave_today=leave_today,
            )
        )
    return res


def add_member(db: Session, manager_user: User, employee_id: uuid.UUID, meta: RequestMeta) -> TeamMemberOut:
    if manager_user.employee_id == employee_id:
        raise bad_request("self_team_not_allowed", "You cannot add yourself to your own team.")

    target = db.get(Employee, employee_id)
    if target is None or target.employment_status != EmploymentStatus.active:
        raise not_found("Employee not found.")

    target.reporting_manager_id = manager_user.employee_id
    audit.record(
        db,
        "team.member_added",
        actor_id=manager_user.id,
        meta=meta,
        entity_type="employee",
        entity_id=target.id,
        details={
            "manager_id": manager_user.username,
            "employee_id": target.employee_code,
            "full_name": target.full_name,
        },
    )
    db.commit()
    return TeamMemberOut(
        id=target.id,
        employee_code=target.employee_code,
        employee_id=target.employee_code,
        full_name=target.full_name,
        work_email=target.work_email,
        mobile=target.mobile,
        date_of_joining=target.date_of_joining,
        department=Ref(id=target.department.id, name=target.department.name) if target.department else None,
        designation=Ref(id=target.designation.id, name=target.designation.name) if target.designation else None,
        employment_type=target.employment_type.value if target.employment_type else None,
        employment_status=target.employment_status.value,
    )


def remove_member(db: Session, manager_user: User, employee_id: uuid.UUID, meta: RequestMeta) -> None:
    target = db.get(Employee, employee_id)
    if target is None:
        raise not_found("Employee not found.")

    if target.reporting_manager_id != manager_user.employee_id:
        raise bad_request("not_team_member", "This person is not in your team.")

    target.reporting_manager_id = None
    audit.record(
        db,
        "team.member_removed",
        actor_id=manager_user.id,
        meta=meta,
        entity_type="employee",
        entity_id=target.id,
        details={
            "manager_id": manager_user.username,
            "employee_id": target.employee_code,
            "full_name": target.full_name,
        },
    )
    db.commit()


def list_candidates(db: Session, manager_user: User) -> list[TeamCandidateOut]:
    """Active employees who are not currently in this manager's team and not the manager themselves."""
    candidates = db.scalars(
        select(Employee).where(
            staff(),
            Employee.id != manager_user.employee_id,
            or_(
                Employee.reporting_manager_id.is_(None),
                Employee.reporting_manager_id != manager_user.employee_id,
            ),
            Employee.employment_status == EmploymentStatus.active,
        ).order_by(Employee.full_name)
    ).unique().all()

    return [
        TeamCandidateOut(
            id=c.id,
            employee_code=c.employee_code,
            employee_id=c.employee_code,
            full_name=c.full_name,
            department=c.department.name if c.department else None,
            designation=c.designation.name if c.designation else None,
        )
        for c in candidates
    ]


def get_team_approvals(db: Session, manager_user: User) -> TeamApprovalsOut:
    if not manager_user.employee_id:
        return TeamApprovalsOut(leave=[], timesheets=[], attendance=[])

    members = _team_employees(db, manager_user.employee_id)
    team_ids = [m.id for m in members]
    if not team_ids:
        return TeamApprovalsOut(leave=[], timesheets=[], attendance=[])

    # Pending leave requests
    leaves = db.scalars(
        select(LeaveRequest).where(
            LeaveRequest.employee_id.in_(team_ids),
            LeaveRequest.status == LeaveStatus.pending,
        ).order_by(LeaveRequest.created_at.asc())
    ).unique().all()

    from app.services import attendance as att
    from app.services import monthly_timesheets as mts

    if att.org_today() >= mts.SWITCHOVER_DATE:
        ts_rows = []
        monthly_ts = [x for x in mts.monthly_queue(db, manager_user, "submitted", None) if x.can_review]
    else:
        ts_rows = db.scalars(
            select(Timesheet).where(
                Timesheet.employee_id.in_(team_ids),
                Timesheet.status == TimesheetStatus.submitted,
            ).order_by(Timesheet.work_date.asc())
        ).unique().all()
        monthly_ts = []

    # Pending attendance requests
    atts = db.scalars(
        select(AttendanceRequest).where(
            AttendanceRequest.employee_id.in_(team_ids),
            AttendanceRequest.status == RequestStatus.pending,
        ).order_by(AttendanceRequest.created_at.asc())
    ).unique().all()

    return TeamApprovalsOut(
        leave=[leave_svc.request_out(db, r, manager_user, "manager") for r in leaves],
        timesheets=ts_svc.outs(db, manager_user, ts_rows),
        monthly_timesheets=monthly_ts,
        attendance=[att_svc.request_out(db, r, manager_user) for r in atts],
    )
