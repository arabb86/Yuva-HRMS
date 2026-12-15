import uuid
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.client_ip import client_ip
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import current_user, require, require_any
from app.core.permissions import APPROVE_HR
from app.models import User
from app.schemas.attendance import (
    DayEditIn,
    HolidayIn,
    HolidayOut,
    MonthOut,
    NetworkIn,
    NetworkOut,
    NetworkPatch,
    NetworksOut,
    RegisterRow,
    ReportRow,
    RequestIn,
    RequestOut,
    ReviewIn,
    RulesIn,
    RulesOut,
    ShiftIn,
    ShiftOut,
    ShiftPatch,
    TodayOut,
)
from app.services import attendance as svc
from app.services import settings as settings_service
from app.services.audit import RequestMeta
from app.services.email import deliver

router = APIRouter(tags=["attendance"])
MONTH = Query(default=None, pattern=r"^\d{4}-\d{2}$")
STATUS = Query(default="pending", alias="status", pattern="^(pending|manager_approved|approved|rejected|cancelled)$")
# Managers who are also HR can narrow lists to their own team.

me_dep = require("me.attendance")
review_dep = require_any("attendance.manage", APPROVE_HR, "team.approve")
hr_dep = require("attendance.manage")


# ---------------------------------------------------------------- the employee

@router.get("/me/attendance/today", response_model=TodayOut)
def today(request: Request, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.today_view(db, user, client_ip(request))


@router.post("/me/attendance/check-in", response_model=TodayOut)
def check_in(request: Request, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.check_in(db, user, client_ip(request), RequestMeta.from_request(request))


@router.post("/me/attendance/check-out", response_model=TodayOut)
def check_out(request: Request, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.check_out(db, user, client_ip(request), RequestMeta.from_request(request))


@router.get("/me/attendance", response_model=MonthOut)
def my_month(month: str | None = MONTH, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.month_for(db, user, user.employee, "self", month)


@router.get("/me/attendance/requests", response_model=list[RequestOut])
def my_requests(user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.my_requests(db, user)


@router.post("/me/attendance/requests", response_model=RequestOut, status_code=status.HTTP_201_CREATED)
def new_request(body: RequestIn, request: Request, background: BackgroundTasks, user: User = Depends(me_dep),
                db: Session = Depends(get_db)):
    req, emails = svc.create_request(db, user, body, RequestMeta.from_request(request))
    for e in emails:
        background.add_task(deliver, e)
    return svc.request_out(db, req, user)


@router.post("/me/attendance/requests/{req_id}/document", response_model=RequestOut)
async def attach_document(req_id: uuid.UUID, request: Request, file: UploadFile = File(...),
                          user: User = Depends(me_dep), db: Session = Depends(get_db)):
    req = svc.get_request(db, user, req_id)
    limit = get_settings().max_upload_mb * 1024 * 1024
    svc.attach_document(db, user, req, await file.read(limit + 1), file.filename or "", RequestMeta.from_request(request))
    db.refresh(req)
    return svc.request_out(db, req, user)


@router.get("/attendance/requests/{req_id}/document")
def download_document(req_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    req = svc.get_request(db, user, req_id)
    data, ctype, name = svc.get_document(db, user, req)
    return Response(content=data, media_type=ctype,
                    headers={"Content-Disposition": f'inline; filename="{name}"', "X-Content-Type-Options": "nosniff"})


@router.post("/me/attendance/requests/{req_id}/cancel", response_model=RequestOut)
def cancel_request(req_id: uuid.UUID, request: Request, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    req = svc.get_request(db, user, req_id)
    svc.cancel_request(db, user, req, RequestMeta.from_request(request))
    db.refresh(req)
    return svc.request_out(db, req, user)


# ---------------------------------------------------------------- HR (and the named approver for HR's own requests)

@router.get("/attendance/summary")
def summary(user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.summary_counts(db, user)


@router.get("/attendance/register", response_model=list[RegisterRow])
def register(day: date | None = None, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.register(db, user, day or svc.org_today())


@router.get("/attendance/report", response_model=list[ReportRow])
def report(month: str | None = MONTH, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.report(db, user, month)[1]


@router.get("/attendance/report.csv")
def report_csv(month: str | None = MONTH, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    label, rows = svc.report(db, user, month)
    return Response(content=svc.report_csv(label, rows), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="attendance-{label}.csv"'})


@router.get("/attendance/employees/{employee_id}", response_model=MonthOut)
def employee_month(employee_id: uuid.UUID, month: str | None = MONTH, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    emp, rel = svc.visible_employee(db, user, employee_id)
    return svc.month_for(db, user, emp, rel, month)


@router.put("/attendance/employees/{employee_id}/days/{day}", status_code=status.HTTP_204_NO_CONTENT)
def edit_day(employee_id: uuid.UUID, day: date, body: DayEditIn, request: Request, user: User = Depends(hr_dep),
             db: Session = Depends(get_db)):
    emp, rel = svc.visible_employee(db, user, employee_id)
    svc.edit_day(db, user, emp, rel, day, body, RequestMeta.from_request(request))


@router.get("/attendance/requests", response_model=list[RequestOut])
def requests(status_filter: str = STATUS, hr_only: bool = False, user: User = Depends(review_dep), db: Session = Depends(get_db)):
    return svc.review_queue(db, user, status_filter, hr_only)


@router.post("/attendance/requests/{req_id}/approve", response_model=RequestOut)
def approve(req_id: uuid.UUID, body: ReviewIn, request: Request, background: BackgroundTasks, user: User = Depends(review_dep),
            db: Session = Depends(get_db)):
    req = svc.get_request(db, user, req_id)
    for e in svc.review(db, user, req, True, body.note, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    db.refresh(req)
    return svc.request_out(db, req, user)


@router.post("/attendance/requests/{req_id}/reject", response_model=RequestOut)
def reject(req_id: uuid.UUID, body: ReviewIn, request: Request, background: BackgroundTasks, user: User = Depends(review_dep),
           db: Session = Depends(get_db)):
    req = svc.get_request(db, user, req_id)
    for e in svc.review(db, user, req, False, body.note, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    db.refresh(req)
    return svc.request_out(db, req, user)


# ---------------------------------------------------------------- settings (HR)

@router.get("/attendance/networks", response_model=NetworksOut)
def networks(request: Request, _: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.networks_view(db, client_ip(request))


@router.post("/attendance/networks", response_model=NetworkOut, status_code=status.HTTP_201_CREATED)
def add_network(body: NetworkIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.add_network(db, body, user, RequestMeta.from_request(request))


@router.patch("/attendance/networks/{network_id}", response_model=NetworkOut)
def patch_network(network_id: uuid.UUID, body: NetworkPatch, request: Request, user: User = Depends(hr_dep),
                  db: Session = Depends(get_db)):
    return svc.patch_network(db, network_id, body, user, RequestMeta.from_request(request))


@router.delete("/attendance/networks/{network_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_network(network_id: uuid.UUID, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    svc.remove_network(db, network_id, user, RequestMeta.from_request(request))


@router.get("/attendance/shifts", response_model=list[ShiftOut])
def shifts(_: User = Depends(require_any("attendance.manage", "employees.write")), db: Session = Depends(get_db)):
    return svc.list_shifts(db)


@router.post("/attendance/shifts", response_model=ShiftOut, status_code=status.HTTP_201_CREATED)
def add_shift(body: ShiftIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.create_shift(db, body, user, RequestMeta.from_request(request))


@router.patch("/attendance/shifts/{shift_id}", response_model=ShiftOut)
def patch_shift(shift_id: uuid.UUID, body: ShiftPatch, request: Request, user: User = Depends(hr_dep),
                db: Session = Depends(get_db)):
    return svc.patch_shift(db, shift_id, body, user, RequestMeta.from_request(request))


@router.get("/attendance/holidays", response_model=list[HolidayOut])
def holidays(year: int = Query(ge=2000, le=2100), _: User = Depends(current_user), db: Session = Depends(get_db)):
    return svc.list_holidays(db, year)


@router.post("/attendance/holidays", response_model=HolidayOut, status_code=status.HTTP_201_CREATED)
def add_holiday(body: HolidayIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.add_holiday(db, body, user, RequestMeta.from_request(request))


@router.delete("/attendance/holidays/{holiday_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_holiday(holiday_id: uuid.UUID, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    svc.remove_holiday(db, holiday_id, user, RequestMeta.from_request(request))


@router.get("/me/attendance/rules", response_model=RulesOut)
def my_rules(_: User = Depends(me_dep), db: Session = Depends(get_db)):
    return settings_service.get(db, "attendance")


@router.get("/attendance/rules", response_model=RulesOut)
def rules(_: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return settings_service.get(db, "attendance")


@router.put("/attendance/rules", response_model=RulesOut)
def put_rules(body: RulesIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    cur = dict(settings_service.get(db, "attendance"))
    for k, v in body.model_dump(exclude_none=True).items():
        cur[k] = v
    return settings_service.put(db, "attendance", cur, user, RequestMeta.from_request(request))
