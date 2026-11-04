import uuid
from dataclasses import dataclass

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog

_SECRET_KEYS = {"password", "new_password", "current_password", "token", "access_token", "refresh_token", "temp_password"}


@dataclass(frozen=True)
class RequestMeta:
    ip: str | None
    user_agent: str | None

    @classmethod
    def from_request(cls, request: Request) -> "RequestMeta":
        # Direct peer address. Forwarded headers are only trusted once a known
        # reverse proxy is configured (needed for attendance in Phase 5).
        ip = request.client.host if request.client else None
        ua = (request.headers.get("user-agent") or "")[:300] or None
        return cls(ip=ip, user_agent=ua)


def record(
    db: Session,
    action: str,
    *,
    actor_id: uuid.UUID | None,
    meta: RequestMeta | None = None,
    entity_type: str | None = None,
    entity_id: str | uuid.UUID | None = None,
    details: dict | None = None,
) -> None:
    """Add an audit entry to the current transaction (committed with the change it describes)."""
    clean = {k: v for k, v in (details or {}).items() if k not in _SECRET_KEYS}
    db.add(
        AuditLog(
            actor_user_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            ip=meta.ip if meta else None,
            user_agent=meta.user_agent if meta else None,
            details=clean,
        )
    )
