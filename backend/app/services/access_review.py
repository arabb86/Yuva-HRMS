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
from app.services import audit
from app.services.audit import RequestMeta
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


def hr_grants(db: Session) -> list[ReviewPerson]:
    """Strong powers HR gave during onboarding (23 Nov 2026) that the System Admin hasn't looked at yet.

    Read from the audit log: HR's latest role change for each person, kept while they still hold a role
    it added with a strong power, until the System Admin marks it as looked at.
    """
    rows = db.scalars(select(AuditLog).where(AuditLog.action == "user.roles.set_by_hr").order_by(AuditLog.occurred_at.desc())).all()
    reviewed = {
        entity_id: at for entity_id, at in db.execute(
            select(AuditLog.entity_id, func.max(AuditLog.occurred_at))
            .where(AuditLog.action == "access.hr_grant.reviewed").group_by(AuditLog.entity_id)
        ).all()
    }
    roles = {r.code: r for r in db.scalars(select(Role)).all()}
    # Per person: every role HR added since the System Admin last looked, the latest change first.
    pending: dict[str, list[AuditLog]] = {}
    for row in rows:
        if row.entity_id in reviewed and reviewed[row.entity_id] >= row.occurred_at:
            continue
        pending.setdefault(row.entity_id, []).append(row)

    today = org_today()
    out: list[ReviewPerson] = []
    for entity_id, changes in pending.items():
        u = db.get(User, entity_id)
        if u is None or not u.is_active or u.employee.employment_status == EmploymentStatus.exited \
                or (u.employee.date_of_exit and u.employee.date_of_exit < today):
            continue
        added: set[str] = set()
        for row in changes:
            added |= set(row.details.get("after", [])) - set(row.details.get("before", []))
        added &= set(u.role_codes)  # only what they still hold
        perms = {p.code for c in added if c in roles for p in roles[c].permissions}
        labels = [label for label, ps in POWERS if perms & ps]
        if not labels:
            continue
        strong = sorted(roles[c].name for c in added if {p.code for p in roles[c].permissions} & set().union(*(ps for _, ps in POWERS)))
        latest = changes[0]
        by = db.get(User, latest.actor_user_id) if latest.actor_user_id else None
        note = f"{', '.join(strong)} given by {by.employee.full_name if by else 'HR'} · " + " · ".join(labels)
        out.append(_person(u, note, latest.occurred_at))
    out.sort(key=lambda p: p.at, reverse=True)
    return out


def mark_hr_grant_reviewed(db: Session, user: User, actor: User, meta: RequestMeta) -> None:
    audit.record(db, "access.hr_grant.reviewed", actor_id=actor.id, meta=meta, entity_type="user", entity_id=user.id,
                 details={"employee_id": user.username, "roles": user.role_codes})
    db.commit()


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

    return AccessReviewOut(accounts=len(active), leavers_active=leavers, hr_grants=hr_grants(db),
                           powers=powers, roles=roles, never_signed_in=never, dormant=dormant,
                           dormant_days=DORMANT_DAYS, failed_by_account=by_account, failed_unknown_ids=unknown,
                           failed_days=FAILED_DAYS)
