import uuid
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, Request, Response, UploadFile, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import current_user, require, require_any
from app.core.errors import forbidden
from app.models import EmploymentType, User
from app.schemas.admin import Page
from app.schemas.employees import (
    DeleteDocumentIn,
    DocumentOut,
    DocumentRequestOut,
    EmergencyContactsIn,
    EmployeeCreateIn,
    EmployeeDetail,
    EmployeeListItem,
    EmployeeUpdateIn,
    FormerEmployeeOut,
    HistoryItem,
    OrgItemIn,
    OrgItemOut,
    OrgItemPatch,
    RequestDocumentIn,
    ReviewUploadIn,
    SelfUpdateIn,
)
from app.services import document_requests as req_svc
from app.services import employees as svc
from app.services.audit import RequestMeta
from app.services.email import deliver

router = APIRouter(tags=["employees"])


# ---------------------------------------------------------------- organisation lists

def _org_routes(kind: str) -> None:
    model = svc.ORG_MODELS[kind]

    @router.get(f"/{kind}", response_model=list[OrgItemOut], name=f"list_{kind}")
    def list_items(include_inactive: bool = True,
                   _: User = Depends(require_any("employees.read", "settings.manage")), db: Session = Depends(get_db)):
        return svc.list_org(db, model, include_inactive=include_inactive)

    @router.post(f"/{kind}", response_model=OrgItemOut, status_code=status.HTTP_201_CREATED, name=f"create_{kind}")
    def create_item(body: OrgItemIn, request: Request, actor: User = Depends(require("settings.manage")),
                    db: Session = Depends(get_db)):
        return svc.create_org(db, kind, body, actor, RequestMeta.from_request(request))

    @router.patch(f"/{kind}/{{item_id}}", response_model=OrgItemOut, name=f"update_{kind}")
    def update_item(item_id: uuid.UUID, body: OrgItemPatch, request: Request,
                    actor: User = Depends(require("settings.manage")), db: Session = Depends(get_db)):
        return svc.patch_org(db, kind, item_id, body, actor, RequestMeta.from_request(request))


for _kind in svc.ORG_MODELS:
    _org_routes(_kind)


# ---------------------------------------------------------------- directory

def _list(db: Session, q, department_id, designation_id, location_id, employment_type,
          status_filter, page, page_size, sort, manager_id=None) -> Page[EmployeeListItem]:
    rows, total = svc.list_employees(
        db, q=q, department_id=department_id, designation_id=designation_id, location_id=location_id,
        employment_type=employment_type, status=status_filter, page=page, page_size=page_size, sort=sort,
        manager_id=manager_id,
    )
    return Page(items=[svc.to_list_item(e, personal=True) for e in rows], total=total, page=page, page_size=page_size)


@router.get("/employees/managers", response_model=list[EmployeeListItem])
def list_managers(_: User = Depends(require_any("employees.read", "employees.write")), db: Session = Depends(get_db)):
    """List all active employees who hold the Manager role."""
    return [svc.to_list_item(e, personal=True) for e in svc.list_managers(db)]


@router.get("/employees", response_model=Page[EmployeeListItem])
def list_employees(
    q: str | None = Query(default=None, max_length=100),
    department_id: uuid.UUID | None = None,
    designation_id: uuid.UUID | None = None,
    location_id: uuid.UUID | None = None,
    manager_id: uuid.UUID | None = None,
    employment_type: EmploymentType | None = None,
    status_filter: str | None = Query(default="active", alias="status", pattern="^(active|exited|all)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    sort: str = Query(default="id", pattern="^(id|name|joining)$"),
    _: User = Depends(require("employees.read")),
    db: Session = Depends(get_db),
):
    return _list(db, q, department_id, designation_id, location_id, employment_type,
                 status_filter, page, page_size, sort, manager_id=manager_id)


@router.get("/employees/former-for-rehire", response_model=list[FormerEmployeeOut])
def former_for_rehire(_: User = Depends(require("employees.write")), db: Session = Depends(get_db)):
    return svc.list_former_for_rehire(db)


@router.post("/employees", response_model=EmployeeDetail, status_code=status.HTTP_201_CREATED)
def create_employee(body: EmployeeCreateIn, request: Request, background: BackgroundTasks,
                    actor: User = Depends(require("employees.write")), db: Session = Depends(get_db)):
    emp, outgoing = svc.create_employee(db, body, actor, RequestMeta.from_request(request))
    if outgoing is not None:
        background.add_task(deliver, outgoing)
    return svc.to_detail(db, emp, actor, "hr")


# ---------------------------------------------------------------- one employee

@router.get("/employees/{employee_id}", response_model=EmployeeDetail)
def get_employee(employee_id: uuid.UUID, viewer: User = Depends(current_user), db: Session = Depends(get_db)):
    emp, rel = svc.get_visible(db, viewer, employee_id)
    return svc.to_detail(db, emp, viewer, rel)


@router.patch("/employees/{employee_id}", response_model=EmployeeDetail)
def update_employee(employee_id: uuid.UUID, body: EmployeeUpdateIn, request: Request,
                    actor: User = Depends(require("employees.write")), db: Session = Depends(get_db)):
    emp, rel = svc.get_visible(db, actor, employee_id)
    svc.update_employee(db, emp, body, actor, RequestMeta.from_request(request))
    return svc.to_detail(db, emp, actor, rel)


@router.put("/employees/{employee_id}/emergency-contacts", response_model=EmployeeDetail)
def set_emergency_contacts(employee_id: uuid.UUID, body: EmergencyContactsIn, request: Request,
                           actor: User = Depends(current_user), db: Session = Depends(get_db)):
    emp, rel = svc.get_visible(db, actor, employee_id)
    if not svc.viewer_caps(actor, emp, rel).can_edit_emergency:
        raise forbidden()
    svc.set_emergency_contacts(db, emp, body.contacts, actor, RequestMeta.from_request(request))
    return svc.to_detail(db, emp, actor, rel)


@router.post("/employees/{employee_id}/pan/reveal")
def reveal_pan(employee_id: uuid.UUID, request: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    emp, rel = svc.get_visible(db, actor, employee_id)
    if not svc.viewer_caps(actor, emp, rel).can_reveal_pan:
        raise forbidden()
    pan = svc.reveal_pan(db, emp, actor, RequestMeta.from_request(request))
    return JSONResponse({"pan": pan}, headers={"Cache-Control": "no-store"})


@router.post("/employees/{employee_id}/bank-account/reveal")
def reveal_bank_account(employee_id: uuid.UUID, request: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    emp, rel = svc.get_visible(db, actor, employee_id)
    if not svc.viewer_caps(actor, emp, rel).can_reveal_bank:
        raise forbidden()
    number = svc.reveal_bank_account(db, emp, actor, RequestMeta.from_request(request))
    return JSONResponse({"account_number": number}, headers={"Cache-Control": "no-store"})


@router.get("/employees/{employee_id}/history", response_model=Page[HistoryItem])
def employee_history(employee_id: uuid.UUID, page: int = Query(default=1, ge=1), page_size: int = Query(default=30, ge=1, le=100),
                     actor: User = Depends(require("employees.read")), db: Session = Depends(get_db)):
    emp, _ = svc.get_visible(db, actor, employee_id)
    items, total = svc.history(db, emp, page, page_size)
    return Page(items=items, total=total, page=page, page_size=page_size)


# ---------------------------------------------------------------- documents

def _doc_access(db: Session, actor: User, employee_id: uuid.UUID, manage: bool):
    emp, rel = svc.get_visible(db, actor, employee_id)
    caps = svc.viewer_caps(actor, emp, rel)
    if not (caps.can_manage_documents if manage else caps.can_view_documents):
        raise forbidden()
    return emp


@router.get("/employees/{employee_id}/documents", response_model=list[DocumentOut])
def list_documents(employee_id: uuid.UUID, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    return svc.list_documents(db, _doc_access(db, actor, employee_id, manage=False))


@router.delete("/employees/{employee_id}/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(employee_id: uuid.UUID, doc_id: uuid.UUID, body: DeleteDocumentIn, request: Request, background: BackgroundTasks,
                    actor: User = Depends(require("employees.write")), db: Session = Depends(get_db)):
    """Deletes the file permanently and asks the employee for a new one (15 Dec 2026)."""
    emp = _doc_access(db, actor, employee_id, manage=True)
    out = req_svc.delete_and_request(db, emp, doc_id, body.reason, actor, RequestMeta.from_request(request))
    if out is not None:
        background.add_task(deliver, out)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _file_response(db: Session, actor: User, employee_id: uuid.UUID, doc_id: uuid.UUID, request: Request, inline: bool) -> Response:
    emp = _doc_access(db, actor, employee_id, manage=False)
    doc, data = svc.download_document(db, emp, doc_id, actor, RequestMeta.from_request(request), viewed=inline)
    return Response(
        content=data,
        media_type=doc.content_type,
        headers={
            "Content-Disposition": f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(doc.original_filename)}",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/employees/{employee_id}/documents/{doc_id}/view")
def view_document(employee_id: uuid.UUID, doc_id: uuid.UUID, request: Request,
                  actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Opens the file in the HRMS's viewer. HR and the employee."""
    return _file_response(db, actor, employee_id, doc_id, request, inline=True)


@router.get("/employees/{employee_id}/documents/{doc_id}/download")
def download_document(employee_id: uuid.UUID, doc_id: uuid.UUID, request: Request,
                      actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Only the employee downloads their own documents; HR views them (15 Dec 2026)."""
    if actor.employee_id != employee_id:
        raise forbidden("view_only", "Open the document with View.")
    return _file_response(db, actor, employee_id, doc_id, request, inline=False)


# ---------------------------------------------------------------- document requests (15 Dec 2026)

@router.get("/employees/{employee_id}/document-requests", response_model=list[DocumentRequestOut])
def list_document_requests(employee_id: uuid.UUID, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    return req_svc.open_for(db, _doc_access(db, actor, employee_id, manage=False))


@router.post("/employees/{employee_id}/document-requests", response_model=list[DocumentRequestOut], status_code=status.HTTP_201_CREATED)
def request_document(employee_id: uuid.UUID, body: RequestDocumentIn, request: Request, background: BackgroundTasks,
                     actor: User = Depends(require("employees.write")), db: Session = Depends(get_db)):
    emp = _doc_access(db, actor, employee_id, manage=True)
    background.add_task(deliver, req_svc.request_document(db, emp, body.document_type_id, body.reason, actor,
                                                          RequestMeta.from_request(request)))
    return req_svc.open_for(db, emp)


@router.post("/employees/{employee_id}/document-requests/{request_id}/cancel", response_model=list[DocumentRequestOut])
def cancel_document_request(employee_id: uuid.UUID, request_id: uuid.UUID, request: Request,
                            actor: User = Depends(require("employees.write")), db: Session = Depends(get_db)):
    emp = _doc_access(db, actor, employee_id, manage=True)
    req_svc.cancel(db, emp, request_id, actor, RequestMeta.from_request(request))
    return req_svc.open_for(db, emp)


@router.post("/employees/{employee_id}/document-requests/{request_id}/review", response_model=list[DocumentRequestOut])
def review_document_upload(employee_id: uuid.UUID, request_id: uuid.UUID, body: ReviewUploadIn, request: Request,
                           background: BackgroundTasks, actor: User = Depends(require("employees.write")),
                           db: Session = Depends(get_db)):
    emp = _doc_access(db, actor, employee_id, manage=True)
    out = req_svc.review(db, emp, request_id, body.status, body.note, actor, RequestMeta.from_request(request))
    if out is not None:
        background.add_task(deliver, out)
    return req_svc.open_for(db, emp)


@router.get("/me/document-requests", response_model=list[DocumentRequestOut])
def my_document_requests(viewer: User = Depends(require("me.profile")), db: Session = Depends(get_db)):
    emp, _ = svc.get_visible(db, viewer, viewer.employee_id)
    return req_svc.open_for(db, emp)


@router.post("/me/document-requests/{request_id}/upload", response_model=list[DocumentRequestOut])
async def upload_requested_document(request_id: uuid.UUID, request: Request, file: UploadFile = File(...),
                                    viewer: User = Depends(require("me.profile")), db: Session = Depends(get_db)):
    emp, _ = svc.get_visible(db, viewer, viewer.employee_id)
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    req_svc.upload(db, emp, request_id, data=data, filename=file.filename, actor=viewer, meta=RequestMeta.from_request(request))
    return req_svc.open_for(db, emp)


# ---------------------------------------------------------------- my profile

@router.get("/me/profile", response_model=EmployeeDetail)
def my_profile(viewer: User = Depends(require("me.profile")), db: Session = Depends(get_db)):
    emp, rel = svc.get_visible(db, viewer, viewer.employee_id)
    return svc.to_detail(db, emp, viewer, rel)


@router.patch("/me/profile", response_model=EmployeeDetail)
def update_my_profile(body: SelfUpdateIn, request: Request, viewer: User = Depends(require("me.profile")),
                      db: Session = Depends(get_db)):
    emp, rel = svc.get_visible(db, viewer, viewer.employee_id)
    svc.update_self(db, emp, body, viewer, RequestMeta.from_request(request))
    return svc.to_detail(db, emp, viewer, rel)
