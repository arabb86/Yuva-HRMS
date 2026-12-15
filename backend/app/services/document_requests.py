"""Document requests (decided 15 Dec 2026).

HR no longer uploads files for an employee. Instead:
- HR deletes a document (with a reason): the file is deleted permanently, SharePoint included, and the employee is
  asked to upload a new one.
- HR asks for a document the employee never uploaded (a document type, with a reason).
The employee uploads against their own open request; the file waits as "pending" until HR verifies it (request done)
or rejects it (the file is deleted and the request goes back to the employee with HR's note).

Only for current employees who have finished onboarding. During onboarding, documents are reviewed on the onboarding
page. System letters (offer letter, signed offer, relieving and experience letter) can't be deleted.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import storage
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.models import (
    DocumentCategory,
    DocumentRequest,
    DocumentRequestStatus,
    DocumentType,
    Employee,
    EmployeeDocument,
    EmploymentStatus,
    OnboardingStatus,
    ReviewStatus,
    User,
)
from app.schemas.employees import DocumentRequestOut
from app.services import audit
from app.services import employees as emp_service
from app.services import notifications as notif
from app.services.audit import RequestMeta
from app.services.email import OutgoingEmail, queue_email

SYSTEM_LETTERS = {DocumentCategory.offer_letter, DocumentCategory.exit_letter}
OPEN = (DocumentRequestStatus.open, DocumentRequestStatus.uploaded)
MY_DOCUMENTS = "/me/profile?tab=documents"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _not_self(actor: User, emp: Employee) -> None:
    if actor.employee_id == emp.id:
        raise forbidden("self_change_not_allowed", "You can’t do this for your own documents.")


def _current(emp: Employee) -> None:
    if emp.employment_status != EmploymentStatus.active:
        raise conflict("not_active", "This person no longer works here, so their documents can’t be changed.")
    if emp.onboarding_status != OnboardingStatus.active:
        raise conflict("in_onboarding", "This person is still in onboarding. Review their documents on the onboarding page.")


def _open_request(db: Session, emp: Employee, title: str) -> DocumentRequest | None:
    return db.scalar(select(DocumentRequest).where(
        DocumentRequest.employee_id == emp.id, DocumentRequest.status.in_(OPEN),
        DocumentRequest.title.ilike(title)))


def _get(db: Session, emp: Employee, request_id: uuid.UUID) -> DocumentRequest:
    req = db.get(DocumentRequest, request_id)
    if req is None or req.employee_id != emp.id:
        raise not_found("Request not found.")
    return req


def _delete_file(db: Session, doc: EmployeeDocument) -> None:
    """File first, then the row: if SharePoint refuses, nothing changes and HR can try again."""
    try:
        storage.delete_permanently(doc.storage_key)
    except storage.StorageUnavailable:
        raise emp_service.storage_unavailable(saving=True) from None
    db.delete(doc)


def _email(db: Session, emp: Employee, template: str, **ctx) -> OutgoingEmail:
    return queue_email(db, to=emp.personal_email, template=template,
                       context={"full_name": emp.full_name, "employee_code": emp.employee_code, **ctx},
                       related_user_id=emp.user.id if emp.user else None)


def _ask(db: Session, emp: Employee, req: DocumentRequest, actor: User) -> OutgoingEmail:
    """Email and notify the employee that HR wants a (new) file."""
    notif.notify(db, notif.active_user_id(emp), "document_requested", "documents",
                 f"HR asked you to upload your {req.title}", link=MY_DOCUMENTS, entity=("employee", emp.id), actor_id=actor.id)
    return _email(db, emp, "document_requested", title=req.title, reason=req.reason)


def delete_and_request(db: Session, emp: Employee, doc_id: uuid.UUID, reason: str, actor: User,
                       meta: RequestMeta) -> OutgoingEmail | None:
    _not_self(actor, emp)
    doc = emp_service._get_document(db, emp, doc_id)
    if doc.category in SYSTEM_LETTERS:
        raise conflict("system_letter", "Letters issued by the company can’t be deleted.")
    pending = db.scalar(select(DocumentRequest).where(DocumentRequest.document_id == doc.id,
                                                      DocumentRequest.status == DocumentRequestStatus.uploaded))
    if pending is not None:
        raise conflict("awaiting_review", "This is a new upload waiting for you. Verify or reject it instead.")
    _current(emp)
    title, category, type_id = doc.title, doc.category, doc.document_type_id
    _delete_file(db, doc)
    audit.record(db, "employee.document.deleted", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "title": title, "reason": reason})
    out = None
    if _open_request(db, emp, title) is None:  # already asked for this one: don't ask twice
        req = DocumentRequest(employee_id=emp.id, document_type_id=type_id, category=category, title=title, reason=reason,
                              status=DocumentRequestStatus.open, requested_by_id=actor.id)
        db.add(req)
        db.flush()
        audit.record(db, "employee.document.requested", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                     details={"employee_id": emp.employee_code, "title": title, "reason": reason})
        out = _ask(db, emp, req, actor)
    db.commit()
    return out


def request_document(db: Session, emp: Employee, document_type_id: uuid.UUID, reason: str, actor: User,
                     meta: RequestMeta) -> OutgoingEmail:
    _not_self(actor, emp)
    _current(emp)
    dtype = db.get(DocumentType, document_type_id)
    if dtype is None or not dtype.is_active:
        raise not_found("Document type not found.")
    if dtype.category in SYSTEM_LETTERS:
        raise conflict("system_letter", "Letters are issued by the company, not uploaded by the employee.")
    if _open_request(db, emp, dtype.name) is not None:
        raise conflict("already_requested", f"{emp.full_name} has already been asked for their {dtype.name}.")
    req = DocumentRequest(employee_id=emp.id, document_type_id=dtype.id, category=dtype.category, title=dtype.name,
                          reason=reason, status=DocumentRequestStatus.open, requested_by_id=actor.id)
    db.add(req)
    db.flush()
    audit.record(db, "employee.document.requested", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "title": dtype.name, "reason": reason})
    out = _ask(db, emp, req, actor)
    db.commit()
    return out


def cancel(db: Session, emp: Employee, request_id: uuid.UUID, actor: User, meta: RequestMeta) -> None:
    _not_self(actor, emp)
    req = _get(db, emp, request_id)
    if req.status != DocumentRequestStatus.open:
        raise conflict("not_open", "Only a request still waiting for the employee can be cancelled. Verify or reject the upload instead.")
    req.status = DocumentRequestStatus.cancelled
    req.closed_by_id, req.closed_at = actor.id, _now()
    notif.notify(db, notif.active_user_id(emp), "document_request_cancelled", "documents",
                 f"HR no longer needs your {req.title}", link=MY_DOCUMENTS, entity=("employee", emp.id), actor_id=actor.id)
    audit.record(db, "employee.document.request_cancelled", actor_id=actor.id, meta=meta, entity_type="employee",
                 entity_id=emp.id, details={"employee_id": emp.employee_code, "title": req.title})
    db.commit()


def upload(db: Session, emp: Employee, request_id: uuid.UUID, *, data: bytes, filename: str | None, actor: User,
           meta: RequestMeta) -> None:
    """The employee uploads against their own open request. The caller has checked emp is the actor's own record."""
    req = _get(db, emp, request_id)
    if req.status != DocumentRequestStatus.open:
        raise conflict("not_open", "This request isn’t waiting for a file.")
    doc = emp_service.upload_document(db, emp, data=data, filename=filename, category=req.category, title=req.title, actor=actor,
                                      meta=meta, document_type_id=req.document_type_id, review_status=ReviewStatus.pending)
    req.status, req.document_id, req.uploaded_at = DocumentRequestStatus.uploaded, doc.id, _now()
    hr = notif.users_with_permission(db, "employees.write", exclude_employee_id=emp.id)
    notif.notify_many(db, [u.id for u in hr], "document_uploaded", "documents", f"{emp.full_name} uploaded a new {req.title}",
                      link=f"/hr/employees/{emp.id}?tab=documents", entity=("employee", emp.id), actor_id=actor.id)
    db.commit()


def review(db: Session, emp: Employee, request_id: uuid.UUID, status: str, note: str | None, actor: User,
           meta: RequestMeta) -> OutgoingEmail | None:
    _not_self(actor, emp)
    req = _get(db, emp, request_id)
    if req.status != DocumentRequestStatus.uploaded or req.document_id is None:
        raise conflict("nothing_to_review", "There’s no new upload to review.")
    doc = db.get(EmployeeDocument, req.document_id)
    if status == "verified":
        doc.review_status, doc.reviewed_by_id, doc.reviewed_at = ReviewStatus.verified, actor.id, _now()
        req.status, req.closed_by_id, req.closed_at = DocumentRequestStatus.done, actor.id, _now()
        notif.notify(db, notif.active_user_id(emp), "document_verified", "documents", f"HR accepted your {req.title}",
                     link=MY_DOCUMENTS, entity=("employee", emp.id), actor_id=actor.id)
        audit.record(db, "employee.document.verified", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                     details={"employee_id": emp.employee_code, "title": req.title})
        db.commit()
        return None
    if not note or len(note) < 3:
        raise bad_request("note_required", "Say what’s wrong so they can fix it.", {"note": "Add a short reason."})
    _delete_file(db, doc)
    req.status, req.document_id, req.uploaded_at, req.reason = DocumentRequestStatus.open, None, None, note
    audit.record(db, "employee.document.rejected", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "title": req.title, "note": note})
    out = _ask(db, emp, req, actor)
    db.commit()
    return out


def _out(req: DocumentRequest) -> DocumentRequestOut:
    return DocumentRequestOut(
        id=req.id, employee_id=req.employee_id, employee_code=req.employee.employee_code, full_name=req.employee.full_name,
        title=req.title, category=req.category, reason=req.reason, status=req.status.value, requested_at=req.created_at,
        uploaded_at=req.uploaded_at, document_id=req.document_id)


def open_for(db: Session, emp: Employee) -> list[DocumentRequestOut]:
    rows = db.scalars(select(DocumentRequest).where(DocumentRequest.employee_id == emp.id, DocumentRequest.status.in_(OPEN))
                      .order_by(DocumentRequest.created_at)).unique().all()
    return [_out(r) for r in rows]


def all_open(db: Session) -> list[DocumentRequestOut]:
    """For HR's Home: every request still waiting on an employee or on HR, current staff only."""
    rows = db.scalars(select(DocumentRequest).join(Employee, Employee.id == DocumentRequest.employee_id)
                      .where(DocumentRequest.status.in_(OPEN), Employee.employment_status == EmploymentStatus.active)
                      .order_by(DocumentRequest.created_at)).unique().all()
    return [_out(r) for r in rows]
