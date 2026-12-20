import uuid
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import current_user, require, require_any, require_onboarding
from app.core.errors import bad_request, not_found
from app.models import User
from app.schemas.training import (
    AssignIn,
    AssignmentDetail,
    AssignmentOut,
    AssignResult,
    CompleteIn,
    DueDateIn,
    ProgramIn,
    ProgramListItem,
    ProgramOut,
    ProgramPatch,
    QuizSubmitIn,
    RecommendationOut,
    RecommendDecideIn,
    RecommendIn,
    RefresherIn,
    ReorderIn,
    StepIn,
    StepPatch,
    TickIn,
)
from app.services import training as svc
from app.services.audit import RequestMeta
from app.services.email import deliver

router = APIRouter(tags=["training"])

me_dep = require_onboarding("me.training")
hr_dep = require("training.manage")
team_dep = require_any("team.read", "team.approve")


def _file(step, data: bytes) -> Response:
    return Response(content=data, media_type=step.file_type or "application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(step.file_name or 'document')}",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    })


# ---------------------------------------------------------------- the employee

@router.get("/me/training", response_model=list[AssignmentOut])
def my_training(user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.my_list(db, user)


@router.get("/me/training/{aid}", response_model=AssignmentDetail)
def my_one(aid: uuid.UUID, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.detail(db, svc.my_assignment(db, user, aid), user)


@router.put("/me/training/{aid}/steps/{sid}", response_model=AssignmentDetail)
def tick(aid: uuid.UUID, sid: uuid.UUID, body: TickIn, request: Request, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    a = svc.my_assignment(db, user, aid)
    svc.tick(db, user, a, sid, body.done, RequestMeta.from_request(request))
    return svc.detail(db, a, user)


@router.post("/me/training/{aid}/steps/{sid}/quiz", response_model=AssignmentDetail)
def submit_quiz(aid: uuid.UUID, sid: uuid.UUID, body: QuizSubmitIn, request: Request,
                user: User = Depends(me_dep), db: Session = Depends(get_db)):
    a = svc.my_assignment(db, user, aid)
    svc.submit_quiz(db, user, a, sid, body.answers, RequestMeta.from_request(request))
    return svc.detail(db, a, user)


@router.get("/me/training/{aid}/steps/{sid}/file")
def my_file(aid: uuid.UUID, sid: uuid.UUID, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    a = svc.my_assignment(db, user, aid)
    step = svc._get_step(a.program, sid)
    return _file(step, svc.read_file(step))


# ---------------------------------------------------------------- programs (HR)

@router.get("/training/programs", response_model=list[ProgramListItem])
def programs(status_filter: str | None = Query(default=None, alias="status", pattern="^(all|draft|published|archived)$"),
             _: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.list_programs(db, status_filter)


@router.post("/training/programs", response_model=ProgramOut, status_code=status.HTTP_201_CREATED)
def create_program(body: ProgramIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    p = svc.create_program(db, body, user, RequestMeta.from_request(request))
    return svc.program_out(db, p)


@router.get("/training/programs/{pid}", response_model=ProgramOut)
def get_program(pid: uuid.UUID, _: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.program_out(db, svc.get_program(db, pid))


@router.put("/training/programs/{pid}", response_model=ProgramOut)
def update_program(pid: uuid.UUID, body: ProgramPatch, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    p = svc.get_program(db, pid)
    svc.update_program(db, p, body, user, RequestMeta.from_request(request))
    return svc.program_out(db, p)


@router.delete("/training/programs/{pid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_program(pid: uuid.UUID, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    svc.delete_program(db, svc.get_program(db, pid), user, RequestMeta.from_request(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/training/programs/{pid}/steps", response_model=ProgramOut, status_code=status.HTTP_201_CREATED)
def add_step(pid: uuid.UUID, body: StepIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    p = svc.get_program(db, pid)
    svc.add_step(db, p, body, user, RequestMeta.from_request(request))
    return svc.program_out(db, p)


@router.post("/training/programs/{pid}/documents", response_model=ProgramOut, status_code=status.HTTP_201_CREATED)
async def add_document(pid: uuid.UUID, request: Request, file: UploadFile = File(...),
                       title: str | None = Form(default=None, max_length=150), body: str | None = Form(default=None, max_length=2000),
                       user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    p = svc.get_program(db, pid)
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise bad_request("file_too_large", "The file is too large.", {"file": f"Files can be up to {get_settings().max_upload_mb} MB."})
    svc.add_document(db, p, data=data, filename=file.filename, title=title, body=body, actor=user, meta=RequestMeta.from_request(request))
    return svc.program_out(db, p)


@router.put("/training/programs/{pid}/steps/{sid}", response_model=ProgramOut)
def update_step(pid: uuid.UUID, sid: uuid.UUID, body: StepPatch, request: Request, user: User = Depends(hr_dep),
                db: Session = Depends(get_db)):
    p = svc.get_program(db, pid)
    svc.update_step(db, p, sid, body, user, RequestMeta.from_request(request))
    return svc.program_out(db, p)


@router.delete("/training/programs/{pid}/steps/{sid}", response_model=ProgramOut)
def delete_step(pid: uuid.UUID, sid: uuid.UUID, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    p = svc.get_program(db, pid)
    svc.delete_step(db, p, sid, user, RequestMeta.from_request(request))
    return svc.program_out(db, p)


@router.put("/training/programs/{pid}/order", response_model=ProgramOut)
def reorder(pid: uuid.UUID, body: ReorderIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    p = svc.get_program(db, pid)
    svc.reorder(db, p, body.step_ids, user, RequestMeta.from_request(request))
    return svc.program_out(db, p)


@router.get("/training/programs/{pid}/steps/{sid}/file")
def step_file(pid: uuid.UUID, sid: uuid.UUID, _: User = Depends(hr_dep), db: Session = Depends(get_db)):
    step = svc._get_step(svc.get_program(db, pid), sid)
    return _file(step, svc.read_file(step))


@router.post("/training/programs/{pid}/assign", response_model=AssignResult)
def assign(pid: uuid.UUID, body: AssignIn, request: Request, background: BackgroundTasks, user: User = Depends(hr_dep),
           db: Session = Depends(get_db)):
    result, emails = svc.assign(db, svc.get_program(db, pid), body, user, RequestMeta.from_request(request))
    for e in emails:
        background.add_task(deliver, e)
    return result


# ---------------------------------------------------------------- progress (HR)

@router.get("/training/assignments", response_model=list[AssignmentOut])
def tracker(program_id: uuid.UUID | None = None, department_id: uuid.UUID | None = None,
            state: str | None = Query(default=None, pattern="^(not_started|in_progress|completed|overdue|open)$"),
            q: str | None = Query(default=None, max_length=100),
            user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.tracker(db, user, program_id=program_id, department_id=department_id, state=state, q=q)


@router.get("/training/assignments/{aid}", response_model=AssignmentDetail)
def assignment(aid: uuid.UUID, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    a, _ = svc.visible_assignment(db, user, aid)
    return svc.detail(db, a, user)


@router.post("/training/assignments/{aid}/complete", response_model=AssignmentDetail)
async def complete(
    aid: uuid.UUID,
    request: Request,
    note: str = Form(..., min_length=3, max_length=500),
    file: UploadFile = File(...),
    user: User = Depends(hr_dep),
    db: Session = Depends(get_db),
):
    a = svc.get_assignment(db, aid)
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    svc.complete(db, a, note.strip(), data=data, filename=file.filename, actor=user, meta=RequestMeta.from_request(request))
    return svc.detail(db, a, user)


@router.get("/training/assignments/{aid}/evidence")
def download_evidence(aid: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if "training.manage" not in user.permission_codes:
        raise not_found("Assignment not found.")
    a = svc.get_assignment(db, aid)
    data, ctype, fname = svc.read_evidence(a)
    return Response(content=data, media_type=ctype, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    })


@router.post("/training/assignments/{aid}/allow-attempt", response_model=AssignmentDetail)
def allow_attempt(aid: uuid.UUID, body: CompleteIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    a = svc.get_assignment(db, aid)
    svc.allow_another_attempt(db, a, body.note, user, RequestMeta.from_request(request))
    return svc.detail(db, a, user)


@router.post("/training/assignments/{aid}/due-date", response_model=AssignmentDetail)
def change_due_date(aid: uuid.UUID, body: DueDateIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    a = svc.get_assignment(db, aid)
    svc.change_due_date(db, a, body.due_date, body.note, user, RequestMeta.from_request(request))
    return svc.detail(db, a, user)


@router.post("/training/assignments/{aid}/retake", response_model=AssignmentDetail)
def require_retake(aid: uuid.UUID, body: CompleteIn, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    a = svc.get_assignment(db, aid)
    svc.require_retake(db, a, body.note, user, RequestMeta.from_request(request))
    return svc.detail(db, a, user)


@router.post("/training/assignments/{aid}/escalate", response_model=AssignmentDetail)
def escalate(aid: uuid.UUID, body: CompleteIn, request: Request, background: BackgroundTasks,
             user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    a = svc.get_assignment(db, aid)
    for e in svc.escalate_to_director(db, a, body.note, user, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    return svc.detail(db, a, user)


@router.post("/training/assignments/{aid}/refresher", response_model=AssignmentDetail, status_code=status.HTTP_201_CREATED)
def assign_refresher(aid: uuid.UUID, body: RefresherIn, request: Request, background: BackgroundTasks,
                     user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    a = svc.get_assignment(db, aid)
    new_a, email = svc.assign_refresher(db, a, body.due_date, body.note, user, RequestMeta.from_request(request))
    if email:
        background.add_task(deliver, email)
    return svc.detail(db, new_a, user)


@router.delete("/training/assignments/{aid}", status_code=status.HTTP_204_NO_CONTENT)
def unassign(aid: uuid.UUID, request: Request, user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    svc.unassign(db, svc.get_assignment(db, aid), user, RequestMeta.from_request(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/team/training/recommendations", response_model=list[RecommendationOut])
def team_recommendations(user: User = Depends(team_dep), db: Session = Depends(get_db)):
    return svc.list_team_recommendations(db, user)


@router.post("/team/training/recommendations", response_model=list[RecommendationOut], status_code=status.HTTP_201_CREATED)
def recommend_training(body: RecommendIn, request: Request, user: User = Depends(team_dep), db: Session = Depends(get_db)):
    return svc.recommend_training(db, user, body.employee_ids, body.topic, body.reason, RequestMeta.from_request(request))


@router.get("/training/recommendations", response_model=list[RecommendationOut])
def hr_recommendations(_: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.list_hr_recommendations(db)


@router.post("/training/recommendations/{rec_id}/decide", response_model=RecommendationOut)
def decide_recommendation(rec_id: uuid.UUID, body: RecommendDecideIn, request: Request,
                          user: User = Depends(hr_dep), db: Session = Depends(get_db)):
    return svc.decide_recommendation(db, rec_id, body.status, body.note, user, RequestMeta.from_request(request))
