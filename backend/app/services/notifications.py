"""In-app notifications: creating, listing, counting, marking read and pruning old rows.

Every query filters on the caller's user_id. Notifications are added inside the caller's
transaction so a rolled-back action never leaves a notification behind.
"""

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.models import Employee, EmploymentStatus, Notification, User
from app.schemas.notifications import NotificationOut

RETENTION_DAYS = 90


def _now() -> datetime:
    return datetime.now(timezone.utc)


def short_date(d: date) -> str:
    return f"{d.day} {d.strftime('%b')}"


def short_date_range(start: date, end: date) -> str:
    if start == end:
        return short_date(start)
    if start.year == end.year and start.month == end.month:
        return f"{start.day}\u2013{end.day} {end.strftime('%b')}"
    return f"{short_date(start)}\u2013{short_date(end)}"


def _entity_parts(entity: tuple[str, object] | None) -> tuple[str | None, str | None]:
    if not entity:
        return None, None
    etype, eid = entity
    return (etype[:50] if etype else None), (str(eid)[:64] if eid is not None else None)


def notify(
    db: Session,
    user_id: uuid.UUID | None,
    kind: str,
    area: str,
    text: str,
    link: str | None = None,
    entity: tuple[str, object] | None = None,
    *,
    actor_id: uuid.UUID | None = None,
) -> Notification | None:
    """Queue one in-app notification in the current database transaction (does not commit).

    Skips when the target has no login (user_id is None) or when the target is the actor.
    """
    if user_id is None or (actor_id is not None and user_id == actor_id):
        return None
    entity_type, entity_id = _entity_parts(entity)
    row = Notification(
        user_id=user_id,
        kind=kind[:40],
        area=area[:20],
        text=text[:300],
        link=link[:300] if link else None,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    db.add(row)
    return row


def notify_many(
    db: Session,
    user_ids: list[uuid.UUID | None],
    kind: str,
    area: str,
    text: str,
    link: str | None = None,
    entity: tuple[str, object] | None = None,
    *,
    actor_id: uuid.UUID | None = None,
) -> int:
    """Create one notification per unique user in a single SQL INSERT (same transaction)."""
    seen: set[uuid.UUID] = set()
    rows: list[dict] = []
    entity_type, entity_id = _entity_parts(entity)
    now = _now()
    for uid in user_ids:
        if uid is None or uid == actor_id or uid in seen:
            continue
        seen.add(uid)
        rows.append(
            {
                "id": uuid.uuid4(),
                "user_id": uid,
                "kind": kind[:40],
                "area": area[:20],
                "text": text[:300],
                "link": link[:300] if link else None,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "created_at": now,
                "read_at": None,
            }
        )
    if not rows:
        return 0
    db.execute(insert(Notification), rows)
    return len(rows)


def active_user_id(emp: Employee | None) -> uuid.UUID | None:
    """Return the employee's user_id if they have an active login, else None."""
    if emp is None or emp.user is None or not emp.user.is_active:
        return None
    return emp.user.id


def users_with_permission(db: Session, permission: str, *, exclude_employee_id: uuid.UUID | None = None) -> list[User]:
    """Active users holding a permission (used for HR notifications like onboarding/resignation submitted)."""
    users = db.scalars(select(User).where(User.is_active.is_(True))).unique().all()
    out: list[User] = []
    for u in users:
        if not u.employee or u.employee.employment_status != EmploymentStatus.active:
            continue
        if exclude_employee_id is not None and u.employee_id == exclude_employee_id:
            continue
        if permission in u.permission_codes:
            out.append(u)
    return out


def list_for_user(
    db: Session,
    user: User,
    *,
    unread: bool = False,
    before: datetime | None = None,
    limit: int = 20,
) -> list[NotificationOut]:
    capped = max(1, min(limit, 100))
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread:
        stmt = stmt.where(Notification.read_at.is_(None))
    if before is not None:
        stmt = stmt.where(Notification.created_at < before)
    rows = db.scalars(stmt.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(capped)).all()
    return [NotificationOut.model_validate(r) for r in rows]


def unread_count(db: Session, user: User) -> int:
    return (
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user.id,
                Notification.read_at.is_(None),
            )
        )
        or 0
    )


def mark_read(db: Session, user: User, notification_id: uuid.UUID) -> NotificationOut:
    row = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user.id,
        )
    )
    if row is None:
        raise not_found("Notification not found.")
    if row.read_at is None:
        row.read_at = _now()
        db.commit()
        db.refresh(row)
    return NotificationOut.model_validate(row)


def mark_all_read(db: Session, user: User) -> int:
    res = db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=_now())
    )
    db.commit()
    return int(res.rowcount or 0)


def prune_old(db: Session, days: int = RETENTION_DAYS) -> int:
    """Delete notifications older than `days` days (called by the hourly background job)."""
    cutoff = _now() - timedelta(days=days)
    res = db.execute(delete(Notification).where(Notification.created_at < cutoff))
    db.commit()
    return int(res.rowcount or 0)
