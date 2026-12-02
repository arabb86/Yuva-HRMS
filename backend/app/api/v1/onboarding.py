import uuid
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import current_user_onboarding, require, require_any
from app.core.errors import bad_request
from app.models import User
from app.schemas.employees import EmergencyContactsIn
from app.schemas.onboarding import (
    DocumentReviewIn,
    DocumentTypeIn,
    DocumentTypeOut,
    DocumentTypePatch,
    JoiningDateIn,
    NoteIn,
    OfferSignatoryOut,
    OnboardingListItem,
    OnboardingSelfIn,
    OnboardingSettings,
    OnboardingSummary,
    OnboardingView,
    OptionalNoteIn,
    RoleChoice,
    RolesIn,
)
from app.services import employees as emp_service
from app.services import onboarding as svc
from app.services import settings as settings_service
from app.services import users as user_service
from app.services.audit import RequestMeta
from app.services.email import deliver

router = APIRouter(tags=["onboarding"])


def _me(db: Session, user: User):
    return emp_service.get_visible(db, user, user.employee_id)


async def _read_upload(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise bad_request("file_too_large", "The file is too large.", {"file": f"Files can be up to {get_settings().max_upload_mb} MB."})
    return data


# ---------------------------------------------------------------- the new hire

@router.get("/onboarding/me", response_model=OnboardingView)
def my_onboarding(user: User = Depends(current_user_onboarding), db: Session = Depends(get_db)):
    emp, rel = _me(db, user)
    return svc.view(db, emp, user, rel)


@router.patch("/onboarding/me", response_model=OnboardingView)
def save_my_onboarding(body: OnboardingSelfIn, request: Request, user: User = Depends(current_user_onboarding),
                       db: Session = Depends(get_db)):
    emp, rel = _me(db, user)
    svc.save_self(db, emp, body, user, RequestMeta.from_request(request))
    db.refresh(emp)
    return svc.view(db, emp, user, rel)


@router.put("/onboarding/me/emergency-contacts", response_model=OnboardingView)
def save_my_contacts(body: EmergencyContactsIn, request: Request, user: User = Depends(current_user_onboarding),
                     db: Session = Depends(get_db)):
    emp, rel = _me(db, user)
    svc.set_emergency_self(db, emp, body.contacts, user, RequestMeta.from_request(request))
    return svc.view(db, emp, user, rel)


@router.post("/onboarding/me/documents", response_model=OnboardingView, status_code=status.HTTP_201_CREATED)
async def upload_my_document(request: Request, file: UploadFile = File(...), document_type_id: uuid.UUID = Form(...),
                             user: User = Depends(current_user_onboarding), db: Session = Depends(get_db)):
    emp, rel = _me(db, user)
    data = await _read_upload(file)
    svc.upload_self(db, emp, data=data, filename=file.filename, type_id=document_type_id, actor=user,
                    meta=RequestMeta.from_request(request))
    return svc.view(db, emp, user, rel)


@router.delete("/onboarding/me/documents/{doc_id}", response_model=OnboardingView)
def remove_my_document(doc_id: uuid.UUID, request: Request, user: User = Depends(current_user_onboarding),
                       db: Session = Depends(get_db)):
    emp, rel = _me(db, user)
    svc.remove_self(db, emp, doc_id, user, RequestMeta.from_request(request))
    return svc.view(db, emp, user, rel)


@router.get("/onboarding/me/documents/{doc_id}/download")
def download_my_document(doc_id: uuid.UUID, request: Request, user: User = Depends(current_user_onboarding),
                         db: Session = Depends(get_db)):
    emp, _ = _me(db, user)
    doc, data = emp_service.download_document(db, emp, doc_id, user, RequestMeta.from_request(request))
    return Response(content=data, media_type=doc.content_type, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(doc.original_filename)}",
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/onboarding/me/submit", response_model=OnboardingView)
def submit_my_onboarding(request: Request, user: User = Depends(current_user_onboarding), db: Session = Depends(get_db)):
    emp, rel = _me(db, user)
    svc.submit(db, emp, user, RequestMeta.from_request(request))
    return svc.view(db, emp, user, rel)


@router.post("/onboarding/me/signed-offer", response_model=OnboardingView, status_code=status.HTTP_201_CREATED)
async def upload_my_signed_offer(request: Request, background: BackgroundTasks, file: UploadFile = File(...),
                                 user: User = Depends(current_user_onboarding), db: Session = Depends(get_db)):
    """The new hire sends back the offer letter, signed (19 Nov 2026)."""
    emp, rel = _me(db, user)
    data = await _read_upload(file)
    if (mail := svc.upload_signed_offer(db, emp, data=data, filename=file.filename, actor=user, meta=RequestMeta.from_request(request))) is not None:
        background.add_task(deliver, mail)
    return svc.view(db, emp, user, rel)


# ---------------------------------------------------------------- HR

@router.get("/onboarding", response_model=list[OnboardingListItem])
def onboarding_list(
    status_filter: str | None = Query(
        default=None, alias="status",
        pattern="^(invited|in_progress|submitted|offer_released|offer_signed|returned|overdue|cancelled)$"),
    q: str | None = Query(default=None, max_length=100),
    _: User = Depends(require("onboarding.manage")),
    db: Session = Depends(get_db),
):
    return svc.list_onboarding(db, status=status_filter, q=q)


@router.get("/onboarding/summary", response_model=OnboardingSummary)
def onboarding_summary(_: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    return svc.summary(db)


@router.get("/onboarding/settings", response_model=OnboardingSettings)
def get_onboarding_settings(_: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    return OnboardingSettings(**settings_service.get(db, "onboarding"))


@router.put("/onboarding/settings", response_model=OnboardingSettings)
def put_onboarding_settings(body: OnboardingSettings, request: Request, actor: User = Depends(require("onboarding.manage")),
                            db: Session = Depends(get_db)):
    return OnboardingSettings(**settings_service.put(db, "onboarding", body.model_dump(), actor, RequestMeta.from_request(request)))


@router.get("/onboarding/offer-signatory", response_model=OfferSignatoryOut)
def get_offer_signatory(_: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    return svc.get_offer_signatory(db)


@router.put("/onboarding/offer-signatory", response_model=OfferSignatoryOut)
async def put_offer_signatory(
    request: Request,
    director_name: str = Form(...),
    director_designation: str = Form(...),
    signature: UploadFile | None = File(default=None),
    actor: User = Depends(require("onboarding.manage")),
    db: Session = Depends(get_db),
):
    sig_data = await _read_upload(signature) if signature is not None else None
    return svc.set_offer_signatory(
        db,
        director_name=director_name,
        director_designation=director_designation,
        signature_data=sig_data,
        actor=actor,
        meta=RequestMeta.from_request(request),
    )


@router.get("/onboarding/offer-signatory/signature")
def get_offer_signature(_: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    data, media_type = svc.read_offer_signature(db)
    return Response(content=data, media_type=media_type, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/onboarding/roles", response_model=list[RoleChoice])
def assignable_roles(_: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    """Roles HR can give a new hire (23 Nov 2026): every role except the System Admin's and roles that manage users."""
    return [RoleChoice(code=r.code, name=r.name, description=r.description) for r in user_service.hr_assignable_roles(db)]


@router.get("/document-types", response_model=list[DocumentTypeOut])
def document_types(include_inactive: bool = True, _: User = Depends(require_any("onboarding.manage", "employees.read")),
                   db: Session = Depends(get_db)):
    return svc.list_document_types(db, active_only=not include_inactive)


@router.post("/document-types", response_model=DocumentTypeOut, status_code=status.HTTP_201_CREATED)
def create_document_type(body: DocumentTypeIn, request: Request, actor: User = Depends(require("onboarding.manage")),
                         db: Session = Depends(get_db)):
    return svc.create_document_type(db, body, actor, RequestMeta.from_request(request))


@router.patch("/document-types/{type_id}", response_model=DocumentTypeOut)
def update_document_type(type_id: uuid.UUID, body: DocumentTypePatch, request: Request,
                         actor: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    return svc.patch_document_type(db, type_id, body, actor, RequestMeta.from_request(request))


def _hr_target(db: Session, actor: User, employee_id: uuid.UUID):
    emp, rel = emp_service.get_visible(db, actor, employee_id)
    return emp, rel


@router.get("/onboarding/{employee_id}", response_model=OnboardingView)
def onboarding_detail(employee_id: uuid.UUID, actor: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    emp, rel = _hr_target(db, actor, employee_id)
    return svc.view(db, emp, actor, rel)


@router.post("/onboarding/{employee_id}/documents/{doc_id}/review", response_model=OnboardingView)
def review_document(employee_id: uuid.UUID, doc_id: uuid.UUID, body: DocumentReviewIn, request: Request,
                    actor: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    emp, rel = _hr_target(db, actor, employee_id)
    svc.review_document(db, emp, doc_id, body.status, body.note, actor, RequestMeta.from_request(request))
    return svc.view(db, emp, actor, rel)


@router.post("/onboarding/{employee_id}/return", response_model=OnboardingView)
def return_onboarding(employee_id: uuid.UUID, body: NoteIn, request: Request, background: BackgroundTasks,
                      actor: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    emp, rel = _hr_target(db, actor, employee_id)
    background.add_task(deliver, svc.return_for_changes(db, emp, body.note, actor, RequestMeta.from_request(request)))
    return svc.view(db, emp, actor, rel)


@router.post("/onboarding/{employee_id}/activate", response_model=OnboardingView)
def activate_onboarding(employee_id: uuid.UUID, request: Request, background: BackgroundTasks,
                        actor: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    emp, rel = _hr_target(db, actor, employee_id)
    for email in svc.activate(db, emp, actor, RequestMeta.from_request(request)):
        background.add_task(deliver, email)
    return svc.view(db, emp, actor, rel)


@router.put("/onboarding/{employee_id}/roles", response_model=OnboardingView)
def set_onboarding_roles(employee_id: uuid.UUID, body: RolesIn, request: Request,
                         actor: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    """HR changes a new hire's roles; refused once onboarding is complete (then it's the System Admin's job)."""
    emp, rel = _hr_target(db, actor, employee_id)
    user_service.set_roles_in_onboarding(db, emp, body.roles, actor, RequestMeta.from_request(request))
    return svc.view(db, emp, actor, rel)


@router.get("/onboarding/{employee_id}/offer-preview")
def preview_offer(employee_id: uuid.UUID, actor: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    """The offer letter as it would go out today, for HR to check before releasing. Nothing is saved or sent."""
    emp, _ = _hr_target(db, actor, employee_id)
    data, filename = svc.preview_offer(db, emp)
    return Response(content=data, media_type="application/pdf", headers={
        "Content-Disposition": f"inline; filename*=UTF-8''{quote(filename)}", "Cache-Control": "no-store"})


@router.post("/onboarding/{employee_id}/release-offer", response_model=OnboardingView)
def release_offer(employee_id: uuid.UUID, request: Request, background: BackgroundTasks,
                  actor: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    emp, rel = _hr_target(db, actor, employee_id)
    background.add_task(deliver, svc.release_offer(db, emp, actor, RequestMeta.from_request(request)))
    return svc.view(db, emp, actor, rel)


@router.post("/onboarding/{employee_id}/return-signed-offer", response_model=OnboardingView)
def return_signed_offer(employee_id: uuid.UUID, body: NoteIn, request: Request, background: BackgroundTasks,
                        actor: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    emp, rel = _hr_target(db, actor, employee_id)
    background.add_task(deliver, svc.return_signed_offer(db, emp, body.note, actor, RequestMeta.from_request(request)))
    return svc.view(db, emp, actor, rel)


@router.post("/onboarding/{employee_id}/flag", response_model=OnboardingView)
def flag_onboarding(employee_id: uuid.UUID, body: OptionalNoteIn, request: Request, background: BackgroundTasks,
                    actor: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    emp, rel = _hr_target(db, actor, employee_id)
    background.add_task(deliver, svc.flag(db, emp, body.note, actor, RequestMeta.from_request(request)))
    return svc.view(db, emp, actor, rel)


@router.post("/onboarding/{employee_id}/resend-invite", response_model=OnboardingView)
def resend_onboarding_invite(employee_id: uuid.UUID, request: Request, background: BackgroundTasks,
                             actor: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    emp, rel = _hr_target(db, actor, employee_id)
    background.add_task(deliver, svc.resend_invite(db, emp, actor, RequestMeta.from_request(request)))
    return svc.view(db, emp, actor, rel)


@router.post("/onboarding/{employee_id}/change-joining-date", response_model=OnboardingView)
def change_joining_date(employee_id: uuid.UUID, body: JoiningDateIn, request: Request,
                        actor: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    emp, rel = _hr_target(db, actor, employee_id)
    svc.change_joining_date(db, emp, body.date_of_joining, body.note, actor, RequestMeta.from_request(request))
    return svc.view(db, emp, actor, rel)


@router.post("/onboarding/{employee_id}/cancel", response_model=OnboardingView)
def cancel_onboarding(employee_id: uuid.UUID, body: NoteIn, request: Request,
                      actor: User = Depends(require("onboarding.manage")), db: Session = Depends(get_db)):
    emp, rel = _hr_target(db, actor, employee_id)
    svc.cancel_onboarding(db, emp, body.note, actor, RequestMeta.from_request(request))
    return svc.view(db, emp, actor, rel)
