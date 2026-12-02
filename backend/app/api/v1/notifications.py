import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import current_user_onboarding
from app.models import User
from app.schemas.notifications import MarkAllReadOut, NotificationOut, UnreadCountOut
from app.services import notifications as service

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    unread: bool = False,
    before: datetime | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(current_user_onboarding),
    db: Session = Depends(get_db),
):
    return service.list_for_user(db, user, unread=unread, before=before, limit=limit)


@router.get("/unread-count", response_model=UnreadCountOut)
def get_unread_count(
    user: User = Depends(current_user_onboarding),
    db: Session = Depends(get_db),
):
    return UnreadCountOut(count=service.unread_count(db, user))


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(
    notification_id: uuid.UUID,
    user: User = Depends(current_user_onboarding),
    db: Session = Depends(get_db),
):
    return service.mark_read(db, user, notification_id)


@router.post("/read-all", response_model=MarkAllReadOut)
def mark_all_read(
    user: User = Depends(current_user_onboarding),
    db: Session = Depends(get_db),
):
    return MarkAllReadOut(updated=service.mark_all_read(db, user))
