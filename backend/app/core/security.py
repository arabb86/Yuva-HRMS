import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

_hasher = PasswordHasher()  # Argon2id with library-recommended parameters
# Used to spend the same time on unknown usernames as on real ones.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def generate_temporary_password(length: int = 14) -> str:
    """Random password with at least one lower, upper, digit and symbol.

    Ambiguous characters (0/O, 1/l/I) are left out because people type it from an email.
    """
    lower = "abcdefghijkmnpqrstuvwxyz"
    upper = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    digits = "23456789"
    symbols = "@#$%&*!?"
    alphabet = lower + upper + digits + symbols
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if (
            any(c in lower for c in pw)
            and any(c in upper for c in pw)
            and any(c in digits for c in pw)
            and any(c in symbols for c in pw)
        ):
            return pw


def new_opaque_token() -> tuple[str, str]:
    """Return (token for the client, SHA-256 hash for the database)."""
    token = secrets.token_urlsafe(32)
    return token, sha256(token)


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def create_access_token(user_id: uuid.UUID, token_version: int, must_change_password: bool) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "tv": token_version,
        "pwc": must_change_password,
        "iat": now,
        "exp": now + timedelta(minutes=s.access_token_minutes),
        "typ": "access",
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    s = get_settings()
    payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm], options={"require": ["exp", "sub"]})
    if payload.get("typ") != "access":
        raise jwt.InvalidTokenError("wrong token type")
    return payload


def password_policy_errors(password: str, username: str) -> list[str]:
    """Server-side password rules. Thresholds come from settings."""
    s = get_settings()
    errors = []
    if len(password) < s.password_min_length:
        errors.append(f"Use at least {s.password_min_length} characters.")
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        errors.append("Use a mix of letters and numbers.")
    if username and username.lower() in password.lower():
        errors.append("Don't include your Employee ID.")
    if password.strip() != password:
        errors.append("Don't start or end with a space.")
    return errors
