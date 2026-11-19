"""Access review for the System Admin's Home (18 Nov 2026).

Answers "who can get in, and with what powers?" from data the system already keeps:
accounts, roles and the audit log. It never reads attendance, leave, timesheets or pay.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import BUILT_IN
from app.models import AuditLog, Employee, Role, User
from app.models.employee import EmploymentStatus
from app.schemas.admin import AccessReviewOut, FailedSignIns, ReviewPerson, RoleCount
from app.services.onboarding import org_today

DORMANT_DAYS = 30
FAILED_DAYS = 7

# Powers worth a second look, in the order they're shown. Labels are what the System Admin reads.
POWERS: list[tuple[str, set[str]]] = [
    ("Manages users and roles", {"users.write", "roles.write"}),
    ("Sees pay", {"payroll.read", "payroll.manage"}),
    ("Sees all employee records", {"employees.read", "employees.write"}),
]


def _person(u: User, note: str | None = None, at: datetime | None = None) -> ReviewPerson:
    return ReviewPerson(user_id=u.id, employee_id=u.username, name=u.employee.full_name,
                        roles=sorted(r.name for r in u.roles), note=note, at=at)


def review(db: Session) -> AccessReviewOut:
    now = datetime.now(timezone.utc)
    today = org_today()
    active = db.scalars(select(User).where(User.is_active.is_(True)).join(User.employee).order_by(Employee.full_name)).unique().all()

    leavers, powers, never, dormant = [], [], [], []
    for u in active:
        emp = u.employee
        if emp.employment_status == EmploymentStatus.exited or (emp.date_of_exit and emp.date_of_exit < today):
            leavers.append(_person(u, f"Left {emp.date_of_exit:%-d %b %Y}" if emp.date_of_exit else "Marked as left"))
        held = u.permission_codes
        labels = [label for label, perms in POWERS if held & perms]
        if labels:
            powers.append(_person(u, " · ".join(labels)))
        if u.last_login_at is None:
            never.append(_person(u, "Invited", u.created_at))
        elif u.last_login_at < now - timedelta(days=DORMANT_DAYS):
            dormant.append(_person(u, "Last signed in", u.last_login_at))

    roles = []
    for r in db.scalars(select(Role).order_by(Role.name)).all():
        roles.append(RoleCount(code=r.code, name=r.name, built_in=r.code in BUILT_IN,
                               count=sum(1 for u in active if r in u.roles)))
    roles.sort(key=lambda r: (-r.count, r.name))

    since = now - timedelta(days=FAILED_DAYS)
    failed = db.execute(
        select(AuditLog.entity_id, func.count(AuditLog.id), func.max(AuditLog.occurred_at))
        .where(AuditLog.action == "auth.login.failed", AuditLog.occurred_at >= since,
               AuditLog.details["reason"].astext == "wrong_password")
        .group_by(AuditLog.entity_id)
        .order_by(func.count(AuditLog.id).desc())
        .limit(5)
    ).all()
    by_account = []
    for entity_id, n, last in failed:
        u = db.get(User, entity_id) if entity_id else None
        if u is not None:
            by_account.append(FailedSignIns(user_id=u.id, employee_id=u.username, name=u.employee.full_name, count=n,
                                            last_at=last, locked=bool(u.locked_until and u.locked_until > now)))
    unknown = db.scalar(
        select(func.count(AuditLog.id)).where(AuditLog.action == "auth.login.failed", AuditLog.occurred_at >= since,
                                              AuditLog.details["reason"].astext == "unknown_id")
    ) or 0

    return AccessReviewOut(accounts=len(active), leavers_active=leavers, powers=powers, roles=roles, never_signed_in=never, dormant=dormant,
                           dormant_days=DORMANT_DAYS, failed_by_account=by_account, failed_unknown_ids=unknown,
                           failed_days=FAILED_DAYS)
