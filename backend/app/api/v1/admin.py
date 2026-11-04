import uuid
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.core.db import get_db
from app.core.deps import require
from app.models import AuditLog, Employee, Role, User
from app.schemas.admin import AuditOut, Page, RoleOut, UserCreateIn, UserOut, UserRolesIn
from app.services import users as user_service
from app.services.audit import RequestMeta
from app.services.email import deliver

router = APIRouter(tags=["admin"])


@router.get("/users", response_model=Page[UserOut])
def list_users(
    q: str | None = Query(default=None, max_length=100),
    role: str | None = None,
    status_filter: str | None = Query(default=None, alias="status", pattern="^(active|inactive|pending)$"),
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


@router.get("/roles", response_model=list[RoleOut])
def list_roles(_: User = Depends(require("roles.read")), db: Session = Depends(get_db)):
    roles = db.scalars(select(Role).order_by(Role.name)).all()
    return [RoleOut(code=r.code, name=r.name, description=r.description,
                    permissions=sorted(p.code for p in r.permissions)) for r in roles]


@router.get("/audit-logs", response_model=Page[AuditOut])
def audit_logs(
    action: str | None = Query(default=None, max_length=80),
    actor: str | None = Query(default=None, max_length=20, description="Employee ID of the actor"),
    date_from: datetime | None = Query(default=None, alias="from"),
    date_to: datetime | None = Query(default=None, alias="to"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _: User = Depends(require("audit.read")),
    db: Session = Depends(get_db),
):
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
                 entity_type=a.entity_type, entity_id=a.entity_id, ip=a.ip, details=a.details)
        for a, code, name in rows
    ]
    return Page(items=items, total=total, page=page, page_size=page_size)
