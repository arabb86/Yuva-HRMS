"""Onboarding: from HR adding a new hire to the employee being verified and active.

States (Employee.onboarding_status):
  invited      created by HR; temporary password emailed; hasn't signed in yet
  in_progress  set their own password; filling in details (also: HR asked an existing employee to update)
  submitted    sent for review; read-only for the employee
  offer_released  (new hires) HR verified everything and emailed the offer letter; read-only
  offer_signed    (new hires) the new hire uploaded the signed offer letter; HR approves it to finish
  returned     HR sent it back with a note; editable again
  active       HR verified everything; full access

Until active, the person can reach only onboarding endpoints (see app/core/deps.py).
"""

import io
import uuid
from datetime import date, datetime, time, timedelta, timezone

from reportlab.lib.utils import ImageReader
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core import storage
from app.core.config import get_settings
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.models import (
    AssignSource,
    DocumentCategory,
    DocumentType,
    Employee,
    EmployeeDocument,
    EmployeeSalary,
    EmploymentStatus,
    OnboardingStatus,
    ReviewStatus,
    TrainingAssignment,
    TrainingProgram,
    User,
)
from app.schemas.letters import LetterContent
from app.schemas.onboarding import (
    ChecklistItem,
    DocumentRequirement,
    DocumentTypeIn,
    DocumentTypeOut,
    DocumentTypePatch,
    OfferOut,
    OfferSignatoryOut,
    OnboardingListItem,
    OnboardingSelfIn,
    OnboardingSummary,
    OnboardingView,
    RoleChoice,
)
from app.services import audit, offer_letter
from app.services import employees as emp_service
from app.services import notifications as notif
from app.services import settings as settings_service
from app.services import users as user_service
from app.services.audit import RequestMeta
from app.services.auth import revoke_all_refresh_tokens
from app.services.email import OutgoingEmail, queue_email

EDITABLE = {OnboardingStatus.in_progress, OnboardingStatus.returned}
UNFINISHED = {OnboardingStatus.invited, OnboardingStatus.in_progress, OnboardingStatus.returned}


def org_today() -> date:
    offset = timedelta(minutes=get_settings().org_utc_offset_minutes)
    return (datetime.now(timezone.utc) + offset).date()


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- document types

def _type_out(t: DocumentType, *, effective_mandatory: bool | None = None) -> DocumentTypeOut:
    return DocumentTypeOut(
        id=t.id,
        name=t.name,
        description=t.description,
        category=t.category,
        is_mandatory=effective_mandatory if effective_mandatory is not None else t.is_mandatory,
        experienced_only=t.experienced_only,
        mandatory_when_address_differs=t.mandatory_when_address_differs,
        is_active=t.is_active,
    )


def list_document_types(db: Session, *, active_only: bool = False) -> list[DocumentTypeOut]:
    stmt = select(DocumentType).order_by(DocumentType.position, func.lower(DocumentType.name))
    if active_only:
        stmt = stmt.where(DocumentType.is_active.is_(True))
    return [_type_out(t) for t in db.scalars(stmt).all()]


def _name_taken(db: Session, name: str, exclude: uuid.UUID | None = None) -> bool:
    stmt = select(DocumentType.id).where(func.lower(DocumentType.name) == name.lower())
    if exclude:
        stmt = stmt.where(DocumentType.id != exclude)
    return db.scalar(stmt) is not None


def create_document_type(db: Session, data: DocumentTypeIn, actor: User, meta: RequestMeta) -> DocumentTypeOut:
    if _name_taken(db, data.name):
        raise conflict("name_taken", "That document type already exists.", {"name": "Already in the list."})
    position = (db.scalar(select(func.max(DocumentType.position))) or 0) + 1
    t = DocumentType(
        name=data.name,
        description=data.description,
        category=data.category,
        is_mandatory=data.is_mandatory,
        experienced_only=data.experienced_only,
        mandatory_when_address_differs=data.mandatory_when_address_differs,
        position=position,
    )
    db.add(t)
    db.flush()
    audit.record(db, "onboarding.document_type.created", actor_id=actor.id, meta=meta, entity_type="document_type",
                 entity_id=t.id, details={"name": t.name, "mandatory": t.is_mandatory})
    db.commit()
    return _type_out(t)


def patch_document_type(db: Session, type_id: uuid.UUID, data: DocumentTypePatch, actor: User, meta: RequestMeta) -> DocumentTypeOut:
    t = db.get(DocumentType, type_id)
    if t is None:
        raise not_found("Document type not found.")
    changes = {}
    for field in ("name", "description", "is_mandatory", "experienced_only", "mandatory_when_address_differs", "is_active"):
        if field not in data.model_fields_set:
            continue
        new = getattr(data, field)
        if field == "name" and (new is None or _name_taken(db, new, exclude=t.id)):
            raise conflict("name_taken", "That document type already exists.", {"name": "Already in the list."})
        if field in ("is_mandatory", "experienced_only", "mandatory_when_address_differs", "is_active") and new is None:
            continue
        if getattr(t, field) != new:
            changes[field] = [getattr(t, field), new]
            setattr(t, field, new)
    if changes:
        audit.record(db, "onboarding.document_type.updated", actor_id=actor.id, meta=meta, entity_type="document_type",
                     entity_id=t.id, details={"name": t.name, "changes": changes})
        db.commit()
    return _type_out(t)


# ---------------------------------------------------------------- progress

def requirements(db: Session, emp: Employee) -> list[DocumentRequirement]:
    docs = db.execute(
        select(EmployeeDocument, Employee.full_name)
        .outerjoin(User, User.id == EmployeeDocument.uploaded_by_id)
        .outerjoin(Employee, Employee.id == User.employee_id)
        .where(EmployeeDocument.employee_id == emp.id, EmployeeDocument.deleted_at.is_(None),
               EmployeeDocument.document_type_id.is_not(None))
        .order_by(EmployeeDocument.uploaded_at.desc())
    ).all()
    by_type: dict[uuid.UUID, list] = {}
    for d, name in docs:
        by_type.setdefault(d.document_type_id, []).append((d, name))
    out = []
    for t in db.scalars(select(DocumentType).where(DocumentType.is_active.is_(True))
                        .order_by(DocumentType.position, func.lower(DocumentType.name))).all():
        if t.experienced_only and emp.is_fresher:
            continue
        effective_mandatory = t.is_mandatory or (t.mandatory_when_address_differs and emp.address_differs_from_aadhaar)
        items = by_type.get(t.id, [])
        states = {d.review_status for d, _ in items}
        if ReviewStatus.verified in states:
            status = "verified"
        elif ReviewStatus.pending in states:
            status = "pending"
        elif ReviewStatus.rejected in states:
            status = "rejected"
        else:
            status = "missing"
        out.append(DocumentRequirement(type=_type_out(t, effective_mandatory=effective_mandatory), status=status,
                                       documents=[emp_service.document_out(d, n) for d, n in items]))
    return out


def checklist(emp: Employee, reqs: list[DocumentRequirement]) -> list[ChecklistItem]:
    def item(key, label, needed: dict[str, object]) -> ChecklistItem:
        missing = [name for name, value in needed.items() if not value]
        return ChecklistItem(key=key, label=label, done=not missing, missing=missing)

    mandatory_missing = [r.type.name for r in reqs if r.type.is_mandatory and r.status in ("missing", "rejected")]
    return [
        item("personal", "Personal details", {"Date of birth": emp.date_of_birth}),
        item("contact", "Contact", {"Mobile number": emp.mobile}),
        item("address", "Address", {"Address line 1": emp.address_line1, "City": emp.city, "State": emp.state,
                                    "PIN code": emp.postal_code}),
        item("emergency", "Emergency contact", {"At least one emergency contact": emp.emergency_contacts}),
        item("bank", "Bank details", {"Account number": emp.bank_account_encrypted, "IFSC": emp.bank_ifsc,
                                      "Bank name": emp.bank_name}),
        ChecklistItem(key="documents", label="Documents", done=not mandatory_missing, missing=mandatory_missing),
    ]


def format_experience(emp: Employee) -> str:
    if getattr(emp, "is_fresher", False):
        return "Fresher"
    years = getattr(emp, "experience_years", None)
    months = getattr(emp, "experience_months", None)
    if years is None and months is None:
        return "Not recorded"
    parts = []
    if years:
        parts.append(f"{years} year{'s' if years != 1 else ''}")
    if months:
        parts.append(f"{months} month{'s' if months != 1 else ''}")
    return ", ".join(parts) if parts else "0 months"


def _has_effective_salary(db: Session, emp: Employee) -> bool:
    """A yearly CTC that is in effect by the later of today and the joining date."""
    on = max(org_today(), emp.date_of_joining) if emp.date_of_joining else org_today()
    return db.scalar(
        select(EmployeeSalary.id).where(
            EmployeeSalary.employee_id == emp.id,
            EmployeeSalary.effective_from <= on,
            EmployeeSalary.annual_ctc > 0,
        ).limit(1)
    ) is not None


def _has_active_reporting_manager(emp: Employee) -> bool:
    mgr = emp.reporting_manager
    if mgr is None or mgr.employment_status != EmploymentStatus.active:
        return False
    if mgr.user is None or not mgr.user.is_active:
        return False
    return "manager" in mgr.user.role_codes


def _missing_bank_fields(emp: Employee) -> list[str]:
    needed = {
        "Account number": emp.bank_account_encrypted,
        "IFSC": emp.bank_ifsc,
        "Bank name": emp.bank_name,
    }
    return [label for label, value in needed.items() if not value]


def _incomplete_trainings(db: Session, emp: Employee) -> list[str]:
    return list(
        db.scalars(
            select(TrainingProgram.title)
            .join(TrainingAssignment, TrainingAssignment.program_id == TrainingProgram.id)
            .where(
                TrainingAssignment.employee_id == emp.id,
                TrainingAssignment.source == AssignSource.new_joiner,
                TrainingAssignment.completed_at.is_(None),
            )
            .order_by(TrainingProgram.title)
        ).all()
    )


def _reminder_due_on(emp: Employee, offset_days: int) -> date | None:
    return emp.date_of_joining + timedelta(days=offset_days) if emp.date_of_joining else None


def view(db: Session, emp: Employee, viewer: User, rel: str) -> OnboardingView:
    reqs = requirements(db, emp)
    items = checklist(emp, reqs)
    is_self = viewer.employee_id == emp.id
    editable = is_self and emp.onboarding_status in EDITABLE

    submit_blockers = [f"{i.label}: {', '.join(i.missing)}" for i in items if not i.done]
    if emp.onboarding_status not in EDITABLE:
        submit_blockers.insert(0, "Onboarding isn’t open for changes right now.")

    # Details and documents checked: what HR needs before releasing the offer letter (new hires) or completing.
    review_blockers: list[str] = []
    if emp.onboarding_status != OnboardingStatus.submitted:
        review_blockers.append("The employee hasn’t submitted their onboarding yet.")
    pending = sum(1 for r in reqs for d in r.documents if d.review_status == "pending")
    if pending:
        review_blockers.append(f"Review {pending} uploaded document{'s' if pending != 1 else ''} first.")
    for r in reqs:
        if r.type.is_mandatory and r.status != "verified" and r.status != "pending":
            review_blockers.append(f"{r.type.name} is required and hasn’t been verified.")

    # New hires go through the offer letter before they're active (19 Nov 2026); existing employees HR asked
    # to update their details don't.
    new_hire = is_new_hire(emp)
    st = emp.onboarding_status
    if st == OnboardingStatus.cancelled:
        release_blockers = ["This onboarding has been cancelled."]
        activate_blockers = ["This onboarding has been cancelled."]
    elif not new_hire:
        release_blockers = ["Only new hires get an offer letter."]
        activate_blockers = review_blockers
    else:
        release_blockers = list(review_blockers)
        if not _signatory_ready(db):
            release_blockers.append(
                "Add the Director’s name, designation and signature in Onboarding settings before releasing the offer letter."
            )
        if st == OnboardingStatus.offer_signed:
            has_nj_training = db.scalar(
                select(TrainingAssignment.id)
                .where(TrainingAssignment.employee_id == emp.id, TrainingAssignment.source == AssignSource.new_joiner)
                .limit(1)
            ) is not None
            if not has_nj_training:
                from app.services import training

                if training.assign_new_joiner(db, emp, viewer, RequestMeta(ip=None, user_agent=None)) is not None:
                    db.commit()
            activate_blockers = []
        elif st == OnboardingStatus.offer_released:
            activate_blockers = ["Waiting for the new hire to upload the signed offer letter."]
        else:
            activate_blockers = ["Release the offer letter first. The account becomes active once you approve the signed copy."]
        if not _has_active_reporting_manager(emp):
            activate_blockers.append("Choose a reporting manager before activating.")
        if not _has_effective_salary(db, emp):
            activate_blockers.append("Set the effective salary (yearly CTC) before activating.")
        if missing_bank := _missing_bank_fields(emp):
            activate_blockers.append(f"Bank details are missing ({', '.join(missing_bank)}).")
        if unfinished := _incomplete_trainings(db, emp):
            activate_blockers.append(f"New-joiner training is unfinished ({', '.join(unfinished)}).")
    offset = settings_service.get(db, "onboarding")["reminder_offset_days"]

    hr_view = not is_self and emp.user is not None
    roles = [RoleChoice(code=r.code, name=r.name, description=r.description) for r in sorted(emp.user.roles, key=lambda r: r.name)] if hr_view else []
    hr_can_invite = not is_self and "onboarding.manage" in viewer.permission_codes
    return OnboardingView(
        invite=user_service.invite_state(db, emp.user) if hr_can_invite else None,
        roles=roles,
        can_change_roles=hr_view and emp.onboarding_status not in (OnboardingStatus.active, OnboardingStatus.cancelled),
        status=emp.onboarding_status.value,
        editable=editable,
        note=emp.onboarding_note,
        submitted_at=emp.onboarding_submitted_at,
        completed_at=emp.onboarding_completed_at,
        flagged_at=emp.onboarding_flagged_at,
        cancelled_at=emp.onboarding_cancelled_at,
        cancel_reason=emp.onboarding_cancel_reason,
        reminder_sent_at=emp.onboarding_reminder_sent_at,
        reminder_due_on=_reminder_due_on(emp, offset) if emp.onboarding_status in UNFINISHED else None,
        checklist=items,
        requirements=reqs,
        progress_done=sum(1 for i in items if i.done),
        progress_total=len(items),
        can_submit=editable and not submit_blockers,
        submit_blockers=submit_blockers,
        can_activate=rel == "hr" and not activate_blockers,
        activate_blockers=activate_blockers,
        new_hire=new_hire,
        offer=_offer_out(db, emp),
        can_release_offer=rel == "hr" and not release_blockers,
        release_blockers=release_blockers,
        can_upload_signed=is_self and st == OnboardingStatus.offer_released,
        employee=emp_service.to_detail(db, emp, viewer, rel),
    )


def is_new_hire(emp: Employee) -> bool:
    """Never completed onboarding: someone joining, not an employee HR asked to update their details."""
    return emp.onboarding_completed_at is None


def _offer_out(db: Session, emp: Employee) -> OfferOut | None:
    if emp.offer_letter_id is None:
        return None
    signed = db.get(EmployeeDocument, emp.signed_offer_id) if emp.signed_offer_id else None
    return OfferOut(letter_id=emp.offer_letter_id, released_at=emp.offer_released_at,
                    signed_id=signed.id if signed else None, signed_at=emp.offer_signed_at,
                    signed_filename=signed.original_filename if signed else None)


# ---------------------------------------------------------------- the new hire's side

def _require_editable(emp: Employee) -> None:
    if emp.onboarding_status == OnboardingStatus.submitted:
        raise conflict("onboarding_submitted", "Your onboarding is with HR for review. You can make changes if they send it back.")
    if emp.onboarding_status not in EDITABLE:
        raise conflict("onboarding_closed", "Onboarding is complete. Use My profile to update your details.")


def save_self(db: Session, emp: Employee, data: OnboardingSelfIn, actor: User, meta: RequestMeta) -> None:
    _require_editable(emp)
    values = data.model_dump(include=data.model_fields_set)
    emp_service._check_pin(values.get("country", emp.country), values.get("postal_code", emp.postal_code))
    changes = emp_service._apply(db, emp, values)
    if changes:
        audit.record(db, "employee.updated", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                     details={"employee_id": emp.employee_code, "self_service": True, "onboarding": True,
                              "changes": [c.model_dump() for c in changes]})
    db.commit()


def set_emergency_self(db: Session, emp: Employee, contacts, actor: User, meta: RequestMeta) -> None:
    _require_editable(emp)
    emp_service.set_emergency_contacts(db, emp, contacts, actor, meta)


def upload_self(db: Session, emp: Employee, *, data: bytes, filename: str | None, type_id: uuid.UUID,
                actor: User, meta: RequestMeta) -> None:
    _require_editable(emp)
    t = db.get(DocumentType, type_id)
    if t is None or not t.is_active:
        raise bad_request("invalid_choice", "Choose a document type from the list.", {"document_type_id": "Choose from the list."})
    emp_service.upload_document(db, emp, data=data, filename=filename, category=t.category, title=t.name, actor=actor,
                                meta=meta, document_type_id=t.id, review_status=ReviewStatus.pending)


def remove_self(db: Session, emp: Employee, doc_id: uuid.UUID, actor: User, meta: RequestMeta) -> None:
    _require_editable(emp)
    doc = db.get(EmployeeDocument, doc_id)
    if doc is None or doc.employee_id != emp.id or doc.deleted_at is not None:
        raise not_found("Document not found.")
    if doc.uploaded_by_id != actor.id or doc.review_status == ReviewStatus.verified:
        raise forbidden("cannot_remove", "Only documents you uploaded and HR hasn’t verified can be removed.")
    emp_service.remove_document(db, emp, doc_id, actor, meta)


def submit(db: Session, emp: Employee, actor: User, meta: RequestMeta) -> None:
    _require_editable(emp)
    v = view(db, emp, actor, "self")
    if v.submit_blockers:
        raise AppError(400, "onboarding_incomplete", "Some details are still missing.", {"onboarding": " ".join(v.submit_blockers)})
    emp.onboarding_status = OnboardingStatus.submitted
    emp.onboarding_submitted_at = _now()
    audit.record(db, "onboarding.submitted", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code})
    hr_users = notif.users_with_permission(db, "onboarding.manage", exclude_employee_id=emp.id)
    notif.notify_many(
        db,
        [u.id for u in hr_users],
        "onboarding_submitted",
        "onboarding",
        f"{emp.full_name} submitted their onboarding for review",
        link=f"/hr/onboarding/{emp.id}",
        entity=("employee", emp.id),
        actor_id=actor.id,
    )
    db.commit()


# ---------------------------------------------------------------- HR's side

def _email(db: Session, emp: Employee, template: str, **ctx) -> OutgoingEmail:
    return queue_email(db, to=emp.personal_email, template=template,
                       context={"full_name": emp.full_name, "employee_code": emp.employee_code, **ctx},
                       related_user_id=emp.user.id if emp.user else None)


def review_document(db: Session, emp: Employee, doc_id: uuid.UUID, status: str, note: str | None, actor: User, meta: RequestMeta) -> None:
    if actor.employee_id == emp.id:
        raise forbidden("self_change_not_allowed", "You can’t verify your own documents.")
    doc = db.get(EmployeeDocument, doc_id)
    if doc is None or doc.employee_id != emp.id or doc.deleted_at is not None or doc.review_status is None:
        raise not_found("Document not found.")
    if status == "rejected" and not note:
        raise bad_request("note_required", "Say what’s wrong so they can fix it.", {"note": "Add a short reason."})
    doc.review_status = ReviewStatus(status)
    doc.review_note = note if status == "rejected" else None
    doc.reviewed_by_id = actor.id
    doc.reviewed_at = _now()
    audit.record(db, f"onboarding.document.{status}", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "title": doc.title, **({"note": note} if note else {})})
    db.commit()


def return_for_changes(db: Session, emp: Employee, note: str, actor: User, meta: RequestMeta) -> OutgoingEmail:
    if actor.employee_id == emp.id:
        raise forbidden("self_change_not_allowed", "You can’t review your own onboarding.")
    if emp.onboarding_status != OnboardingStatus.submitted:
        raise conflict("not_submitted", "Only a submitted onboarding can be sent back.")
    emp.onboarding_status = OnboardingStatus.returned
    emp.onboarding_note = note
    out = _email(db, emp, "onboarding_returned", note=note)
    notif.notify(
        db,
        notif.active_user_id(emp),
        "onboarding_returned",
        "onboarding",
        "HR sent your onboarding back for changes",
        link="/onboarding",
        entity=("employee", emp.id),
        actor_id=actor.id,
    )
    audit.record(db, "onboarding.returned", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "note": note})
    db.commit()
    return out


# ---------------------------------------------------------------- the offer letter (19 Nov 2026)

def _signatory_ready(db: Session) -> bool:
    sig = settings_service.get(db, "offer_letter")
    return bool((sig.get("director_name") or "").strip() and (sig.get("director_designation") or "").strip() and sig.get("signature_key"))


def get_offer_signatory(db: Session) -> OfferSignatoryOut:
    sig = settings_service.get(db, "offer_letter")
    return OfferSignatoryOut(
        director_name=sig.get("director_name") or "",
        director_designation=sig.get("director_designation") or "Director",
        has_signature=bool(sig.get("signature_key")),
    )


def set_offer_signatory(
    db: Session,
    *,
    director_name: str,
    director_designation: str,
    signature_data: bytes | None,
    actor: User,
    meta: RequestMeta,
) -> OfferSignatoryOut:
    clean_name = " ".join((director_name or "").split())
    clean_desig = " ".join((director_designation or "").split())
    if len(clean_name) < 2 or len(clean_name) > 150:
        raise bad_request("invalid_name", "Enter the Director’s name.", {"director_name": "Enter between 2 and 150 characters."})
    if len(clean_desig) < 2 or len(clean_desig) > 150:
        raise bad_request("invalid_designation", "Enter the Director’s designation.",
                          {"director_designation": "Enter between 2 and 150 characters."})
    current = settings_service.get(db, "offer_letter")
    new_key = current.get("signature_key")
    new_ctype = current.get("signature_content_type")
    old_key_to_remove: str | None = None
    if signature_data is not None:
        if len(signature_data) == 0:
            raise bad_request("empty_file", "The signature image is empty.", {"signature": "Choose a PNG or JPG image."})
        sniffed = emp_service._sniff(signature_data)
        if sniffed is None or sniffed[0] not in ("image/png", "image/jpeg"):
            raise bad_request("unsupported_file", "Upload the signature as a PNG or JPG image.",
                              {"signature": "Upload a PNG or JPG image."})
        try:
            w, h = ImageReader(io.BytesIO(signature_data)).getSize()
            if w < 1 or h < 1:
                raise ValueError("invalid dimensions")
        except Exception:
            raise bad_request("invalid_image", "Couldn’t read that signature image.",
                              {"signature": "Upload a valid PNG or JPG image."}) from None
        new_ctype, ext = sniffed
        old_key_to_remove = current.get("signature_key")
        new_key = storage.save(signature_data, "onboarding/signatory", ext)
    elif not new_key:
        raise bad_request("signature_required", "Upload the Director’s scanned signature image.",
                          {"signature": "Upload a PNG or JPG signature image."})

    value = {
        "director_name": clean_name,
        "director_designation": clean_desig,
        "signature_key": new_key,
        "signature_content_type": new_ctype,
    }
    settings_service.put(db, "offer_letter", value, actor, meta)
    audit.record(
        db,
        "onboarding.offer_signatory.updated",
        actor_id=actor.id,
        meta=meta,
        entity_type="setting",
        entity_id="offer_letter",
        details={
            "director_name": clean_name,
            "director_designation": clean_desig,
            "signature_uploaded": signature_data is not None,
        },
    )
    db.commit()
    if old_key_to_remove and old_key_to_remove != new_key:
        storage.delete(old_key_to_remove)
    return get_offer_signatory(db)


def read_offer_signature(db: Session) -> tuple[bytes, str]:
    sig = settings_service.get(db, "offer_letter")
    key = sig.get("signature_key")
    if not key:
        raise not_found("No Director signature has been uploaded yet.")
    try:
        data = storage.read(key)
    except FileNotFoundError:
        raise AppError(410, "file_missing", "The signature file is missing. Upload it again in Onboarding settings.") from None
    return data, sig.get("signature_content_type") or "image/png"


def _letter_filename(emp: Employee) -> str:
    return f"Offer letter - {emp.full_name}.pdf"


def preview_offer(db: Session, emp: Employee, content: LetterContent) -> tuple[bytes, str]:
    """The letter HR has written, as it would go out today. Nothing is saved or sent."""
    sig = settings_service.get(db, "offer_letter")
    sig_bytes: bytes | None = None
    if sig.get("signature_key"):
        try:
            sig_bytes = storage.read(sig["signature_key"])
        except FileNotFoundError:
            sig_bytes = None
    pdf = offer_letter.render(
        emp,
        content,
        org_today(),
        director_name=(sig.get("director_name") or "").strip() or None,
        director_designation=(sig.get("director_designation") or "").strip() or None,
        signature_bytes=sig_bytes,
    )
    return pdf, _letter_filename(emp)


def release_offer(db: Session, emp: Employee, content: LetterContent, actor: User, meta: RequestMeta) -> OutgoingEmail:
    """HR has checked the details and documents and written the letter: make the PDF, keep a copy, email it to the new hire."""
    if actor.employee_id == emp.id:
        raise forbidden("self_change_not_allowed", "You can’t review your own onboarding.")
    v = view(db, emp, actor, "hr")
    if v.release_blockers:
        raise AppError(400, "cannot_release_offer", "The offer letter can’t be released yet.",
                       {"onboarding": " ".join(v.release_blockers)})
    pdf, filename = preview_offer(db, emp, content)  # stops here if a marker can't be filled or SharePoint is unreachable
    doc = emp_service.upload_document(db, emp, data=pdf, filename=filename, category=DocumentCategory.offer_letter,
                                      title="Offer letter", actor=actor, meta=meta)
    emp.offer_letter_id = doc.id
    emp.offer_released_at = _now()
    emp.signed_offer_id = None
    emp.offer_signed_at = None
    emp.onboarding_status = OnboardingStatus.offer_released
    emp.onboarding_note = None
    out = queue_email(db, to=emp.personal_email, template="offer_released",
                      context={"full_name": emp.full_name, "employee_code": emp.employee_code},
                      related_user_id=emp.user.id if emp.user else None, attachments=[(filename, pdf)])
    notif.notify(
        db,
        notif.active_user_id(emp),
        "offer_released",
        "onboarding",
        "Your offer letter is ready on your onboarding page",
        link="/onboarding",
        entity=("employee", emp.id),
        actor_id=actor.id,
    )
    audit.record(db, "onboarding.offer.released", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "starting_text": offer_letter.starting_text_used(db, emp)})
    db.commit()
    return out


def upload_signed_offer(db: Session, emp: Employee, *, data: bytes, filename: str | None, actor: User, meta: RequestMeta) -> OutgoingEmail | None:
    """The new hire sends back a signed scanned copy of the offer letter (PDF, JPG or PNG).
    Assigns any published new-joiner training so the candidate can complete it before activation (2 Dec 2026)."""
    from app.services import training

    if emp.onboarding_status != OnboardingStatus.offer_released:
        raise conflict("offer_not_open", "There’s no offer letter waiting for your signature.")
    doc = emp_service.upload_document(db, emp, data=data, filename=filename, category=DocumentCategory.offer_letter,
                                      title="Signed offer letter", actor=actor, meta=meta)
    emp.signed_offer_id = doc.id
    emp.offer_signed_at = _now()
    emp.onboarding_status = OnboardingStatus.offer_signed
    emp.onboarding_note = None
    audit.record(db, "onboarding.offer.signed", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code})
    hr_users = notif.users_with_permission(db, "onboarding.manage", exclude_employee_id=emp.id)
    notif.notify_many(
        db,
        [u.id for u in hr_users],
        "offer_signed",
        "onboarding",
        f"{emp.full_name} uploaded their signed offer letter",
        link=f"/hr/onboarding/{emp.id}",
        entity=("employee", emp.id),
        actor_id=actor.id,
    )
    training_email = training.assign_new_joiner(db, emp, actor, meta)
    db.commit()
    return training_email


def return_signed_offer(db: Session, emp: Employee, note: str, actor: User, meta: RequestMeta) -> OutgoingEmail:
    """The signed copy isn't right (unsigned, wrong file): the new hire uploads it again."""
    if actor.employee_id == emp.id:
        raise forbidden("self_change_not_allowed", "You can’t review your own onboarding.")
    if emp.onboarding_status != OnboardingStatus.offer_signed:
        raise conflict("offer_not_signed", "There’s no signed offer letter to send back.")
    emp.onboarding_status = OnboardingStatus.offer_released
    emp.onboarding_note = note
    emp.signed_offer_id = None
    emp.offer_signed_at = None
    out = _email(db, emp, "offer_signed_returned", note=note)
    notif.notify(
        db,
        notif.active_user_id(emp),
        "offer_signed_returned",
        "onboarding",
        "Please upload your signed offer letter again",
        link="/onboarding",
        entity=("employee", emp.id),
        actor_id=actor.id,
    )
    audit.record(db, "onboarding.offer.returned", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "note": note})
    db.commit()
    return out


def activate(db: Session, emp: Employee, actor: User, meta: RequestMeta) -> list[OutgoingEmail]:
    """Completes onboarding. For a new hire this is HR approving the signed offer letter (19 Nov 2026)."""
    if actor.employee_id == emp.id:
        raise forbidden("self_change_not_allowed", "You can’t approve your own onboarding.")
    v = view(db, emp, actor, "hr")
    if v.activate_blockers:
        raise AppError(400, "cannot_activate", "This onboarding can’t be completed yet.", {"onboarding": " ".join(v.activate_blockers)})
    was_new_hire = is_new_hire(emp)
    emp.onboarding_status = OnboardingStatus.active
    emp.onboarding_completed_at = _now()
    emp.onboarding_note = None
    emp.onboarding_flagged_at = None
    out = [_email(db, emp, "onboarding_completed")]
    if was_new_hire and emp.reporting_manager is not None:
        mgr = emp.reporting_manager
        out.append(
            queue_email(
                db,
                to=mgr.work_email or mgr.personal_email,
                template="onboarding_manager_new_joiner",
                context={
                    "full_name": mgr.full_name,
                    "joiner_name": emp.full_name,
                    "joiner_code": emp.employee_code,
                    "designation": emp.designation.name if emp.designation else "Not set",
                    "department": emp.department.name if emp.department else "Not set",
                    "joining_date": emp.date_of_joining.strftime("%d %b %Y") if emp.date_of_joining else "Not set",
                    "experience": format_experience(emp),
                    "link": f"{get_settings().frontend_url}/team",
                },
                related_user_id=mgr.user.id if mgr.user else None,
            )
        )
    notif.notify(
        db,
        notif.active_user_id(emp),
        "onboarding_completed",
        "onboarding",
        "Your onboarding is complete. Welcome aboard!",
        link="/",
        entity=("employee", emp.id),
        actor_id=actor.id,
    )
    audit.record(db, "onboarding.completed", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code})
    db.commit()
    return out


def flag(db: Session, emp: Employee, note: str | None, actor: User, meta: RequestMeta) -> OutgoingEmail:
    """Ask an employee to (re)complete onboarding. Their access narrows to onboarding until HR verifies it again."""
    if actor.employee_id == emp.id:
        raise forbidden("self_change_not_allowed", "You can’t flag your own account.")
    if emp.employment_status != EmploymentStatus.active:
        raise conflict("not_active", "Only current employees can be asked to complete onboarding.")
    if emp.onboarding_status != OnboardingStatus.active:
        raise conflict("already_onboarding", "This person is already in onboarding.")
    if emp.user is None or emp.user.must_change_password:
        raise conflict("not_signed_in", "This person hasn’t signed in yet. Send them a new invite instead.")
    emp.onboarding_status = OnboardingStatus.in_progress
    emp.onboarding_flagged_at = _now()
    emp.onboarding_note = note
    emp.onboarding_submitted_at = None
    emp.onboarding_reminder_sent_at = _now()  # this email is their notice; no automatic reminder on top
    out = _email(db, emp, "onboarding_flagged", note=note)
    notif.notify(
        db,
        notif.active_user_id(emp),
        "onboarding_flagged",
        "onboarding",
        "HR asked you to update your onboarding details",
        link="/onboarding",
        entity=("employee", emp.id),
        actor_id=actor.id,
    )
    audit.record(db, "onboarding.flagged", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, **({"note": note} if note else {})})
    db.commit()
    return out


def resend_invite(db: Session, emp: Employee, actor: User, meta: RequestMeta) -> OutgoingEmail:
    if emp.onboarding_status == OnboardingStatus.cancelled:
        raise conflict("onboarding_cancelled", "This onboarding has been cancelled.")
    if emp.user is None:
        raise not_found("This person has no sign-in.")
    return user_service.resend_invite(db, emp.user, actor, meta)


def send_invite_reminder(db: Session, emp: Employee, actor: User, meta: RequestMeta) -> OutgoingEmail:
    """HR reminds someone who hasn't signed in yet, keeping their current temporary password (5 Dec 2026)."""
    if emp.onboarding_status == OnboardingStatus.cancelled:
        raise conflict("onboarding_cancelled", "This onboarding has been cancelled.")
    if emp.user is None:
        raise not_found("This person has no sign-in.")
    return user_service.send_invite_reminder(db, emp.user, actor, meta)


def void_offer_if_any(emp: Employee) -> bool:
    """Clears an existing offer letter and any signed copy so HR can issue a fresh offer letter."""
    had = (
        emp.offer_letter_id is not None
        or emp.signed_offer_id is not None
        or emp.onboarding_status in (OnboardingStatus.offer_released, OnboardingStatus.offer_signed)
    )
    emp.offer_letter_id = None
    emp.signed_offer_id = None
    emp.offer_released_at = None
    emp.offer_signed_at = None
    if emp.onboarding_status in (OnboardingStatus.offer_released, OnboardingStatus.offer_signed):
        emp.onboarding_status = OnboardingStatus.submitted
    return had


def require_three_day_notice(joining_date: date) -> None:
    """New-hire joining dates must be at least 3 days after today."""
    earliest = org_today() + timedelta(days=3)
    if joining_date < earliest:
        raise bad_request(
            "joining_too_soon",
            f"The joining date must be at least 3 days after today ({earliest.strftime('%d %b %Y')} or later).",
            {"date_of_joining": f"Choose {earliest.strftime('%d %b %Y')} or a later date (at least 3 days after today)."},
        )


def notify_offer_voided(db: Session, emp: Employee, new_date: date, actor_id: uuid.UUID) -> None:
    notif.notify(
        db,
        notif.active_user_id(emp),
        "onboarding_joining_date_changed",
        "onboarding",
        f"Your joining date is now {new_date.strftime('%d %b %Y')}. HR will send a revised offer letter.",
        link="/onboarding",
        entity=("employee", emp.id),
        actor_id=actor_id,
    )


def change_joining_date(
    db: Session,
    emp: Employee,
    new_date: date,
    note: str | None,
    actor: User,
    meta: RequestMeta,
) -> None:
    if actor.employee_id == emp.id:
        raise forbidden("self_change_not_allowed", "You can’t change your own onboarding.")
    if emp.onboarding_status in (OnboardingStatus.active, OnboardingStatus.cancelled):
        raise conflict("onboarding_closed", "The joining date can only be changed on an onboarding that isn’t yet active.")
    if not is_new_hire(emp):
        raise conflict("not_a_new_hire", "Only a new hire’s joining date can be changed here.")
    require_three_day_notice(new_date)
    if new_date == emp.date_of_joining:
        raise bad_request("same_date", "Choose a new joining date.",
                          {"date_of_joining": "That is already their joining date."})
    old_date = emp.date_of_joining
    emp.date_of_joining = new_date
    emp.probation_end_date = emp_service.probation_end_for(new_date)
    emp.probation_reminder_sent_at = None
    voided = void_offer_if_any(emp)
    if voided:
        notify_offer_voided(db, emp, new_date, actor.id)
    audit.record(
        db,
        "onboarding.joining_date_changed",
        actor_id=actor.id,
        meta=meta,
        entity_type="employee",
        entity_id=emp.id,
        details={
            "employee_id": emp.employee_code,
            "before": old_date.isoformat() if old_date else None,
            "after": new_date.isoformat(),
            "offer_voided": voided,
            "changes": [{"field": "Joining date", "before": old_date.isoformat() if old_date else None, "after": new_date.isoformat()}],
            **({"note": note} if note else {}),
        },
    )
    db.commit()


def cancel_onboarding(db: Session, emp: Employee, reason: str, actor: User, meta: RequestMeta) -> None:
    if actor.employee_id == emp.id:
        raise forbidden("self_change_not_allowed", "You can’t cancel your own onboarding.")
    if emp.onboarding_status == OnboardingStatus.active:
        raise conflict("already_active", "This person is already active. Start an exit instead.")
    if emp.onboarding_status == OnboardingStatus.cancelled:
        raise conflict("already_cancelled", "This onboarding has already been cancelled.")
    if not is_new_hire(emp):
        raise conflict("not_a_new_hire", "Only a new hire’s onboarding can be cancelled. Start an exit for current staff instead.")
    emp.offer_letter_id = None
    emp.signed_offer_id = None
    emp.offer_released_at = None
    emp.offer_signed_at = None
    emp.onboarding_status = OnboardingStatus.cancelled
    emp.employment_status = EmploymentStatus.exited
    emp.date_of_exit = None
    emp.onboarding_cancelled_at = _now()
    emp.onboarding_cancel_reason = reason
    if emp.user is not None:
        emp.user.is_active = False
        emp.user.token_version += 1
        revoke_all_refresh_tokens(db, emp.user.id)
    audit.record(
        db,
        "onboarding.cancelled",
        actor_id=actor.id,
        meta=meta,
        entity_type="employee",
        entity_id=emp.id,
        details={"employee_id": emp.employee_code, "reason": reason, "note": reason},
    )
    db.commit()


# ---------------------------------------------------------------- lists

def _is_overdue(emp: Employee, today: date) -> bool:
    return emp.onboarding_status in UNFINISHED and emp.date_of_joining is not None and emp.date_of_joining < today


def list_onboarding(db: Session, *, status: str | None, q: str | None) -> list[OnboardingListItem]:
    if status == "cancelled":
        stmt = select(Employee).where(Employee.onboarding_status == OnboardingStatus.cancelled)
    else:
        stmt = select(Employee).where(
            Employee.employment_status == EmploymentStatus.active,
            Employee.onboarding_status.not_in((OnboardingStatus.active, OnboardingStatus.cancelled)),
        )
        if status == "overdue":
            stmt = stmt.where(Employee.onboarding_status.in_(UNFINISHED), Employee.date_of_joining < org_today())
        elif status:
            stmt = stmt.where(Employee.onboarding_status == OnboardingStatus(status))
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(Employee.full_name).like(like), func.lower(Employee.employee_code).like(like)))
    stmt = stmt.order_by(Employee.onboarding_submitted_at.asc().nulls_last(), Employee.date_of_joining.asc().nulls_last())
    today = org_today()
    out = []
    for emp in db.scalars(stmt).unique().all():
        reqs = requirements(db, emp)
        items = checklist(emp, reqs)
        out.append(OnboardingListItem(
            **emp_service.to_list_item(emp, personal=True).model_dump(),
            onboarding_status=emp.onboarding_status.value,
            progress_done=sum(1 for i in items if i.done),
            progress_total=len(items),
            submitted_at=emp.onboarding_submitted_at,
            reminder_sent_at=emp.onboarding_reminder_sent_at,
            pending_documents=sum(1 for r in reqs for d in r.documents if d.review_status == "pending"),
            overdue=_is_overdue(emp, today),
        ))
    return out


def summary(db: Session) -> OnboardingSummary:
    base = select(func.count(Employee.id)).where(Employee.employment_status == EmploymentStatus.active)
    count = lambda *w: db.scalar(base.where(*w)) or 0  # noqa: E731
    cancelled_count = db.scalar(select(func.count(Employee.id)).where(Employee.onboarding_status == OnboardingStatus.cancelled)) or 0
    return OnboardingSummary(
        invited=count(Employee.onboarding_status == OnboardingStatus.invited),
        in_progress=count(Employee.onboarding_status == OnboardingStatus.in_progress),
        submitted=count(Employee.onboarding_status == OnboardingStatus.submitted),
        offer_released=count(Employee.onboarding_status == OnboardingStatus.offer_released),
        offer_signed=count(Employee.onboarding_status == OnboardingStatus.offer_signed),
        returned=count(Employee.onboarding_status == OnboardingStatus.returned),
        overdue=count(Employee.onboarding_status.in_(UNFINISHED), Employee.date_of_joining < org_today()),
        cancelled=cancelled_count,
    )


def _org_date_of(dt: datetime) -> date:
    offset = timedelta(minutes=get_settings().org_utc_offset_minutes)
    return (dt.astimezone(timezone.utc) + offset).date()


def process_cancelled_onboarding_retention(db: Session, today: date | None = None) -> tuple[list[OutgoingEmail], int]:
    """For cancelled onboardings: warn HR 2 days before (day 5) and delete uploaded documents 7 days after cancel.
    The Employee record (name, Employee ID, cancel reason, audit log) is kept so the Employee ID is never reused."""
    today = today or org_today()
    warn_emails: list[OutgoingEmail] = []
    purged_count = 0

    candidates = db.scalars(
        select(Employee.id).where(
            Employee.onboarding_status == OnboardingStatus.cancelled,
            Employee.onboarding_cancelled_at.is_not(None),
            Employee.onboarding_docs_purged_at.is_(None),
        )
    ).all()

    for emp_id in candidates:
        emp = db.scalar(select(Employee).where(Employee.id == emp_id).with_for_update(skip_locked=True, of=Employee))
        if (
            emp is None
            or emp.onboarding_status != OnboardingStatus.cancelled
            or emp.onboarding_cancelled_at is None
            or emp.onboarding_docs_purged_at is not None
        ):
            db.rollback()
            continue

        cancel_day = _org_date_of(emp.onboarding_cancelled_at)
        warn_day = cancel_day + timedelta(days=5)
        purge_day = cancel_day + timedelta(days=7)

        docs = db.scalars(
            select(EmployeeDocument).where(EmployeeDocument.employee_id == emp.id)
        ).all()
        active_docs = [d for d in docs if d.deleted_at is None]

        ready_to_purge = today >= purge_day and (
            not active_docs
            or (
                emp.onboarding_docs_warned_at is not None
                and today >= _org_date_of(emp.onboarding_docs_warned_at) + timedelta(days=2)
            )
        )

        if ready_to_purge:
            keys_to_delete = [d.storage_key for d in docs if d.storage_key]
            now = _now()
            for d in active_docs:
                d.deleted_at = now
            emp.onboarding_docs_purged_at = now
            audit.record(
                db,
                "onboarding.documents.purged",
                actor_id=None,
                entity_type="employee",
                entity_id=emp.id,
                details={
                    "employee_id": emp.employee_code,
                    "deleted_count": len(keys_to_delete),
                    "cancelled_on": cancel_day.isoformat(),
                },
            )
            db.commit()
            for key in keys_to_delete:
                storage.delete(key)
            purged_count += 1
        elif today >= warn_day and emp.onboarding_docs_warned_at is None and active_docs:
            hr_users = notif.users_with_permission(db, "onboarding.manage", exclude_employee_id=emp.id)
            if not hr_users:
                db.rollback()
                continue
            offset = timedelta(minutes=get_settings().org_utc_offset_minutes)
            emp.onboarding_docs_warned_at = datetime.combine(today, time(12, 0), tzinfo=timezone.utc) - offset
            effective_purge_day = max(purge_day, today + timedelta(days=2))
            for hr_user in hr_users:
                hr_emp = hr_user.employee
                warn_emails.append(
                    queue_email(
                        db,
                        to=hr_emp.work_email or hr_emp.personal_email,
                        template="onboarding_docs_purge_warning",
                        context={
                            "full_name": hr_emp.full_name,
                            "employee_name": emp.full_name,
                            "employee_code": emp.employee_code,
                            "cancelled_date": cancel_day.strftime("%d %b %Y"),
                            "purge_date": effective_purge_day.strftime("%d %b %Y"),
                            "reason": emp.onboarding_cancel_reason or "Not specified",
                            "link": f"{get_settings().frontend_url}/hr/onboarding/{emp.id}",
                        },
                        related_user_id=hr_user.id,
                    )
                )
            audit.record(
                db,
                "onboarding.documents.purge_warned",
                actor_id=None,
                entity_type="employee",
                entity_id=emp.id,
                details={
                    "employee_id": emp.employee_code,
                    "purge_on": effective_purge_day.isoformat(),
                    "document_count": len(active_docs),
                },
            )
            db.commit()
        else:
            db.rollback()

    return warn_emails, purged_count


# ---------------------------------------------------------------- the single reminder

def send_due_reminders(db: Session, today: date | None = None) -> list[OutgoingEmail]:
    """Send the one reminder to everyone whose reminder date has arrived. Safe to run often and in parallel."""
    today = today or org_today()
    offset = settings_service.get(db, "onboarding")["reminder_offset_days"]
    latest_joining = today - timedelta(days=offset)  # joining + offset <= today
    candidates = db.scalars(
        select(Employee.id).where(
            Employee.employment_status == EmploymentStatus.active,
            Employee.onboarding_status.in_(UNFINISHED),
            Employee.onboarding_reminder_sent_at.is_(None),
            Employee.date_of_joining.is_not(None),
            Employee.date_of_joining <= latest_joining,
        )
    ).all()
    sent: list[OutgoingEmail] = []
    for emp_id in candidates:
        emp = db.scalar(select(Employee).where(Employee.id == emp_id).with_for_update(skip_locked=True, of=Employee))
        if emp is None or emp.onboarding_reminder_sent_at is not None or emp.onboarding_status not in UNFINISHED:
            db.rollback()
            continue
        emp.onboarding_reminder_sent_at = _now()
        sent.append(_email(db, emp, "onboarding_reminder", joining=emp.date_of_joining.strftime("%d %b %Y")))
        audit.record(db, "onboarding.reminder.sent", actor_id=None, entity_type="employee", entity_id=emp.id,
                     details={"employee_id": emp.employee_code})
        db.commit()
    return sent


def send_due_probation_reminders(db: Session, today: date | None = None) -> list[OutgoingEmail]:
    """Send HR one email 7 days before an employee's 3-month probation ends, to confirm the employee."""
    today = today or org_today()
    window_end = today + timedelta(days=7)
    window_start = today - timedelta(days=7)
    candidates = db.scalars(
        select(Employee.id).where(
            Employee.employment_status == EmploymentStatus.active,
            Employee.onboarding_status == OnboardingStatus.active,
            Employee.probation_reminder_sent_at.is_(None),
            Employee.probation_end_date.is_not(None),
            Employee.probation_end_date <= window_end,
            Employee.probation_end_date >= window_start,
        )
    ).all()
    sent: list[OutgoingEmail] = []
    for emp_id in candidates:
        emp = db.scalar(select(Employee).where(Employee.id == emp_id).with_for_update(skip_locked=True, of=Employee))
        if (
            emp is None
            or emp.probation_reminder_sent_at is not None
            or emp.probation_end_date is None
            or emp.onboarding_status != OnboardingStatus.active
            or emp.employment_status != EmploymentStatus.active
        ):
            db.rollback()
            continue
        hr_users = notif.users_with_permission(db, "onboarding.manage", exclude_employee_id=emp.id)
        if not hr_users:
            db.rollback()
            continue
        emp.probation_reminder_sent_at = _now()
        for hr_user in hr_users:
            hr_emp = hr_user.employee
            sent.append(
                queue_email(
                    db,
                    to=hr_emp.work_email or hr_emp.personal_email,
                    template="onboarding_probation_ending",
                    context={
                        "full_name": hr_emp.full_name,
                        "employee_name": emp.full_name,
                        "employee_code": emp.employee_code,
                        "joining_date": emp.date_of_joining.strftime("%d %b %Y") if emp.date_of_joining else "Not set",
                        "probation_end": emp.probation_end_date.strftime("%d %b %Y"),
                        "link": f"{get_settings().frontend_url}/hr/employees/{emp.id}",
                    },
                    related_user_id=hr_user.id,
                )
            )
        audit.record(
            db,
            "onboarding.probation_reminder.sent",
            actor_id=None,
            entity_type="employee",
            entity_id=emp.id,
            details={"employee_id": emp.employee_code, "probation_end_date": emp.probation_end_date.isoformat()},
        )
        db.commit()
    return sent

