import uuid
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import current_user, require
from app.core.errors import not_found
from app.models import User
from app.schemas.offboarding import (
    BuyoutDecisionIn,
    CancelIn,
    ExitAcceptIn,
    ExitListItem,
    ExitOut,
    ExitStartIn,
    ExitSummary,
    ExitUpdateIn,
    OffboardingSettingsOut,
    OffboardingSettingsPatch,
    ResignationIn,
    TemplateItemIn,
    TemplateItemOut,
    TemplateItemPatch,
    TickIn,
    WithdrawDecisionIn,
    WithdrawRequestIn,
)
from app.services import offboarding as svc
from app.services import settings as settings_svc
from app.services.audit import RequestMeta
from app.services.email import deliver

router = APIRouter(tags=["offboarding"])


def _out(db: Session, case, user: User) -> ExitOut:
    db.refresh(case)
    return svc.to_out(db, case, user, svc.relation(user, case))


# ---------------------------------------------------------------- the employee

@router.get("/me/exit", response_model=ExitOut | None)
def my_exit(user: User = Depends(current_user), db: Session = Depends(get_db)):
    case = svc.my_open_exit(db, user)
    return svc.to_out(db, case, user, "self") if case else None


@router.post("/me/resignation", response_model=ExitOut, status_code=status.HTTP_201_CREATED)
def submit_resignation(body: ResignationIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    case = svc.resign(db, user, body.requested_last_day, body.reason, RequestMeta.from_request(request))
    return _out(db, case, user)


@router.post("/me/resignation/withdraw", status_code=status.HTTP_204_NO_CONTENT)
def withdraw_resignation(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    case = svc.my_open_exit(db, user)
    if case is None:
        raise not_found("You have no resignation in progress.")
    svc.withdraw(db, case, user, RequestMeta.from_request(request))


@router.post("/me/resignation/request-withdraw", response_model=ExitOut)
def request_withdraw_resignation(body: WithdrawRequestIn, request: Request, user: User = Depends(current_user),
                                 db: Session = Depends(get_db)):
    case = svc.my_open_exit(db, user)
    if case is None:
        raise not_found("You have no exit in progress.")
    svc.request_withdraw(db, case, user, body.reason, RequestMeta.from_request(request))
    return _out(db, case, user)


# ---------------------------------------------------------------- HR lists and settings

@router.get("/offboarding/settings", response_model=OffboardingSettingsOut)
def get_offboarding_settings(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return OffboardingSettingsOut(**settings_svc.get(db, "offboarding"))


@router.patch("/offboarding/settings", response_model=OffboardingSettingsOut)
def update_offboarding_settings(body: OffboardingSettingsPatch, request: Request,
                                actor: User = Depends(require("offboarding.manage")), db: Session = Depends(get_db)):
    current = settings_svc.get(db, "offboarding")
    changes = body.model_dump(exclude_none=True, mode="json")  # only what was sent; the rest is kept
    return OffboardingSettingsOut(**settings_svc.put(db, "offboarding", {**current, **changes},
                                                      actor, RequestMeta.from_request(request)))


@router.get("/exits", response_model=list[ExitListItem])
def exits(
    status_filter: str | None = Query(default=None, alias="status", pattern="^(requested|scheduled|completed|cancelled|letters)$"),
    q: str | None = Query(default=None, max_length=100),
    _: User = Depends(require("offboarding.manage")),
    db: Session = Depends(get_db),
):
    return svc.list_exits(db, status=status_filter, q=q)


@router.get("/exits/summary", response_model=ExitSummary)
def exits_summary(_: User = Depends(require("offboarding.manage")), db: Session = Depends(get_db)):
    return svc.summary(db)


@router.get("/exit-checklist", response_model=list[TemplateItemOut])
def checklist_template(_: User = Depends(require("offboarding.manage")), db: Session = Depends(get_db)):
    return svc.list_template(db)


@router.post("/exit-checklist", response_model=TemplateItemOut, status_code=status.HTTP_201_CREATED)
def add_checklist_item(body: TemplateItemIn, request: Request, actor: User = Depends(require("offboarding.manage")),
                       db: Session = Depends(get_db)):
    return svc.create_template_item(db, body, actor, RequestMeta.from_request(request))


@router.patch("/exit-checklist/{item_id}", response_model=TemplateItemOut)
def edit_checklist_item(item_id: uuid.UUID, body: TemplateItemPatch, request: Request,
                        actor: User = Depends(require("offboarding.manage")), db: Session = Depends(get_db)):
    return svc.patch_template_item(db, item_id, body, actor, RequestMeta.from_request(request))


@router.post("/exits", response_model=ExitOut, status_code=status.HTTP_201_CREATED)
def start_exit(body: ExitStartIn, request: Request, actor: User = Depends(require("offboarding.manage")),
               db: Session = Depends(get_db)):
    case = svc.start_exit(db, body, actor, RequestMeta.from_request(request))
    return _out(db, case, actor)


# ---------------------------------------------------------------- one exit (HR, the employee)

@router.get("/employees/{employee_id}/exit", response_model=ExitOut | None)
def exit_for_employee(employee_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    case = svc.exit_for_employee(db, employee_id)
    if case is None:
        return None
    rel = svc.relation(user, case)
    if rel is None:
        raise not_found("Exit not found.")
    return svc.to_out(db, case, user, rel)


@router.get("/exits/{case_id}", response_model=ExitOut)
def get_exit(case_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    case, rel = svc.get_visible(db, user, case_id)
    return svc.to_out(db, case, user, rel)


@router.post("/exits/{case_id}/buyout", response_model=ExitOut)
def decide_buyout(case_id: uuid.UUID, body: BuyoutDecisionIn, request: Request, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    case, rel = svc.get_visible(db, user, case_id)
    svc.decide_buyout(db, case, rel, body.approved, user, RequestMeta.from_request(request))
    return _out(db, case, user)


@router.post("/exits/{case_id}/withdraw-decision", response_model=ExitOut)
def decide_withdraw(case_id: uuid.UUID, body: WithdrawDecisionIn, request: Request, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    case, rel = svc.get_visible(db, user, case_id)
    svc.decide_withdraw(db, case, rel, body.approved, body.reason, user, RequestMeta.from_request(request))
    return _out(db, case, user)


@router.post("/exits/{case_id}/accept", response_model=ExitOut)
def accept_resignation(case_id: uuid.UUID, body: ExitAcceptIn, request: Request, background: BackgroundTasks,
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    case, rel = svc.get_visible(db, user, case_id)
    mail = svc.accept(db, case, rel, body.last_working_day, body.notice_given_on, user, RequestMeta.from_request(request))
    if mail:
        background.add_task(deliver, mail)
    return _out(db, case, user)


@router.patch("/exits/{case_id}", response_model=ExitOut)
def update_exit(case_id: uuid.UUID, body: ExitUpdateIn, request: Request, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    case, rel = svc.get_visible(db, user, case_id)
    svc.update(db, case, rel, body, user, RequestMeta.from_request(request))
    return _out(db, case, user)


@router.post("/exits/{case_id}/cancel", response_model=ExitOut)
def cancel_exit(case_id: uuid.UUID, body: CancelIn, request: Request, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    case, rel = svc.get_visible(db, user, case_id)
    svc.cancel(db, case, rel, body.reason, user, RequestMeta.from_request(request))
    return _out(db, case, user)


@router.post("/exits/{case_id}/complete", response_model=ExitOut)
def complete_exit(case_id: uuid.UUID, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    case, rel = svc.get_visible(db, user, case_id)
    svc.complete(db, case, rel, user, RequestMeta.from_request(request))
    return _out(db, case, user)


@router.patch("/exits/{case_id}/items/{item_id}", response_model=ExitOut)
def tick_item(case_id: uuid.UUID, item_id: uuid.UUID, body: TickIn, request: Request, user: User = Depends(current_user),
              db: Session = Depends(get_db)):
    case, rel = svc.get_visible(db, user, case_id)
    svc.tick(db, case, rel, item_id, body.done, body.note, user, RequestMeta.from_request(request))
    return _out(db, case, user)


@router.post("/exits/{case_id}/items/{item_id}/file", response_model=ExitOut)
async def upload_item_file(case_id: uuid.UUID, item_id: uuid.UUID, request: Request,
                           file: UploadFile = File(...), user: User = Depends(current_user),
                           db: Session = Depends(get_db)):
    case, rel = svc.get_visible(db, user, case_id)
    data = await file.read()
    svc.upload_item_file(db, case, rel, item_id, file.filename or "attachment", file.content_type, data,
                         user, RequestMeta.from_request(request))
    return _out(db, case, user)


@router.get("/exits/{case_id}/items/{item_id}/file")
def download_item_file(case_id: uuid.UUID, item_id: uuid.UUID, user: User = Depends(current_user),
                       db: Session = Depends(get_db)):
    case, rel = svc.get_visible(db, user, case_id)
    data, filename, ctype = svc.download_item_file(case, rel, item_id)
    return Response(content=data, media_type=ctype, headers={
        "Content-Disposition": f"inline; filename*=UTF-8''{quote(filename)}", "Cache-Control": "no-store"})


# ---------------------------------------------------------------- the relieving and experience letter (19 Nov 2026)

@router.get("/exits/{case_id}/letter-preview")
def preview_letter(case_id: uuid.UUID, kind: str = Query(default="relieving", pattern="^(relieving|experience)$"),
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The letter as it would go out today, for HR to check first. Nothing is saved or sent."""
    case, rel = svc.get_visible(db, user, case_id)
    svc._require_hr(user, case, rel)
    data, filename = svc.preview_letter(case, db=db, kind=kind)
    return Response(content=data, media_type="application/pdf", headers={
        "Content-Disposition": f"inline; filename*=UTF-8''{quote(filename)}", "Cache-Control": "no-store"})


@router.post("/exits/{case_id}/release-letter", response_model=ExitOut)
def release_letter(case_id: uuid.UUID, request: Request, background: BackgroundTasks,
                   kind: str | None = Query(default=None, pattern="^(relieving|experience)$"),
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    """HR releases (or reissues) the relieving and/or experience letters: saved and emailed to the leaver's personal email."""
    case, rel = svc.get_visible(db, user, case_id)
    background.add_task(deliver, svc.release_letter(db, case, rel, user, RequestMeta.from_request(request), kind=kind))
    return _out(db, case, user)


@router.post("/exits/{case_id}/email-letter", response_model=ExitOut)
def email_letter(case_id: uuid.UUID, request: Request, background: BackgroundTasks,
                 kind: str | None = Query(default=None, pattern="^(relieving|experience)$"),
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    case, rel = svc.get_visible(db, user, case_id)
    background.add_task(deliver, svc.email_letter_again(db, case, rel, user, RequestMeta.from_request(request), kind=kind))
    return _out(db, case, user)
