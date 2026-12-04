"""The offer letter HR writes (3 Dec 2026): markers, drafts, saved starting texts and the preview.

HR writes the whole letter on the release screen. Four markers are filled in per candidate; a marker the system
can't fill (a new hire with no role yet) or doesn't know stops the preview and the release with a clear message,
so a letter never goes out with {{role}} printed in it."""

import re
import uuid
from datetime import date
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import storage
from app.core.config import get_settings
from app.core.errors import AppError, bad_request, conflict, not_found
from app.models import Employee, LetterText, OfferLetterDraft, User
from app.schemas.letters import (
    DraftIn,
    DraftOut,
    LetterContent,
    LetterTextFull,
    LetterTextIn,
    LetterTextOut,
    MarkerOut,
    OfferLetterView,
)
from app.services import audit, letter_pdf
from app.services import employees as emp_service
from app.services.audit import RequestMeta

MARKERS = {
    "name": "Candidate’s name",
    "role": "Role",
    "joining_date": "Joining date",
    "release_date": "Release date",
}
_MARKER = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")
_BUNDLED_LETTERHEAD = Path(__file__).resolve().parents[1] / "assets" / "Yuva_Letter_Head.pdf"


def _fmt(d: date | None) -> str | None:
    return d.strftime("%-d %B %Y") if d else None


def values(emp: Employee, released_on: date) -> dict[str, str | None]:
    return {
        "name": emp.full_name,
        "role": emp.designation.name if emp.designation else None,
        "joining_date": _fmt(emp.date_of_joining),
        "release_date": _fmt(released_on),
    }


def _strings(content: LetterContent) -> list[str]:
    return [s for b in content.blocks for s in b.strings()]


def _is_blank(content: LetterContent) -> bool:
    return not any(s.strip() for s in _strings(content))


def _used(content: LetterContent) -> list[str]:
    """Marker names in the letter, lower-cased, in the order they first appear."""
    seen: list[str] = []
    for s in _strings(content):
        for key in _MARKER.findall(s):
            if key.lower() not in seen:
                seen.append(key.lower())
    return seen


def _check_unknown(content: LetterContent) -> None:
    unknown = [k for k in _used(content) if k not in MARKERS]
    if unknown:
        shown = ", ".join("{{" + k + "}}" for k in unknown)
        allowed = ", ".join("{{" + k + "}}" for k in MARKERS)
        raise bad_request("unknown_marker", f"The letter has {shown}, which isn’t a marker. Use only {allowed}, or remove it.",
                          {"letter": f"Unknown marker: {shown}."})


def _check_printable(content: LetterContent) -> None:
    try:
        letter_pdf.check_printable(content)
    except letter_pdf.UnprintableText as exc:
        chars = " ".join(exc.chars)
        raise bad_request("unprintable_text", f"The letter has characters that can’t be printed: {chars}. Replace them and try again.",
                          {"letter": f"Can’t print: {chars}"}) from None


def _fill(content: LetterContent, vals: dict[str, str | None]) -> LetterContent:
    def sub(text: str) -> str:
        return _MARKER.sub(lambda m: vals[m.group(1).lower()] or "", text)

    out = content.model_copy(deep=True)
    for b in out.blocks:
        b.text = sub(b.text)
        b.items = [sub(i) for i in b.items]
        b.rows = [[sub(c) for c in r] for r in b.rows]
    return out


def markers_view(emp: Employee, released_on: date) -> list[MarkerOut]:
    vals = values(emp, released_on)
    return [MarkerOut(key=k, label=label, value=vals[k]) for k, label in MARKERS.items()]


# ---------------------------------------------------------------- the letter as a PDF

def _template(name: str) -> bytes:
    try:
        return storage.read_template(name)
    except storage.StorageUnavailable:
        raise emp_service.storage_unavailable(saving=True) from None
    except FileNotFoundError:
        folder = get_settings().sharepoint_templates_folder
        raise AppError(409, "template_missing", f"{name} isn’t in the {folder} folder of SharePoint. Add it there and try again.") from None


def _letterhead() -> bytes:
    if not get_settings().sharepoint_enabled:
        return _BUNDLED_LETTERHEAD.read_bytes()  # developer machines only; with SharePoint on, it is always fetched fresh
    return _template(get_settings().sharepoint_letterhead_file)


def _annexures() -> bytes | None:
    s = get_settings()
    if not (s.sharepoint_enabled and s.sharepoint_annexures_file):
        return None
    return _template(s.sharepoint_annexures_file)


def render(
    emp: Employee,
    content: LetterContent,
    released_on: date,
    *,
    director_name: str | None = None,
    director_designation: str | None = None,
    signature_bytes: bytes | None = None,
) -> bytes:
    """The letter exactly as it would go out. Nothing is saved or sent. Raises AppError for anything HR can fix."""
    if _is_blank(content):
        raise bad_request("empty_letter", "Write the letter first.", {"letter": "The letter is empty."})
    _check_unknown(content)
    vals = values(emp, released_on)
    missing = [k for k in _used(content) if vals[k] is None]
    if missing:
        shown = ", ".join("{{" + k + "}}" for k in missing)
        raise bad_request(
            "marker_value_missing",
            f"The letter uses {shown}, but {emp.full_name} doesn’t have that yet. Set it on their profile, or remove it from the letter.",
            {"letter": f"No value yet for {shown}."})
    filled = _fill(content, vals)
    _check_printable(filled)
    letterhead = _letterhead()
    annexures = _annexures()
    try:
        return letter_pdf.render(
            filled,
            letterhead=letterhead,
            annexures=annexures,
            title=f"Offer letter - {emp.full_name}",
            author=get_settings().organization_name,
            director_name=director_name,
            director_designation=director_designation,
            signature_bytes=signature_bytes,
        )
    except letter_pdf.LetterheadError as exc:
        raise AppError(409, "template_invalid", f"{exc} Replace the file in SharePoint and try again.") from None


# ---------------------------------------------------------------- drafts

def _person(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    return db.scalar(select(Employee.full_name).join(User, User.employee_id == Employee.id).where(User.id == user_id))


def _text_name(db: Session, text_id: uuid.UUID | None) -> str | None:
    return db.scalar(select(LetterText.name).where(LetterText.id == text_id)) if text_id else None


def _draft_out(db: Session, d: OfferLetterDraft) -> DraftOut:
    return DraftOut(content=LetterContent.model_validate(d.content), based_on_id=d.based_on_id, based_on_name=_text_name(db, d.based_on_id),
                    updated_at=d.updated_at, updated_by=_person(db, d.updated_by_id))


def _get_draft(db: Session, emp: Employee) -> OfferLetterDraft | None:
    return db.scalar(select(OfferLetterDraft).where(OfferLetterDraft.employee_id == emp.id))


def editor_view(db: Session, emp: Employee, released_on: date) -> OfferLetterView:
    d = _get_draft(db, emp)
    return OfferLetterView(draft=_draft_out(db, d) if d else None, markers=markers_view(emp, released_on))


def save_draft(db: Session, emp: Employee, data: DraftIn, actor: User) -> DraftOut:
    if data.based_on_id and db.get(LetterText, data.based_on_id) is None:
        raise not_found("That starting text doesn’t exist.")
    d = _get_draft(db, emp)
    content = data.content.model_dump(mode="json")
    if d is None:
        d = OfferLetterDraft(employee_id=emp.id, content=content, based_on_id=data.based_on_id, updated_by_id=actor.id)
        db.add(d)
    else:
        d.content = content
        d.based_on_id = data.based_on_id
        d.updated_by_id = actor.id
    db.commit()
    db.refresh(d)
    return _draft_out(db, d)


def starting_text_used(db: Session, emp: Employee) -> str | None:
    """The saved starting text this candidate's draft began from, for the audit record."""
    d = _get_draft(db, emp)
    return _text_name(db, d.based_on_id) if d else None


# ---------------------------------------------------------------- saved starting texts

def _text_out(db: Session, t: LetterText) -> LetterTextOut:
    return LetterTextOut(id=t.id, name=t.name, created_at=t.created_at, created_by=_person(db, t.created_by_id))


def list_texts(db: Session) -> list[LetterTextOut]:
    return [_text_out(db, t) for t in db.scalars(select(LetterText).order_by(func.lower(LetterText.name)))]


def get_text(db: Session, text_id: uuid.UUID) -> LetterTextFull:
    t = db.get(LetterText, text_id)
    if t is None:
        raise not_found("That starting text doesn’t exist.")
    return LetterTextFull(**_text_out(db, t).model_dump(), content=LetterContent.model_validate(t.content))


def create_text(db: Session, data: LetterTextIn, actor: User, meta: RequestMeta) -> LetterTextFull:
    if _is_blank(data.content):
        raise bad_request("empty_letter", "Write something before saving it as a starting text.", {"content": "The letter is empty."})
    _check_unknown(data.content)
    _check_printable(data.content)
    if db.scalar(select(LetterText.id).where(func.lower(LetterText.name) == data.name.lower())):
        raise conflict("name_taken", "A starting text with that name already exists. Save it under another name.")
    t = LetterText(name=data.name, content=data.content.model_dump(mode="json"), created_by_id=actor.id)
    db.add(t)
    db.flush()
    audit.record(db, "letter_text.created", actor_id=actor.id, meta=meta, entity_type="letter_text", entity_id=t.id,
                 details={"name": t.name})
    db.commit()
    return get_text(db, t.id)
