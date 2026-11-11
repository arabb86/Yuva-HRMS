"""Roles. The three built-in roles are fixed; the System Admin can add custom ones (CEO, CFO, ...)
with any set of permissions, change them and delete them while nobody holds them."""

import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict, not_found
from app.core.permissions import BUILT_IN, PERMISSIONS
from app.models import Permission, Role, User, user_roles
from app.schemas.admin import RoleIn, RoleOut
from app.services import audit
from app.services.audit import RequestMeta


def _counts(db: Session) -> dict:
    rows = db.execute(
        select(user_roles.c.role_id, func.count())
        .join(User, User.id == user_roles.c.user_id)
        .where(User.is_active.is_(True))
        .group_by(user_roles.c.role_id)
    ).all()
    return dict(rows)


def to_out(r: Role, counts: dict) -> RoleOut:
    return RoleOut(code=r.code, name=r.name, description=r.description, permissions=sorted(p.code for p in r.permissions),
                   built_in=r.code in BUILT_IN, user_count=counts.get(r.id, 0))


def list_roles(db: Session) -> list[RoleOut]:
    counts = _counts(db)
    roles = db.scalars(select(Role)).all()
    order = {c: i for i, c in enumerate(["super_admin", "hr_admin", "employee"])}
    roles = sorted(roles, key=lambda r: (order.get(r.code, 99), r.name.lower()))
    return [to_out(r, counts) for r in roles]


def get(db: Session, code: str) -> Role:
    r = db.scalar(select(Role).where(Role.code == code))
    if r is None:
        raise not_found("Role not found.")
    return r


def _perms(db: Session, codes: list[str]) -> list[Permission]:
    unknown = sorted(set(codes) - set(PERMISSIONS))
    if unknown:
        raise bad_request("unknown_permission", "Unknown permission.", {"permissions": f"Unknown: {', '.join(unknown)}"})
    if not codes:
        raise bad_request("no_permissions", "Choose at least one thing this role can do.", {"permissions": "Choose at least one."})
    return list(db.scalars(select(Permission).where(Permission.code.in_(set(codes)))).all())


def _check_name(db: Session, name: str, exclude: Role | None = None) -> None:
    stmt = select(Role.id).where(func.lower(Role.name) == name.lower())
    if exclude is not None:
        stmt = stmt.where(Role.id != exclude.id)
    if db.scalar(stmt) is not None:
        raise conflict("duplicate", "A role with this name already exists.", {"name": "Use a different name."})


def _code_for(db: Session, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40] or "role"
    if base in BUILT_IN:
        base = f"custom_{base}"
    code, n = base, 2
    while db.scalar(select(Role.id).where(Role.code == code)) is not None:
        code, n = f"{base}_{n}", n + 1
    return code


def create(db: Session, data: RoleIn, actor: User, meta: RequestMeta) -> Role:
    _check_name(db, data.name)
    role = Role(code=_code_for(db, data.name), name=data.name, description=data.description or "")
    role.permissions = _perms(db, data.permissions)
    db.add(role)
    db.flush()
    audit.record(db, "role.created", actor_id=actor.id, meta=meta, entity_type="role", entity_id=role.code,
                 details={"name": role.name, "permissions": sorted(data.permissions)})
    db.commit()
    return role


def update(db: Session, role: Role, data: RoleIn, actor: User, meta: RequestMeta) -> Role:
    if role.code in BUILT_IN:
        raise conflict("built_in", "Built-in roles can’t be changed.")
    _check_name(db, data.name, role)
    before = sorted(p.code for p in role.permissions)
    role.name = data.name
    role.description = data.description or ""
    role.permissions = _perms(db, data.permissions)
    for u in db.scalars(select(User).where(User.roles.any(Role.id == role.id))).all():
        u.token_version += 1  # make everyone holding it pick up the change
    audit.record(db, "role.updated", actor_id=actor.id, meta=meta, entity_type="role", entity_id=role.code,
                 details={"name": role.name, "before": before, "after": sorted(data.permissions)})
    db.commit()
    return role


def delete(db: Session, role: Role, actor: User, meta: RequestMeta) -> None:
    if role.code in BUILT_IN:
        raise conflict("built_in", "Built-in roles can’t be deleted.")
    holders = db.scalar(select(func.count()).select_from(user_roles).where(user_roles.c.role_id == role.id))
    if holders:
        raise conflict("in_use", f"{holders} {'person has' if holders == 1 else 'people have'} this role. Take it off them first.")
    audit.record(db, "role.deleted", actor_id=actor.id, meta=meta, entity_type="role", entity_id=role.code, details={"name": role.name})
    db.delete(role)
    db.commit()
