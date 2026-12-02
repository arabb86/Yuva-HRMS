import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.core.db import get_db
from app.core.deps import require
from app.core.errors import bad_request
from app.core.permissions import PERMISSIONS
from app.models import AuditLog, EmailLog, Employee, User
from app.schemas.admin import (
    AccessReviewOut,
    AdminSummaryOut,
    ApproverIn,
    ApproverOut,
    AuditOut,
    Page,
    PermissionOut,
    RoleIn,
    RoleOut,
    UserCreateIn,
    UserOut,
    UserRolesIn,
)
from app.services import access_review, approvals
from app.services import roles as role_service
from app.services import users as user_service
from app.services.audit import RequestMeta
from app.services.email import deliver

router = APIRouter(tags=["admin"])


@router.get("/users", response_model=Page[UserOut])
def list_users(
    q: str | None = Query(default=None, max_length=100),
    role: str | None = None,
    status_filter: str | None = Query(default=None, alias="status", pattern="^(active|inactive|pending|locked)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: User = Depends(require("users.read")),
    db: Session = Depends(get_db),
):
    rows, total = user_service.list_users(db, q=q, role=role, status=status_filter, page=page, page_size=page_size)
    return Page(items=[user_service.to_out(db, u) for u in rows], total=total, page=page, page_size=page_size)


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    body: UserCreateIn,
    request: Request,
    background: BackgroundTasks,
    actor: User = Depends(require("users.write")),
    db: Session = Depends(get_db),
):
    if "employee" in body.roles:
        raise bad_request(
            "employee_role_not_allowed",
            "The Employee role cannot be assigned when creating a user from System Admin. Please add employees through HR onboarding.",
            {"roles": "The Employee role cannot be assigned here."},
        )
    user, outgoing, _ = user_service.create_user(db, body, actor, RequestMeta.from_request(request))
    if outgoing is not None:
        background.add_task(deliver, outgoing)
    return user_service.to_out(db, user)


@router.get("/users/{user_id}", response_model=UserOut)
def get_user(user_id: uuid.UUID, _: User = Depends(require("users.read")), db: Session = Depends(get_db)):
    return user_service.to_out(db, user_service.get_user(db, user_id))


@router.put("/users/{user_id}/roles", response_model=UserOut)
def set_roles(
    user_id: uuid.UUID,
    body: UserRolesIn,
    request: Request,
    actor: User = Depends(require("users.write")),
    db: Session = Depends(get_db),
):
    target = user_service.get_user(db, user_id)
    user_service.set_roles(db, target, body.roles, actor, RequestMeta.from_request(request))
    return user_service.to_out(db, target)


@router.post("/users/{user_id}/deactivate", response_model=UserOut)
def deactivate(user_id: uuid.UUID, request: Request, actor: User = Depends(require("users.write")),
               db: Session = Depends(get_db)):
    target = user_service.get_user(db, user_id)
    user_service.set_active(db, target, False, actor, RequestMeta.from_request(request))
    return user_service.to_out(db, target)


@router.post("/users/{user_id}/activate", response_model=UserOut)
def activate(user_id: uuid.UUID, request: Request, actor: User = Depends(require("users.write")),
             db: Session = Depends(get_db)):
    target = user_service.get_user(db, user_id)
    user_service.set_active(db, target, True, actor, RequestMeta.from_request(request))
    return user_service.to_out(db, target)


@router.post("/users/{user_id}/resend-invite", response_model=UserOut)
def resend_invite(user_id: uuid.UUID, request: Request, background: BackgroundTasks,
                  actor: User = Depends(require("users.write")), db: Session = Depends(get_db)):
    target = user_service.get_user(db, user_id)
    outgoing = user_service.resend_invite(db, target, actor, RequestMeta.from_request(request))
    background.add_task(deliver, outgoing)
    return user_service.to_out(db, target)


@router.post("/users/{user_id}/unlock", response_model=UserOut)
def unlock(user_id: uuid.UUID, request: Request, actor: User = Depends(require("users.write")),
           db: Session = Depends(get_db)):
    target = user_service.get_user(db, user_id)
    user_service.unlock(db, target, actor, RequestMeta.from_request(request))
    return user_service.to_out(db, target)


@router.get("/admin/summary", response_model=AdminSummaryOut)
def admin_summary(_: User = Depends(require("users.read")), db: Session = Depends(get_db)):
    """Counts for the admin Home: what needs attention right now."""
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=24)
    active = User.is_active.is_(True)
    latest_invite = (
        select(EmailLog.related_user_id, func.max(EmailLog.created_at).label("at"))
        .where(EmailLog.template == "invite")
        .group_by(EmailLog.related_user_id)
        .subquery()
    )
    failed_invites = db.scalar(
        select(func.count())
        .select_from(EmailLog)
        .join(latest_invite, (EmailLog.related_user_id == latest_invite.c.related_user_id)
              & (EmailLog.created_at == latest_invite.c.at))
        .join(User, User.id == EmailLog.related_user_id)
        .where(EmailLog.status == "failed", User.must_change_password.is_(True), active)
    ) or 0
    count = lambda *where: db.scalar(select(func.count(User.id)).where(*where)) or 0  # noqa: E731
    audit_count = lambda action: db.scalar(  # noqa: E731
        select(func.count(AuditLog.id)).where(AuditLog.action == action, AuditLog.occurred_at >= since)
    ) or 0
    return AdminSummaryOut(
        total_users=count(),
        active_users=count(active, User.must_change_password.is_(False)),
        pending_invites=count(active, User.must_change_password.is_(True)),
        locked_accounts=count(active, User.locked_until > now),
        deactivated_users=count(User.is_active.is_(False)),
        failed_invite_emails=failed_invites,
        sign_ins_24h=audit_count("auth.login.success"),
        failed_sign_ins_24h=audit_count("auth.login.failed"),
    )


@router.get("/admin/access-review", response_model=AccessReviewOut)
def get_access_review(_: User = Depends(require("users.read")), db: Session = Depends(get_db)):
    """Who can get in, and with what powers. Access data only (18 Nov 2026)."""
    return access_review.review(db)


@router.post("/admin/access-review/hr-grants/{user_id}/reviewed", response_model=AccessReviewOut)
def review_hr_grant(user_id: uuid.UUID, request: Request, actor: User = Depends(require("users.write")),
                    db: Session = Depends(get_db)):
    """The System Admin has looked at roles HR gave this person; it leaves Needs your attention."""
    target = user_service.get_user(db, user_id)
    access_review.mark_hr_grant_reviewed(db, target, actor, RequestMeta.from_request(request))
    return access_review.review(db)


@router.get("/roles", response_model=list[RoleOut])
def list_roles(_: User = Depends(require("roles.read")), db: Session = Depends(get_db)):
    return role_service.list_roles(db)


@router.get("/permissions", response_model=list[PermissionOut])
def list_permissions(_: User = Depends(require("roles.read"))):
    return [PermissionOut(code=c, description=d) for c, d in PERMISSIONS.items()]


@router.post("/roles", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
def create_role(body: RoleIn, request: Request, actor: User = Depends(require("roles.write")), db: Session = Depends(get_db)):
    role = role_service.create(db, body, actor, RequestMeta.from_request(request))
    return next(r for r in role_service.list_roles(db) if r.code == role.code)


@router.put("/roles/{code}", response_model=RoleOut)
def update_role(code: str, body: RoleIn, request: Request, actor: User = Depends(require("roles.write")),
                db: Session = Depends(get_db)):
    role = role_service.update(db, role_service.get(db, code), body, actor, RequestMeta.from_request(request))
    return next(r for r in role_service.list_roles(db) if r.code == role.code)


@router.delete("/roles/{code}", status_code=status.HTTP_204_NO_CONTENT)
def delete_role(code: str, request: Request, actor: User = Depends(require("roles.write")), db: Session = Depends(get_db)):
    role_service.delete(db, role_service.get(db, code), actor, RequestMeta.from_request(request))


@router.get("/admin/approvals/hr-requests", response_model=ApproverOut)
def get_approver(_: User = Depends(require("roles.read")), db: Session = Depends(get_db)):
    return approvals.approver_out(db)


@router.put("/admin/approvals/hr-requests", response_model=ApproverOut)
def set_approver(body: ApproverIn, request: Request, actor: User = Depends(require("roles.write")), db: Session = Depends(get_db)):
    approvals.set_approver(db, body.user_id, actor, RequestMeta.from_request(request))
    return approvals.approver_out(db)


@router.get("/audit-logs", response_model=Page[AuditOut])
def audit_logs(
    action: str | None = Query(default=None, max_length=80),
    actor: str | None = Query(default=None, max_length=20, description="Employee ID of the actor"),
    date_from: datetime | None = Query(default=None, alias="from"),
    date_to: datetime | None = Query(default=None, alias="to"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    viewer: User = Depends(require("audit.read")),
    db: Session = Depends(get_db),
):
    see_pay = "payroll.read" in viewer.permission_codes
    actor_user = aliased(User)
    actor_emp = aliased(Employee)
    stmt = (
        select(AuditLog, actor_user.username, actor_emp.full_name)
        .outerjoin(actor_user, actor_user.id == AuditLog.actor_user_id)
        .outerjoin(actor_emp, actor_emp.id == actor_user.employee_id)
    )
    if action:
        stmt = stmt.where(AuditLog.action.startswith(action))
    if actor:
        stmt = stmt.where(actor_user.username == actor.strip().upper())
    if date_from:
        stmt = stmt.where(AuditLog.occurred_at >= date_from)
    if date_to:
        stmt = stmt.where(AuditLog.occurred_at < date_to)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    items = [
        AuditOut(id=a.id, occurred_at=a.occurred_at, actor_employee_id=code, actor_name=name, action=a.action,
                 entity_type=a.entity_type, entity_id=a.entity_id, ip=a.ip,
                 details=a.details if see_pay or not a.action.startswith("payroll.") else _without_pay(a.details))
        for a, code, name in rows
    ]
    return Page(items=items, total=total, page=page, page_size=page_size)


def _without_pay(details: dict | None) -> dict | None:
    """Payroll entries for someone who can't see pay: who and when, never amounts."""
    if not details:
        return details
    keep = {"employee_id", "month", "effective_from", "name", "code", "version"}
    out = {k: v for k, v in details.items() if k in keep}
    out["amounts"] = "hidden"
    return out
