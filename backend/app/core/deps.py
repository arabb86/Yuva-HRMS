"""Authentication and authorization dependencies.

Every protected endpoint declares what it needs, for example:

    user: User = Depends(require("users.write"))

The check happens on the server for every request; the frontend only uses
the same permission list to decide what to show.
"""

import uuid
from collections.abc import Callable
from datetime import datetime, timezone

import jwt
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import forbidden, unauthorized
from app.core.permissions import APPROVE_HR
from app.core.security import decode_access_token
from app.models import EmploymentStatus, OnboardingStatus, User


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise unauthorized()
    return token


def _load_user(request: Request, db: Session) -> tuple[User, dict]:
    try:
        payload = decode_access_token(_bearer(request))
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise unauthorized("invalid_token", "Your session has expired. Please sign in again.") from None
    user = db.get(User, user_id)
    if user is not None:
        from app.services.offboarding import close_overdue_exit

        close_overdue_exit(db, user)  # a leaver whose last day has passed is switched off now, not at the next hourly run
    if (
        user is None
        or not user.is_active
        or user.employee.employment_status != EmploymentStatus.active
        or payload.get("tv") != user.token_version
    ):
        raise unauthorized("invalid_token", "Your session has expired. Please sign in again.")
    from app.services.approvals import is_hr_request_approver

    if is_hr_request_approver(db, user):
        user._derived_permissions = {APPROVE_HR}
    return user, payload


def current_user_allowing_password_change(request: Request, db: Session = Depends(get_db)) -> User:
    """For the few endpoints usable before the first password change (/me, change-password, logout)."""
    user, _ = _load_user(request, db)
    return user


def current_user_onboarding(request: Request, db: Session = Depends(get_db)) -> User:
    """Signed in with their own password, whether or not onboarding is finished. Only onboarding endpoints use this."""
    user, _ = _load_user(request, db)
    if user.must_change_password:
        raise forbidden("password_change_required", "Please set a new password first.")
    return user


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = current_user_onboarding(request, db)
    if user.employee.onboarding_status != OnboardingStatus.active:
        raise forbidden("onboarding_incomplete", "Finish your onboarding first.")
    return user


def require(*permissions: str) -> Callable[..., User]:
    """Require ALL of the listed permissions."""

    def dependency(user: User = Depends(current_user)) -> User:
        missing = set(permissions) - user.permission_codes
        if missing:
            raise forbidden()
        return user

    return dependency


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def require_any(*permissions: str) -> Callable[..., User]:
    """Require at least ONE of the listed permissions."""

    def dependency(user: User = Depends(current_user)) -> User:
        if not set(permissions) & user.permission_codes:
            raise forbidden()
        return user

    return dependency
