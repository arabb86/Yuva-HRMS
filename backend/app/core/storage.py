"""File storage for employee documents.

Files are saved under FILE_STORAGE_DIR with random names; the original filename is
kept only in the database. They are never served directly: every download goes
through the API, which checks permission first. Swap this module for cloud object
storage (e.g. Google Cloud Storage) in production without changing callers.
"""

import uuid
from pathlib import Path

from app.core.config import get_settings


def _root() -> Path:
    root = Path(get_settings().file_storage_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _path(key: str) -> Path:
    path = (_root() / key).resolve()
    if _root() not in path.parents:
        raise ValueError("invalid storage key")
    return path


def save(data: bytes, prefix: str, extension: str) -> str:
    key = f"{prefix}/{uuid.uuid4().hex}{extension}"
    path = _path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return key


def read(key: str) -> bytes:
    return _path(key).read_bytes()


def delete(key: str) -> None:
    _path(key).unlink(missing_ok=True)
