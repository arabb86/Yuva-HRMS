import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import current_user, require, require_any
from app.core.errors import not_found
from app.core.permissions import APPROVE_HR
from app.models import Employee, User
from app.schemas.leave import (
    AdjustIn,
    ApplyIn,
    CalendarRow,
    CancelIn,
    EmployeeLeaveOut,
    LeaveRequestOut,
    LeaveSettings,
    LeaveSettingsOut,
    LeaveSummary,
    LeaveTypeIn,
    LeaveTypeOut,
    LeaveTypePatch,
    LedgerOut,
    MyLeaveOut,
    PreviewOut,
    ReportRow,
    ReviewIn,
)
from app.services import leave as svc
from app.services.audit import RequestMeta
from app.services.email import deliver

router = APIRouter(tags=["leave"])
MONTH = Query(default=None, pattern=r"^\d{4}-\d{2}$")

me_dep = require("me.leave")
hr_dep = require("leave.manage")
review_dep = require_any("leave.manage", APPROVE_HR, "team.approve")


def _send(background: BackgroundTasks, emails) -> None:
    for e in emails:
        background.add_task(deliver, e)


# ---------------------------------------------------------------- the employee

@router.get("/me/leave", response_model=MyLeaveOut)
def my_leave(user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.my_leave(db, user)


@router.get("/me/leave/requests", response_model=list[LeaveRequestOut])
def my_requests(user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.my_requests(db, user)


@router.get("/me/leave/ledger", response_model=list[LedgerOut])
def my_ledger(user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.ledger(db, user.employee)


@router.post("/me/leave/preview", response_model=PreviewOut)
def preview(body: ApplyIn, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.preview(db, user, body)


@router.post("/me/leave/requests", response_model=LeaveRequestOut, status_code=status.HTTP_201_CREATED)
def apply(body: ApplyIn, request: Request, background: BackgroundTasks, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    r, emails = svc.apply(db, user, body, RequestMeta.from_request(request))
    _send(background, emails)
    return svc.request_out(db, r, user, "self")


@router.post("/me/leave/requests/{req_id}/document", response_model=LeaveRequestOut)
async def attach(req_id: uuid.UUID, file: UploadFile = File(...), user: User = Depends(me_dep), db: Session = Depends(get_db)):
    r, rel = svc.get_request(db, user, req_id)
    # Read at most one byte past the limit, like the other uploads (25 Nov 2026 security review); attach() refuses it.
    limit = get_settings().max_upload_mb * 1024 * 1024
    svc.attach(db, user, r, await file.read(limit + 1), file.filename or "")
    return svc.request_out(db, r, user, rel)


# ---------------------------------------------------------------- one request (employee, HR, the named approver)

@router.get("/leave/requests/{req_id}/document")
def download(req_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r, _ = svc.get_request(db, user, req_id)
    data, ctype, name = svc.document(db, user, r)
    return Response(content=data, media_type=ctype, headers={"Content-Disposition": f'attachment; filename="{name}"',
                                                             "X-Content-Type-Options": "nosniff"})


@router.post("/leave/requests/{req_id}/cancel", response_model=LeaveRequestOut)
def cancel(req_id: uuid.UUID, body: CancelIn, request: Request, background: BackgroundTasks, user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    from app.core.errors import forbidden
    from app.models import LeaveRequest

    r_raw = db.get(LeaveRequest, req_id)
    if r_raw is not None and svc.relation(db, user, r_raw.employee) is None and (
        "team.approve" in user.permission_codes or "team.read" in user.permission_codes
    ):
        raise forbidden("cannot_cancel", "You can only cancel leave for your direct reports.")
    r, rel = svc.get_request(db, user, req_id)
    _send(background, svc.cancel(db, user, r, rel, body.from_date, body.note, RequestMeta.from_request(request)))
    db.refresh(r)
    return svc.request_out(db, r, user, rel)


@router.post("/leave/requests/{req_id}/approve", response_model=LeaveRequestOut)
def approve(req_id: uuid.UUID, body: ReviewIn, request: Request, background: BackgroundTasks, user: User = Depends(review_dep),
            db: Session = Depends(get_db)):
    r, rel = svc.get_request(db, user, req_id)
    _send(background, svc.decide(db, user, r, True, body.note, RequestMeta.from_request(request)))
    db.refresh(r)
    return svc.request_out(db, r, user, rel)


@router.post("/leave/requests/{req_id}/reject", response_model=LeaveRequestOut)
def reject(req_id: uuid.UUID, body: ReviewIn, request: Request, background: BackgroundTasks, user: User = Depends(review_dep),
           db: Session = Depends(get_db)):
    r, rel = svc.get_request(db, user, req_id)
    _send(background, svc.decide(db, user, r, False, body.note, RequestMeta.from_request(request)))
    db.refresh(r)
    return svc.request_out(db, r, user, rel)


# ---------------------------------------------------------------- HR (and the named approver for HR's own requests)

@router.get("/leave/requests", response_model=list[LeaveRequestOut])
def requests(status_filter: str | None = Query(default="pending", alias="status", pattern="^(pending|manager_approved|approved|rejected|cancelled)$"),
             q: str | None = Query(default=None, max_length=100), hr_only: bool = False, user: User = Depends(review_dep),
             db: Session = Depends(get_db)):
    return svc.queue(db, user, status_filter, q, hr_only)


@router.get("/leave/summary", response_model=LeaveSummary)
def summary(user: User = Depends(review_dep), db: Session = Depends(get_db)):
    return svc.summary(db, user)


@router.get("/leave/calendar", response_model=list[CalendarRow])
def calendar(month: str | None = MONTH, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.calendar(db, user, month)


@router.get("/leave/employees/{employee_id}", response_model=EmployeeLeaveOut)
def employee_leave(employee_id: uuid.UUID, year: int | None = Query(default=None, ge=2000, le=2100),
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    emp = db.get(Employee, employee_id)
    rel = svc.relation(db, user, emp) if emp else None
    if emp is None or rel is None or rel == "self":
        raise not_found("Employee not found.")
    return svc.employee_view(db, user, emp, rel, year)


@router.post("/leave/employees/{employee_id}/adjust", status_code=status.HTTP_204_NO_CONTENT)
def adjust(employee_id: uuid.UUID, body: AdjustIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    emp = db.get(Employee, employee_id)
    if emp is None:
        raise not_found("Employee not found.")
    svc.adjust(db, user, emp, body, RequestMeta.from_request(request))


@router.get("/leave/report", response_model=list[ReportRow])
def report(year: int | None = Query(default=None, ge=2000, le=2100), user: User = Depends(hr_dep),
           db: Session = Depends(get_db)):
    return svc.report(db, user, year)[1]


@router.get("/leave/report.csv")
def report_csv(year: int | None = Query(default=None, ge=2000, le=2100), user: User = Depends(hr_dep),
               db: Session = Depends(get_db)):
    y, rows = svc.report(db, user, year)
    return Response(content=svc.report_csv(rows), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="leave-balances-{y}.csv"'})


# ---------------------------------------------------------------- policy (HR)

@router.get("/leave/types", response_model=list[LeaveTypeOut])
def types(_: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.list_types(db)


@router.post("/leave/types", response_model=LeaveTypeOut, status_code=status.HTTP_201_CREATED)
def add_type(body: LeaveTypeIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.create_type(db, body, user, RequestMeta.from_request(request))


@router.put("/leave/types/{type_id}", response_model=LeaveTypeOut)
def update_type(type_id: uuid.UUID, body: LeaveTypePatch, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.update_type(db, type_id, body, user, RequestMeta.from_request(request))


@router.get("/leave/settings", response_model=LeaveSettingsOut)
def leave_settings(_: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.settings_view(db)


@router.put("/leave/settings", response_model=LeaveSettingsOut)
def put_leave_settings(body: LeaveSettings, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.put_settings(db, body.year_start_month, user, RequestMeta.from_request(request))
