import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, bad_request, unauthorized
from app.core.security import (
    create_access_token,
    hash_password,
    new_opaque_token,
    password_policy_errors,
    sha256,
    verify_password,
)
from app.models import AuditLog, EmploymentStatus, OnboardingStatus, PasswordResetToken, RefreshToken, User
from app.services import audit
from app.services.audit import RequestMeta
from app.services.email import OutgoingEmail, queue_email

# A rotated refresh token presented again within this window is treated as a
# harmless race between two browser tabs rather than theft.
REUSE_GRACE = timedelta(seconds=10)

INVALID_CREDENTIALS = AppError(
    status.HTTP_401_UNAUTHORIZED, "invalid_credentials", "The Employee ID or password is incorrect."
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class IssuedTokens:
    access_token: str
    refresh_token: str
    expires_in: int
    must_change_password: bool


def _issue(db: Session, user: User, meta: RequestMeta, family_id: uuid.UUID | None = None) -> tuple[IssuedTokens, RefreshToken]:
    s = get_settings()
    raw, hashed = new_opaque_token()
    now = _now()
    rt = RefreshToken(
        id=uuid.uuid4(),
        user_id=user.id,
        family_id=family_id or uuid.uuid4(),
        token_hash=hashed,
        created_at=now,
        expires_at=now + timedelta(days=s.refresh_token_days),
        ip=meta.ip,
        user_agent=meta.user_agent,
    )
    db.add(rt)
    access = create_access_token(user.id, user.token_version, user.must_change_password)
    return IssuedTokens(access, raw, s.access_token_minutes * 60, user.must_change_password), rt


def revoke_all_refresh_tokens(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


def _user_can_sign_in(user: User) -> bool:
    return user.is_active and user.employee.employment_status == EmploymentStatus.active


# ---------------------------------------------------------------- limits per network address (25 Nov 2026)
# Counted from the audit log, which already records every attempt with its address. Without these, one person could
# lock out every account (Employee IDs run in order) or try a few common passwords on all of them.

LOGIN_FAILURES = ("auth.login.failed", "auth.login.blocked")
RESET_REQUESTS = ("auth.password.reset_requested", "auth.password.reset_unknown")


def _from_address(db: Session, actions: tuple[str, ...], ip: str | None, since: datetime) -> int:
    if not ip:
        return 0
    return db.scalar(select(func.count()).select_from(AuditLog)
                     .where(AuditLog.action.in_(actions), AuditLog.ip == ip, AuditLog.occurred_at > since)) or 0


def _too_many_from_address() -> AppError:
    s = get_settings()
    return AppError(status.HTTP_429_TOO_MANY_REQUESTS, "too_many_attempts",
                    f"Too many attempts from your network. Try again in {s.address_window_minutes} minutes.")


def _unknown_id_failures(db: Session, employee_id: str, since: datetime) -> int:
    """Failed sign-ins for an Employee ID that doesn't exist, so it can 'lock' like a real one (same answers for both)."""
    return db.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.action == "auth.login.failed", AuditLog.occurred_at > since,
        AuditLog.details["employee_id"].astext == employee_id, AuditLog.details["reason"].astext == "unknown_id")) or 0


def login(db: Session, employee_id: str, password: str, meta: RequestMeta) -> IssuedTokens:
    s = get_settings()
    now = _now()
    if _from_address(db, LOGIN_FAILURES, meta.ip, now - timedelta(minutes=s.address_window_minutes)) \
            >= s.login_max_failures_per_address:
        audit.record(db, "auth.login.throttled", actor_id=None, meta=meta, details={"employee_id": employee_id})
        db.commit()
        raise _too_many_from_address()
    user = db.scalar(select(User).where(User.username == employee_id).with_for_update(of=User))

    if user is None:
        verify_password(password, None)  # same work as a real check
        earlier = _unknown_id_failures(db, employee_id, now - timedelta(minutes=s.lockout_minutes))
        audit.record(db, "auth.login.failed", actor_id=None, meta=meta,
                     details={"employee_id": employee_id, "reason": "unknown_id"})
        db.commit()
        # A real account locks on its 5th wrong password; answer the same way for an ID that doesn't exist.
        raise _locked_error() if earlier + 1 >= s.login_max_attempts else INVALID_CREDENTIALS

    if user.locked_until and user.locked_until > now:
        audit.record(db, "auth.login.blocked", actor_id=user.id, meta=meta, entity_type="user", entity_id=user.id,
                     details={"reason": "locked"})
        db.commit()
        raise _locked_error()

    if not verify_password(password, user.password_hash):
        user.failed_login_count += 1
        just_locked = user.failed_login_count >= s.login_max_attempts
        if just_locked:
            user.locked_until = now + timedelta(minutes=s.lockout_minutes)
            user.failed_login_count = 0
        audit.record(db, "auth.login.failed", actor_id=user.id, meta=meta, entity_type="user", entity_id=user.id,
                     details={"reason": "wrong_password"})
        if just_locked:
            audit.record(db, "auth.account.locked", actor_id=user.id, meta=meta, entity_type="user", entity_id=user.id,
                         details={"minutes": s.lockout_minutes})
        db.commit()
        raise _locked_error() if just_locked else INVALID_CREDENTIALS

    from app.services.offboarding import close_overdue_exit  # here: offboarding imports this module

    close_overdue_exit(db, user)  # last working day has passed: finish the exit now, then refuse below
    if not _user_can_sign_in(user):
        audit.record(db, "auth.login.failed", actor_id=user.id, meta=meta, entity_type="user", entity_id=user.id,
                     details={"reason": "inactive"})
        db.commit()
        raise INVALID_CREDENTIALS

    if user.must_change_password and user.temp_password_expires_at and user.temp_password_expires_at <= now:
        audit.record(db, "auth.login.failed", actor_id=user.id, meta=meta, entity_type="user", entity_id=user.id,
                     details={"reason": "temporary_password_expired"})
        db.commit()
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "temporary_password_expired",
            "Your temporary password has expired. Ask HR to send you a new one.",
        )

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    tokens, _ = _issue(db, user, meta)
    audit.record(db, "auth.login.success", actor_id=user.id, meta=meta, entity_type="user", entity_id=user.id)
    db.commit()
    return tokens


def _locked_error() -> AppError:
    s = get_settings()
    return AppError(
        status.HTTP_423_LOCKED,
        "account_locked",
        f"Too many failed attempts. Try again in {s.lockout_minutes} minutes, or ask HR to unlock your account.",
    )


def refresh(db: Session, raw_token: str | None, meta: RequestMeta) -> IssuedTokens:
    expired = unauthorized("invalid_refresh", "Your session has expired. Please sign in again.")
    if not raw_token:
        raise expired
    rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256(raw_token)).with_for_update())
    if rt is None:
        raise expired
    now = _now()
    if rt.revoked_at is not None:
        if rt.replaced_by_id is not None and now - rt.revoked_at > REUSE_GRACE:
            # A rotated token came back: assume it was stolen and end every session in that chain.
            db.execute(
                update(RefreshToken)
                .where(RefreshToken.family_id == rt.family_id, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            audit.record(db, "auth.refresh.reuse_detected", actor_id=rt.user_id, meta=meta, entity_type="user",
                         entity_id=rt.user_id)
            db.commit()
        raise expired
    if rt.expires_at <= now:
        raise expired
    user = db.get(User, rt.user_id)
    from app.services.offboarding import close_overdue_exit

    if user is not None and close_overdue_exit(db, user):
        raise expired
    if user is None or not _user_can_sign_in(user):
        raise expired
    tokens, new_rt = _issue(db, user, meta, family_id=rt.family_id)
    rt.revoked_at = now
    rt.replaced_by_id = new_rt.id
    db.commit()
    return tokens


def logout(db: Session, raw_token: str | None, user: User | None, meta: RequestMeta) -> None:
    if raw_token:
        rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256(raw_token)))
        if rt is not None:
            db.execute(
                update(RefreshToken)
                .where(RefreshToken.family_id == rt.family_id, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=_now())
            )
            # The short-lived sign-in token stops working at once too (25 Nov 2026 security review). Other devices
            # still signed in just renew theirs on their next request.
            owner = db.get(User, rt.user_id)
            if owner is not None:
                owner.token_version += 1
            audit.record(db, "auth.logout", actor_id=rt.user_id, meta=meta, entity_type="user", entity_id=rt.user_id)
    db.commit()


def _set_new_password(db: Session, user: User, new_password: str) -> None:
    errors = password_policy_errors(new_password, user.username)
    if errors:
        raise bad_request("weak_password", "Choose a stronger password.", {"new_password": " ".join(errors)})
    if verify_password(new_password, user.password_hash):
        raise bad_request("same_password", "Choose a password you haven't just used.",
                          {"new_password": "The new password must be different from the current one."})
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.temp_password_expires_at = None
    user.password_changed_at = _now()
    user.failed_login_count = 0
    user.locked_until = None
    user.token_version += 1
    revoke_all_refresh_tokens(db, user.id)
    if user.employee.onboarding_status == OnboardingStatus.invited:
        user.employee.onboarding_status = OnboardingStatus.in_progress


def change_password(db: Session, user: User, current_password: str, new_password: str, meta: RequestMeta) -> IssuedTokens:
    if not verify_password(current_password, user.password_hash):
        audit.record(db, "auth.password.change_failed", actor_id=user.id, meta=meta, entity_type="user", entity_id=user.id)
        db.commit()
        raise bad_request("wrong_password", "Your current password is incorrect.",
                          {"current_password": "This doesn't match your current password."})
    was_temporary = user.must_change_password
    _set_new_password(db, user, new_password)
    tokens, _ = _issue(db, user, meta)
    audit.record(db, "auth.password.changed", actor_id=user.id, meta=meta, entity_type="user", entity_id=user.id,
                 details={"first_login": was_temporary})
    db.commit()
    return tokens


def request_password_reset(db: Session, employee_id: str, meta: RequestMeta) -> OutgoingEmail | None:
    """Always looks the same to the caller, whether or not the ID exists."""
    s = get_settings()
    now = _now()
    if _from_address(db, RESET_REQUESTS, meta.ip, now - timedelta(minutes=s.address_window_minutes)) \
            >= s.reset_max_requests_per_address:
        raise _too_many_from_address()
    user = db.scalar(select(User).where(User.username == employee_id))
    if user is None or not _user_can_sign_in(user):
        # Recorded too, so these count towards the address limit and take about as long as a real request.
        audit.record(db, "auth.password.reset_unknown", actor_id=None, meta=meta, details={"employee_id": employee_id})
        db.commit()
        return None
    recent = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.created_at > now - timedelta(minutes=1),
        )
    )
    if recent is not None:  # avoid flooding the inbox
        return None
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    raw, hashed = new_opaque_token()
    db.add(PasswordResetToken(user_id=user.id, token_hash=hashed, created_at=now,
                              expires_at=now + timedelta(minutes=s.reset_token_minutes)))
    email = queue_email(
        db,
        to=user.employee.personal_email,
        template="password_reset",
        context={
            "full_name": user.employee.full_name,
            "reset_url": f"{s.frontend_url}/reset-password?token={raw}",
            "expires_minutes": s.reset_token_minutes,
        },
        related_user_id=user.id,
    )
    audit.record(db, "auth.password.reset_requested", actor_id=user.id, meta=meta, entity_type="user", entity_id=user.id)
    db.commit()
    return email


def reset_password(db: Session, raw_token: str, new_password: str, meta: RequestMeta) -> None:
    invalid = bad_request("invalid_reset_token", "This reset link is invalid or has expired. Request a new one.")
    prt = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == sha256(raw_token)).with_for_update())
    now = _now()
    if prt is None or prt.used_at is not None or prt.expires_at <= now:
        raise invalid
    user = db.get(User, prt.user_id)
    if user is None or not _user_can_sign_in(user):
        raise invalid
    _set_new_password(db, user, new_password)
    prt.used_at = now
    audit.record(db, "auth.password.reset_completed", actor_id=user.id, meta=meta, entity_type="user", entity_id=user.id)
    db.commit()
