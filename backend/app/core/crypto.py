"""Encryption for sensitive fields such as PAN.

Values are encrypted with Fernet (AES-128-CBC + HMAC-SHA256). The development
default key is derived from a fixed string so local data survives restarts;
production refuses to start without a real FIELD_ENCRYPTION_KEY.
"""

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


@lru_cache
def _fernet() -> Fernet:
    key = get_settings().field_encryption_key
    try:
        return Fernet(key.encode())
    except ValueError:
        # Not a Fernet key (development default): derive one deterministically.
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str | None) -> str | None:
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None


def mask_pan(pan: str | None) -> str | None:
    """ABCDE1234F → XXXXX1234X: shows the digits people use to recognise it, hides the rest."""
    if not pan or len(pan) != 10:
        return None
    return f"XXXXX{pan[5:9]}X"


def mask_account(number: str | None) -> str | None:
    """1234567890 → XXXXXX7890."""
    if not number:
        return None
    return "X" * max(len(number) - 4, 2) + number[-4:]
