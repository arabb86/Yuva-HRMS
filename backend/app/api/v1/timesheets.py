import uuid
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import current_user, require, require_any
from app.core.permissions import APPROVE_HR
from app.models import User
from app.schemas.timesheets import (
    ApproveManyIn,
    CategoryIn,
    CategoryOut,
    CategoryPatch,
    LateTimesheetItem,
    MonthlyQueueItem,
    MonthlyTimesheetOut,
    MonthOut,
    NoteIn,
    OptionsOut,
    ProjectIn,
    ProjectOut,
    ProjectPatch,
    ReportOut,
    SaveIn,
    SettingsIn,
    TimesheetOut,
)
from app.services import monthly_timesheets as mts
from app.services import settings as settings_service
from app.services import timesheets as svc
from app.services.audit import RequestMeta
from app.services.email import deliver

router = APIRouter(tags=["timesheets"])
MONTH = Query(default=None, pattern=r"^\d{4}-\d{2}$")

me_dep = require("me.timesheets")
hr_dep = require("timesheets.manage")
review_dep = require_any("timesheets.manage", APPROVE_HR, "team.approve")


# ---------------------------------------------------------------- the employee

@router.get("/me/timesheets/options", response_model=OptionsOut)
def options(_: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.options(db)


@router.get("/me/timesheets", response_model=MonthOut)
def my_month(month: str | None = MONTH, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.month_view(db, user.employee, month)


@router.get("/me/timesheets/monthly", response_model=MonthlyTimesheetOut)
def my_monthly(month: str | None = MONTH, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return mts.get_monthly(db, user, user.employee, "self", month)


@router.post("/me/timesheets/monthly/{month}/submit", response_model=MonthlyTimesheetOut)
def submit_monthly(month: str, request: Request, background: BackgroundTasks,
                   user: User = Depends(me_dep), db: Session = Depends(get_db)):
    out, emails = mts.submit_month(db, user, month, RequestMeta.from_request(request))
    for e in emails:
        background.add_task(deliver, e)
    return out


@router.get("/me/timesheets/{day}", response_model=TimesheetOut)
def my_day(day: date, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.day_view(db, user, user.employee, "self", day)


@router.put("/me/timesheets/{day}", response_model=TimesheetOut)
def save(day: date, body: SaveIn, request: Request, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    svc.save(db, user, day, body, RequestMeta.from_request(request))
    return svc.day_view(db, user, user.employee, "self", day)


@router.post("/me/timesheets/{day}/submit", response_model=TimesheetOut)
def submit(day: date, request: Request, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    svc.submit(db, user, day, RequestMeta.from_request(request))
    return svc.day_view(db, user, user.employee, "self", day)


@router.post("/me/timesheets/{day}/recall", response_model=TimesheetOut)
def recall(day: date, request: Request, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    svc.recall(db, user, day, RequestMeta.from_request(request))
    return svc.day_view(db, user, user.employee, "self", day)


# ---------------------------------------------------------------- HR (and the named approver for HR's own days)

@router.get("/timesheets", response_model=list[TimesheetOut])
def queue(status_filter: str | None = Query(default="submitted", alias="status", pattern="^(submitted|manager_approved|approved|rejected|all)$"),
          employee_id: uuid.UUID | None = None, month: str | None = MONTH, hr_only: bool = False,
          user: User = Depends(review_dep), db: Session = Depends(get_db)):
    return svc.queue(db, user, None if status_filter == "all" else status_filter, employee_id, month, hr_only)


@router.get("/timesheets/summary")
def summary(user: User = Depends(review_dep), db: Session = Depends(get_db)):
    return {"pending": svc.pending_count(db, user)}


@router.post("/timesheets/approve")
def approve_many(body: ApproveManyIn, request: Request, user: User = Depends(review_dep), db: Session = Depends(get_db)):
    return svc.approve_many(db, user, body.ids, body.note, RequestMeta.from_request(request))


@router.get("/timesheets/report", response_model=ReportOut)
def report(month: str | None = MONTH, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.report(db, user, month)


@router.get("/timesheets/entries.csv")
def entries_csv(month: str | None = MONTH, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    label, text = svc.entries_csv(db, user, month)
    return Response(content=text, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="timesheets-{label}.csv"'})


@router.get("/timesheets/monthly", response_model=list[MonthlyQueueItem])
def monthly_queue(
    status_filter: str | None = Query(default="submitted", alias="status",
                                      pattern="^(submitted|manager_approved|returned|approved|all)$"),
    month: str | None = MONTH, user: User = Depends(review_dep), db: Session = Depends(get_db),
):
    return mts.monthly_queue(db, user, status_filter, month)


@router.get("/timesheets/monthly/late", response_model=list[LateTimesheetItem])
def late_monthly(user: User = Depends(review_dep), db: Session = Depends(get_db)):
    return mts.late_timesheets(db, user)


@router.get("/timesheets/monthly/employees/{employee_id}", response_model=MonthlyTimesheetOut)
def employee_monthly(employee_id: uuid.UUID, month: str | None = MONTH,
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    emp, rel = svc.visible_employee(db, user, employee_id)
    return mts.get_monthly(db, user, emp, rel, month)


@router.post("/timesheets/monthly/employees/{employee_id}/{month}/submit", response_model=MonthlyTimesheetOut)
def hr_submit_monthly(employee_id: uuid.UUID, month: str, body: NoteIn, request: Request,
                      background: BackgroundTasks, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    out, emails = mts.hr_submit_leaver_month(db, user, employee_id, month, body.note, RequestMeta.from_request(request))
    for e in emails:
        background.add_task(deliver, e)
    return out


@router.post("/timesheets/monthly/{mt_id}/approve", response_model=MonthlyTimesheetOut)
def approve_monthly(mt_id: uuid.UUID, body: NoteIn, request: Request, background: BackgroundTasks,
                    user: User = Depends(review_dep), db: Session = Depends(get_db)):
    out, emails = mts.decide_month(db, user, mt_id, True, body.note, RequestMeta.from_request(request))
    for e in emails:
        background.add_task(deliver, e)
    return out


@router.post("/timesheets/monthly/{mt_id}/return", response_model=MonthlyTimesheetOut)
def return_monthly(mt_id: uuid.UUID, body: NoteIn, request: Request, background: BackgroundTasks,
                   user: User = Depends(review_dep), db: Session = Depends(get_db)):
    out, emails = mts.decide_month(db, user, mt_id, False, body.note, RequestMeta.from_request(request))
    for e in emails:
        background.add_task(deliver, e)
    return out


@router.post("/timesheets/monthly/{mt_id}/reopen", response_model=MonthlyTimesheetOut)
def reopen_monthly(mt_id: uuid.UUID, body: NoteIn, request: Request,
                   user: User = Depends(review_dep), db: Session = Depends(get_db)):
    return mts.reopen_month(db, user, mt_id, body.note, RequestMeta.from_request(request))


@router.get("/timesheets/employees/{employee_id}", response_model=MonthOut)
def employee_month(employee_id: uuid.UUID, month: str | None = MONTH, user: User = Depends(current_user), db: Session = Depends(get_db)):
    emp, _ = svc.visible_employee(db, user, employee_id)
    return svc.month_view(db, emp, month)


@router.get("/timesheets/employees/{employee_id}/{day}", response_model=TimesheetOut)
def employee_day(employee_id: uuid.UUID, day: date, user: User = Depends(current_user), db: Session = Depends(get_db)):
    emp, rel = svc.visible_employee(db, user, employee_id)
    return svc.day_view(db, user, emp, rel, day)


@router.post("/timesheets/{ts_id}/approve", response_model=TimesheetOut)
def approve(ts_id: uuid.UUID, body: NoteIn, request: Request, user: User = Depends(review_dep), db: Session = Depends(get_db)):
    ts, rel = svc.view_by_id(db, user, ts_id)
    svc.decide(db, user, ts, True, body.note, RequestMeta.from_request(request))
    return svc.day_view(db, user, ts.employee, rel, ts.work_date)


@router.post("/timesheets/{ts_id}/reject", response_model=TimesheetOut)
def reject(ts_id: uuid.UUID, body: NoteIn, request: Request, user: User = Depends(review_dep), db: Session = Depends(get_db)):
    ts, rel = svc.view_by_id(db, user, ts_id)
    svc.decide(db, user, ts, False, body.note, RequestMeta.from_request(request))
    return svc.day_view(db, user, ts.employee, rel, ts.work_date)


@router.post("/timesheets/{ts_id}/reopen", response_model=TimesheetOut)
def reopen(ts_id: uuid.UUID, body: NoteIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    ts, rel = svc.view_by_id(db, user, ts_id)
    svc.reopen(db, user, ts, rel, body.note, RequestMeta.from_request(request))
    return svc.day_view(db, user, ts.employee, rel, ts.work_date)


# ---------------------------------------------------------------- setup (HR)

@router.get("/timesheets/setup/projects", response_model=list[ProjectOut])
def projects(_: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.list_projects(db)


@router.post("/timesheets/setup/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def add_project(body: ProjectIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.save_project(db, body, user, RequestMeta.from_request(request))


@router.put("/timesheets/setup/projects/{project_id}", response_model=ProjectOut)
def edit_project(project_id: uuid.UUID, body: ProjectPatch, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.save_project(db, body, user, RequestMeta.from_request(request), project_id)


@router.get("/timesheets/setup/categories", response_model=list[CategoryOut])
def categories(_: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.list_categories(db)


@router.post("/timesheets/setup/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def add_category(body: CategoryIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.save_category(db, body, user, RequestMeta.from_request(request))


@router.put("/timesheets/setup/categories/{category_id}", response_model=CategoryOut)
def edit_category(category_id: uuid.UUID, body: CategoryPatch, request: Request, user: User = Depends(hr_dep),
                  db: Session = Depends(get_db)):
    return svc.save_category(db, body, user, RequestMeta.from_request(request), category_id)


@router.get("/timesheets/setup/settings", response_model=SettingsIn)
def get_settings_(_: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return settings_service.get(db, "timesheets")


@router.put("/timesheets/setup/settings", response_model=SettingsIn)
def put_settings(body: SettingsIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return settings_service.put(db, "timesheets", body.model_dump(), user, RequestMeta.from_request(request))
