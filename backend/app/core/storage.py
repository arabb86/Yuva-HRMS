"""File storage for employee documents.

Files are saved under FILE_STORAGE_DIR with random names; the original filename is
kept only in the database. They are never served directly: every download goes
through the API, which checks permission first.

Letters (offer letter, signed offer, relieving and experience letter) can instead go to
SharePoint (3 Dec 2026, SHAREPOINT_ENABLED). Their key starts with "sharepoint:" followed by
the path in the library; any other key is a file on this server, so files saved before
SharePoint was switched on keep working. Only delete_permanently() deletes a SharePoint file (15 Dec 2026).
"""

import uuid
from pathlib import Path

from app.core import sharepoint
from app.core.config import get_settings

SHAREPOINT_PREFIX = "sharepoint:"


class StorageUnavailable(RuntimeError):
    """The place a file is kept can't be reached right now (SharePoint down or refusing us). Safe to try again later."""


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


def save_employee_document(data: bytes, *, local_prefix: str, extension: str, folder: str, filename: str, content_type: str) -> str:
    """Saves an employee document (a letter or an onboarding upload): in SharePoint
    (<employee folder>/<folder>/<filename>) when it is switched on, else like save()."""
    if not get_settings().sharepoint_enabled:
        return save(data, local_prefix, extension)
    try:
        return SHAREPOINT_PREFIX + sharepoint.upload(data, folder=folder, filename=filename, content_type=content_type)
    except sharepoint.SharePointError as exc:
        raise StorageUnavailable(str(exc)) from exc


def read(key: str) -> bytes:
    if key.startswith(SHAREPOINT_PREFIX):
        try:
            return sharepoint.download(key[len(SHAREPOINT_PREFIX):])
        except sharepoint.SharePointError as exc:
            raise StorageUnavailable(str(exc)) from exc
    return _path(key).read_bytes()


def read_template(filename: str) -> bytes:
    """A file from the Templates folder of the SharePoint library (e.g. the letterhead). Read fresh every time, never
    kept. FileNotFoundError if it isn't there; StorageUnavailable if SharePoint can't be reached."""
    try:
        return sharepoint.download(f"{get_settings().sharepoint_templates_folder.strip('/')}/{filename}")
    except sharepoint.SharePointError as exc:
        raise StorageUnavailable(str(exc)) from exc


def delete(key: str) -> None:
    if key.startswith(SHAREPOINT_PREFIX):
        return  # letters kept in SharePoint are never deleted by the HRMS
    _path(key).unlink(missing_ok=True)


def delete_permanently(key: str) -> None:
    """Deletes an employee document wherever it is kept, SharePoint included (15 Dec 2026: HR deletes a document and the
    employee is asked for a new one). StorageUnavailable if SharePoint can't be reached or refuses: nothing was deleted."""
    if key.startswith(SHAREPOINT_PREFIX):
        if not get_settings().sharepoint_enabled:
            raise StorageUnavailable("SharePoint is switched off, so a file kept there can't be deleted")
        try:
            sharepoint.delete(key[len(SHAREPOINT_PREFIX):])
        except sharepoint.SharePointError as exc:
            raise StorageUnavailable(str(exc)) from exc
        return
    _path(key).unlink(missing_ok=True)
