"""Creating and managing logins (Phase 1).

Phase 1 accounts are staff who need access before the onboarding module exists
(for example the first HR Admins), so they are created with onboarding already
complete. From Phase 3, new hires go through onboarding instead.
"""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.core.permissions import ADMIN_PERMISSIONS, PRIVILEGED_ROLES
from app.core.security import generate_temporary_password, hash_password
from app.models import (
    EmailLog,
    Employee,
    EmploymentStatus,
    OnboardingStatus,
    Role,
    User,
    employee_number_seq,
)
from app.models.employee import format_employee_code
from app.schemas.admin import UserCreateIn, UserOut
from app.services import audit
from app.services.audit import RequestMeta
from app.services.auth import revoke_all_refresh_tokens
from app.services.email import OutgoingEmail, queue_email


def _now() -> datetime:
    return datetime.now(timezone.utc)


def next_employee_code(db: Session) -> str:
    s = get_settings()
    number = db.scalar(select(employee_number_seq.next_value()))
    return format_employee_code(int(number), s.employee_id_prefix, s.employee_id_digits)


def _resolve_roles(db: Session, codes: list[str], actor: User | None) -> list[Role]:
    wanted = sorted(set(codes))
    roles = db.scalars(select(Role).where(Role.code.in_(wanted))).all()
    found = {r.code for r in roles}
    unknown = [c for c in wanted if c not in found]
    if unknown:
        raise bad_request("unknown_role", "Unknown role.", {"roles": f"Unknown role: {', '.join(unknown)}"})
    if actor is not None and (set(wanted) & PRIVILEGED_ROLES) and not (set(actor.role_codes) & PRIVILEGED_ROLES):
        raise forbidden("cannot_grant_role", "Only a System Admin can grant the System Admin role.")
    return list(roles)


def _is_admin_role(role: Role) -> bool:
    return role.code in PRIVILEGED_ROLES or bool({p.code for p in role.permissions} & ADMIN_PERMISSIONS)


# ---------------------------------------------------------------- roles HR sets during onboarding (23 Nov 2026)

def hr_assignable_roles(db: Session) -> list[Role]:
    """Every role HR may give a new hire: all of them except the System Admin role and any role that manages users or roles."""
    return [r for r in db.scalars(select(Role).order_by(Role.name)).all() if not _is_admin_role(r)]


def resolve_hr_roles(db: Session, codes: list[str]) -> list[Role]:
    if not codes:
        raise bad_request("roles_required", "Choose at least one role.", {"roles": "Choose at least one role."})
    roles = _resolve_roles(db, codes, None)
    if any(_is_admin_role(r) for r in roles):
        raise AppError(403, "cannot_grant_role", "Only the System Admin can give the System Admin role or roles that manage users.",
                       {"roles": "Only the System Admin can give this role."})
    return roles


def record_hr_roles(db: Session, target: User, before: list[str], actor: User, meta: RequestMeta | None) -> None:
    """Audit entry the System Admin's access review reads (roles set by HR, not by the System Admin)."""
    audit.record(db, "user.roles.set_by_hr", actor_id=actor.id, meta=meta, entity_type="user", entity_id=target.id,
                 details={"employee_id": target.username, "before": before, "after": target.role_codes})


def set_roles_in_onboarding(db: Session, emp: Employee, codes: list[str], actor: User, meta: RequestMeta) -> User:
    """HR changes a new hire's roles. Only until onboarding is complete; after that, only the System Admin can."""
    target = emp.user
    if target is None:
        raise not_found("This person has no login.")
    if emp.onboarding_status in (OnboardingStatus.active, OnboardingStatus.cancelled):
        raise conflict("onboarding_complete", "This person's onboarding is closed. Only the System Admin can change their roles now.")
    _ensure_not_self(actor, target, "change roles on")
    roles = resolve_hr_roles(db, codes)
    before = target.role_codes
    if before == sorted(r.code for r in roles):
        return target
    target.roles = roles
    target.token_version += 1
    record_hr_roles(db, target, before, actor, meta)
    db.commit()
    return target


def _invite_email(db: Session, user: User, temp_password: str) -> OutgoingEmail:
    s = get_settings()
    return queue_email(
        db,
        to=user.employee.personal_email,
        template="invite",
        context={
            "full_name": user.employee.full_name,
            "employee_code": user.username,
            "temp_password": temp_password,
            "login_url": f"{s.frontend_url}/login",
            "expires_hours": s.temp_password_hours,
        },
        related_user_id=user.id,
    )


def _issue_temp_password(user: User) -> str:
    s = get_settings()
    temp = generate_temporary_password()
    user.password_hash = hash_password(temp)
    user.must_change_password = True
    user.temp_password_expires_at = _now() + timedelta(hours=s.temp_password_hours)
    user.failed_login_count = 0
    user.locked_until = None
    user.token_version += 1
    return temp


def create_user(
    db: Session,
    data: UserCreateIn,
    actor: User | None,
    meta: RequestMeta | None,
    *,
    send_invite: bool = True,
    employee_fields: dict | None = None,
) -> tuple[User, OutgoingEmail | None, str]:
    """Create an employee record and its login together, so neither can exist without the other."""
    email = data.personal_email.lower()
    duplicate = db.scalar(
        select(Employee).where(func.lower(Employee.personal_email) == email,
                               Employee.employment_status == EmploymentStatus.active)
    )
    if duplicate is not None:
        raise conflict("email_in_use", "An active employee already uses this email.",
                       {"personal_email": f"Already used by {duplicate.employee_code}."})
    roles = _resolve_roles(db, data.roles, actor)
    code = next_employee_code(db)
    fields = {"onboarding_status": OnboardingStatus.active, "employment_status": EmploymentStatus.active, **(employee_fields or {})}
    employee = Employee(employee_code=code, full_name=data.full_name, personal_email=email, mobile=data.mobile, **fields)
    db.add(employee)
    db.flush()
    user = User(employee_id=employee.id, username=code, password_hash="!", token_version=0, roles=roles)
    user.employee = employee
    db.add(user)
    temp = _issue_temp_password(user)
    db.flush()
    outgoing = _invite_email(db, user, temp) if send_invite else None
    audit.record(db, "user.created", actor_id=actor.id if actor else None, meta=meta, entity_type="user", entity_id=user.id,
                 details={"employee_id": code, "roles": sorted(data.roles)})
    db.commit()
    return user, outgoing, temp


def get_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise not_found("User not found.")
    return user


def _ensure_not_self(actor: User, target: User, what: str) -> None:
    if actor.id == target.id:
        raise forbidden("self_change_not_allowed", f"You can't {what} your own account.")


def _active_super_admins(db: Session) -> int:
    return db.scalar(
        select(func.count(User.id)).join(User.roles).where(Role.code == "super_admin", User.is_active.is_(True))
    ) or 0


def set_roles(db: Session, target: User, codes: list[str], actor: User, meta: RequestMeta) -> User:
    _ensure_not_self(actor, target, "change roles on")
    roles = _resolve_roles(db, codes, actor)
    before = target.role_codes
    after = sorted(r.code for r in roles)
    changed = {r.code: r for r in [*target.roles, *roles]}
    touches_admin = any(_is_admin_role(changed[c]) for c in set(before) ^ set(after))
    if touches_admin and not (set(actor.role_codes) & PRIVILEGED_ROLES):
        raise forbidden("cannot_grant_role", "Only a System Admin can give or take away administration roles.")
    if "super_admin" in before and "super_admin" not in after and target.is_active and _active_super_admins(db) <= 1:
        raise conflict("last_super_admin", "There must be at least one active System Admin.")
    target.roles = roles
    target.token_version += 1  # new permissions take effect on the next request
    audit.record(db, "user.roles.changed", actor_id=actor.id, meta=meta, entity_type="user", entity_id=target.id,
                 details={"employee_id": target.username, "before": before, "after": after})
    db.commit()
    return target


def set_active(db: Session, target: User, active: bool, actor: User, meta: RequestMeta) -> User:
    _ensure_not_self(actor, target, "deactivate" if not active else "reactivate")
    if target.is_active == active:
        return target
    if not active and "super_admin" in target.role_codes and _active_super_admins(db) <= 1:
        raise conflict("last_super_admin", "There must be at least one active System Admin.")
    target.is_active = active
    target.token_version += 1
    if not active:
        revoke_all_refresh_tokens(db, target.id)
    audit.record(db, "user.activated" if active else "user.deactivated", actor_id=actor.id, meta=meta,
                 entity_type="user", entity_id=target.id, details={"employee_id": target.username})
    db.commit()
    return target


def resend_invite(db: Session, target: User, actor: User, meta: RequestMeta) -> OutgoingEmail:
    if not target.must_change_password:
        raise conflict("already_activated", "This person has already set their own password. They can use 'Forgot password'.")
    if not target.is_active:
        raise conflict("inactive_user", "Reactivate the account before sending a new invite.")
    temp = _issue_temp_password(target)  # the old temporary password stops working
    revoke_all_refresh_tokens(db, target.id)
    outgoing = _invite_email(db, target, temp)
    audit.record(db, "user.invite.resent", actor_id=actor.id, meta=meta, entity_type="user", entity_id=target.id,
                 details={"employee_id": target.username})
    db.commit()
    return outgoing


def unlock(db: Session, target: User, actor: User, meta: RequestMeta) -> User:
    target.failed_login_count = 0
    target.locked_until = None
    audit.record(db, "user.unlocked", actor_id=actor.id, meta=meta, entity_type="user", entity_id=target.id,
                 details={"employee_id": target.username})
    db.commit()
    return target


def list_users(db: Session, *, q: str | None, role: str | None, status: str | None, page: int, page_size: int
               ) -> tuple[list[User], int]:
    stmt = select(User).join(User.employee)
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(Employee.full_name).like(like), func.lower(User.username).like(like),
                              func.lower(Employee.personal_email).like(like)))
    if role:
        stmt = stmt.where(User.roles.any(Role.code == role))
    if status == "active":
        stmt = stmt.where(User.is_active.is_(True))
    elif status == "inactive":
        stmt = stmt.where(User.is_active.is_(False))
    elif status == "pending":
        stmt = stmt.where(User.must_change_password.is_(True), User.is_active.is_(True))
    elif status == "locked":
        stmt = stmt.where(User.locked_until > _now(), User.is_active.is_(True))
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.scalars(stmt.order_by(User.username).offset((page - 1) * page_size).limit(page_size)).unique().all()
    return list(rows), total


def to_out(db: Session, user: User) -> UserOut:
    last_invite = db.scalar(
        select(EmailLog.status)
        .where(EmailLog.related_user_id == user.id, EmailLog.template == "invite")
        .order_by(EmailLog.created_at.desc())
        .limit(1)
    )
    now = _now()
    return UserOut(
        id=str(user.id),
        employee_id=user.username,
        full_name=user.employee.full_name,
        personal_email=user.employee.personal_email,
        mobile=user.employee.mobile,
        roles=user.role_codes,
        is_active=user.is_active,
        is_locked=bool(user.locked_until and user.locked_until > now),
        must_change_password=user.must_change_password,
        temp_password_expires_at=user.temp_password_expires_at if user.must_change_password else None,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        last_invite_status=last_invite,
    )
