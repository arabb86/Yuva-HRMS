"""Who decides a request (leave, timesheet, attendance request). Decided 11 Nov 2026:

- HR decides everyone's requests. There are no manager approvals.
- Requests from HR themselves (anyone holding the module's "manage" permission) go to one person the
  System Admin names. Until someone is named, the System Admins decide them.
- The named person's own requests go back to HR like anyone else's.
- Nobody decides their own.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Employee, EmploymentStatus, Role, User
from app.services import settings as settings_service


def _usable(u: User | None) -> bool:
    return bool(u and u.is_active and u.employee and u.employee.employment_status == EmploymentStatus.active)


def named_approver(db: Session) -> User | None:
    uid = settings_service.get(db, "approvals").get("hr_requests_approver")
    if not uid:
        return None
    try:
        u = db.get(User, uuid.UUID(str(uid)))
    except ValueError:
        return None
    return u if _usable(u) else None


def hr_request_approvers(db: Session) -> list[User]:
    """The people who decide HR's own requests: the named person, or else every active System Admin."""
    u = named_approver(db)
    if u is not None:
        return [u]
    admins = db.scalars(select(User).where(User.is_active.is_(True), User.roles.any(Role.code == "super_admin"))).all()
    return [a for a in admins if _usable(a)]


def is_hr_request_approver(db: Session, user: User) -> bool:
    return any(a.id == user.id for a in hr_request_approvers(db))


def _is_hr(emp: Employee, manage: str) -> bool:
    return emp.user is not None and manage in emp.user.permission_codes


def goes_to_named(db: Session, emp: Employee, manage: str) -> bool:
    """True when this person's requests are decided by the named approver rather than HR."""
    if not _is_hr(emp, manage):
        return False
    return not any(emp.user and a.id == emp.user.id for a in hr_request_approvers(db))


def can_decide(db: Session, viewer: User, emp: Employee, manage: str, status: str | None = None) -> bool:
    if viewer.employee_id == emp.id:
        return False
    if goes_to_named(db, emp, manage):
        return is_hr_request_approver(db, viewer)

    # If the request is in manager_approved (waiting for HR), only HR can approve it.
    if status == "manager_approved":
        return manage in viewer.permission_codes

    # For pending / submitted requests:
    # 1. Direct reporting manager can decide if they have team.approve permission.
    if emp.reporting_manager_id and viewer.employee_id == emp.reporting_manager_id and "team.approve" in viewer.permission_codes:
        return True

    # 2. HR can decide (directly if no manager, or stepping in if manager has not acted).
    return manage in viewer.permission_codes


def deciders(db: Session, emp: Employee, manage: str) -> list[User]:
    """Who to notify about a new request from this person."""
    if goes_to_named(db, emp, manage):
        pool = hr_request_approvers(db)
    elif emp.reporting_manager_id:
        mgr = db.scalar(select(User).where(User.employee_id == emp.reporting_manager_id, User.is_active.is_(True)))
        if mgr and _usable(mgr) and "team.approve" in mgr.permission_codes and mgr.employee_id != emp.id:
            return [mgr]
        pool = [u for u in db.scalars(select(User).where(User.is_active.is_(True))).all() if manage in u.permission_codes]
    else:
        pool = [u for u in db.scalars(select(User).where(User.is_active.is_(True))).all() if manage in u.permission_codes]
    return [u for u in pool if _usable(u) and u.employee_id != emp.id]


def hr_deciders(db: Session, emp: Employee, manage: str) -> list[User]:
    """Who to notify about a request that passed manager approval and is waiting for HR."""
    if goes_to_named(db, emp, manage):
        pool = hr_request_approvers(db)
    else:
        pool = [u for u in db.scalars(select(User).where(User.is_active.is_(True))).all() if manage in u.permission_codes]
    return [u for u in pool if _usable(u) and u.employee_id != emp.id]


# ---------------------------------------------------------------- the setting (System Admin)

MANAGES = {"leave.manage": "leave", "timesheets.manage": "timesheets", "attendance.manage": "attendance requests"}


def approver_out(db: Session):
    from app.schemas.admin import ApproverOut

    uid = settings_service.get(db, "approvals").get("hr_requests_approver")
    named = named_approver(db)
    if uid and named is None:
        return ApproverOut(user_id=None, employee_id=None, full_name=None, is_default=True,
                           problem="The person chosen earlier can no longer sign in, so the System Admins decide for now.")
    if named is None:
        return ApproverOut(user_id=None, employee_id=None, full_name=None, is_default=True)
    return ApproverOut(user_id=str(named.id), employee_id=named.username, full_name=named.employee.full_name, is_default=False)


def set_approver(db: Session, user_id: str | None, actor: User, meta) -> None:
    from app.core.errors import bad_request, conflict

    if user_id:
        try:
            u = db.get(User, uuid.UUID(user_id))
        except ValueError:
            u = None
        if not _usable(u):
            raise bad_request("invalid_user", "Choose someone who can sign in.", {"user_id": "Choose an active user."})
        for perm, label in MANAGES.items():
            if perm in u.permission_codes:
                others = [x for x in db.scalars(select(User).where(User.is_active.is_(True), User.id != u.id)).all()
                          if perm in x.permission_codes and _usable(x)]
                if not others:
                    raise conflict("no_one_left", f"{u.employee.full_name} is the only person who approves {label}, "
                                   "so nobody could approve their own. Choose someone else.")
    settings_service.put(db, "approvals", {"hr_requests_approver": user_id or None}, actor, meta)
