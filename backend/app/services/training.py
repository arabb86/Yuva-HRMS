"""Internal training.

HR builds programs out of steps (documents, links, text) and assigns them to people or whole
departments. Programs marked "for new joiners" are assigned automatically when HR completes
someone's onboarding. Employees tick off each step; the training is complete when every step
is ticked, or when HR marks it complete by hand (with a note). Completion is final.
A due date is optional; anything past it and unfinished is overdue.
"""

import uuid
import zipfile
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from pathlib import PurePath

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core import storage
from app.core.config import get_settings
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.models import (
    AssignSource,
    Employee,
    EmploymentStatus,
    ProgramStatus,
    StepKind,
    StepProgress,
    TrainingAssignment,
    TrainingProgram,
    TrainingStep,
    User,
)
from app.models.training import (
    RecommendationStatus,
    TrainingAssignmentEvent,
    TrainingQuizAttempt,
    TrainingRecommendation,
)
from app.schemas.training import (
    AssignIn,
    AssignmentDetail,
    AssignmentOut,
    AssignResult,
    Counts,
    ProgramIn,
    ProgramListItem,
    ProgramOut,
    ProgramPatch,
    ProgramRef,
    QuizAttemptOut,
    QuizQuestionPublic,
    RecommendationOut,
    StepIn,
    StepOut,
    StepPatch,
    StepProgressOut,
    TrainingEventOut,
)
from app.services import audit
from app.services import employees as emp_service
from app.services import notifications as notif
from app.services.attendance import org_today
from app.services.audit import RequestMeta
from app.services.email import OutgoingEmail, queue_email
from app.services.staff import staff

# Office files are zip containers; we accept them by extension once the zip is confirmed.
_OFFICE = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- who can see what

def relation(viewer: User, emp: Employee) -> str | None:
    if viewer.employee_id == emp.id:
        return "self"
    if "training.manage" in viewer.permission_codes:
        return "hr"
    return None


# ---------------------------------------------------------------- shaping output

def _names(db: Session, user_ids: set) -> dict:
    ids = {i for i in user_ids if i}
    if not ids:
        return {}
    rows = db.execute(select(User.id, Employee.full_name).join(Employee, Employee.id == User.employee_id).where(User.id.in_(ids))).all()
    return dict(rows)


def _step_out(s: TrainingStep, *, hide_answers: bool = False) -> StepOut:
    qs = s.quiz_questions
    if qs is not None and hide_answers:
        qs = [QuizQuestionPublic(question=q["question"], options=q["options"]) for q in qs]
    return StepOut(
        id=s.id, position=s.position, kind=s.kind, title=s.title, body=s.body, url=s.url,
        file_name=s.file_name, file_type=s.file_type, file_size=s.file_size, quiz_questions=qs,
    )


def _state(a: TrainingAssignment) -> str:
    if a.completed_at:
        return "completed"
    return "in_progress" if a.started_at else "not_started"


def _overdue(a: TrainingAssignment, today: date) -> bool:
    return a.completed_at is None and a.due_date is not None and a.due_date < today


def _done_ids(a: TrainingAssignment) -> set:
    return {p.step_id for p in a.progress}


def _assignment_out(a: TrainingAssignment, names: dict, today: date, viewer: User | None = None, cls=AssignmentOut, **extra):
    step_ids = {s.id for s in a.program.steps}
    rel = relation(viewer, a.employee) if viewer else None
    hr_done = a.completed_at is not None and a.employee.user is not None and a.completed_by_id not in (None, a.employee.user.id)
    attempts = list(a.quiz_attempts)
    attempts_used = len(attempts)
    attempts_allowed = a.program.max_attempts + (a.extra_attempts or 0)
    best_score = max((x.score_percent for x in attempts), default=None)
    quiz_passed = any(x.passed for x in attempts)
    has_quiz = any(s.kind == StepKind.quiz for s in a.program.steps)
    quiz_locked = has_quiz and not quiz_passed and attempts_used >= attempts_allowed
    return cls(
        id=a.id, program=ProgramRef(id=a.program.id, title=a.program.title, status=a.program.status),
        employee=emp_service.to_list_item(a.employee), source=a.source, assigned_at=a.assigned_at,
        assigned_by=names.get(a.assigned_by_id), due_date=a.due_date, started_at=a.started_at, completed_at=a.completed_at,
        completed_by=names.get(a.completed_by_id), completed_by_hr=hr_done, completion_note=a.completion_note,
        steps_done=len(_done_ids(a) & step_ids), steps_total=len(step_ids), state=_state(a), overdue=_overdue(a, today),
        can_unassign=rel == "hr" and a.completed_at is None,
        can_complete=rel == "hr" and a.completed_at is None,
        attempts_used=attempts_used,
        attempts_allowed=attempts_allowed,
        best_score=best_score,
        quiz_passed=quiz_passed,
        quiz_locked=quiz_locked,
        extra_attempts=a.extra_attempts or 0,
        evidence_name=a.evidence_name if rel == "hr" else None,
        refresher_reason=a.refresher_reason,
        **extra,
    )


def _outs(db: Session, rows: list[TrainingAssignment], viewer: User | None = None) -> list[AssignmentOut]:
    names = _names(db, {a.assigned_by_id for a in rows} | {a.completed_by_id for a in rows})
    today = org_today()
    return [_assignment_out(a, names, today, viewer) for a in rows]


def detail(db: Session, a: TrainingAssignment, viewer: User) -> AssignmentDetail:
    rel = relation(viewer, a.employee)
    hide_answers = rel != "hr"
    ev_actors = {e.actor_id for e in a.events}
    names = _names(db, {a.assigned_by_id, a.completed_by_id} | ev_actors)
    done = {p.step_id: p.done_at for p in a.progress}
    steps = [
        StepProgressOut(**_step_out(s, hide_answers=hide_answers).model_dump(), done=s.id in done, done_at=done.get(s.id))
        for s in a.program.steps
    ]
    attempts = [
        QuizAttemptOut(
            id=x.id, step_id=x.step_id, attempt_number=x.attempt_number,
            score_percent=x.score_percent, passed=x.passed, submitted_at=x.submitted_at,
        )
        for x in a.quiz_attempts
    ]
    events = [
        TrainingEventOut(action=e.action, note=e.note, by=names.get(e.actor_id), at=e.created_at)
        for e in a.events
    ]
    return _assignment_out(
        a, names, org_today(), viewer, AssignmentDetail,
        description=a.program.description, steps=steps, quiz_attempts=attempts, events=events,
        can_tick=viewer.employee_id == a.employee_id and a.completed_at is None,
    )


def _counts(db: Session, program_ids: list[uuid.UUID]) -> dict:
    today = org_today()
    out: dict = {pid: Counts() for pid in program_ids}
    if not program_ids:
        return out
    rows = db.execute(
        select(TrainingAssignment.program_id, TrainingAssignment.started_at, TrainingAssignment.completed_at, TrainingAssignment.due_date)
        .where(TrainingAssignment.program_id.in_(program_ids))
    ).all()
    for pid, started, completed, due in rows:
        c = out[pid]
        c.assigned += 1
        if completed:
            c.completed += 1
        elif started:
            c.in_progress += 1
        else:
            c.not_started += 1
        if not completed and due and due < today:
            c.overdue += 1
    return out


def _list_item(p: TrainingProgram, counts: Counts) -> dict:
    return dict(id=p.id, title=p.title, description=p.description, status=p.status, for_new_joiners=p.for_new_joiners,
                is_mandatory=p.is_mandatory, due_days=p.due_days, pass_mark_percent=p.pass_mark_percent,
                max_attempts=p.max_attempts, step_count=len(p.steps), counts=counts, updated_at=p.updated_at)


# ---------------------------------------------------------------- programs

def list_programs(db: Session, status: str | None) -> list[ProgramListItem]:
    stmt = select(TrainingProgram)
    if status in ("draft", "published", "archived"):
        stmt = stmt.where(TrainingProgram.status == ProgramStatus(status))
    elif status != "all":  # by default, everything that isn't archived
        stmt = stmt.where(TrainingProgram.status != ProgramStatus.archived)
    programs = list(db.scalars(stmt.order_by(TrainingProgram.status, func.lower(TrainingProgram.title))).all())
    counts = _counts(db, [p.id for p in programs])
    return [ProgramListItem(**_list_item(p, counts[p.id])) for p in programs]


def get_program(db: Session, pid: uuid.UUID) -> TrainingProgram:
    p = db.get(TrainingProgram, pid)
    if p is None:
        raise not_found("Training not found.")
    return p


def program_out(db: Session, p: TrainingProgram) -> ProgramOut:
    names = _names(db, {p.created_by_id})
    return ProgramOut(**_list_item(p, _counts(db, [p.id])[p.id]), steps=[_step_out(s) for s in p.steps],
                      created_by=names.get(p.created_by_id), created_at=p.created_at)


def _unique_title(db: Session, title: str, exclude: uuid.UUID | None = None) -> None:
    stmt = select(TrainingProgram.id).where(func.lower(TrainingProgram.title) == title.lower())
    if exclude:
        stmt = stmt.where(TrainingProgram.id != exclude)
    if db.scalar(stmt) is not None:
        raise conflict("duplicate", "A training with this title already exists.", {"title": "Use a different title."})


def create_program(db: Session, data: ProgramIn, actor: User, meta: RequestMeta) -> TrainingProgram:
    _unique_title(db, data.title)
    p = TrainingProgram(title=data.title, description=data.description, for_new_joiners=data.for_new_joiners,
                        is_mandatory=data.is_mandatory, due_days=data.due_days,
                        pass_mark_percent=data.pass_mark_percent, max_attempts=data.max_attempts,
                        status=ProgramStatus.draft, created_by_id=actor.id)
    db.add(p)
    db.flush()
    audit.record(db, "training.program.created", actor_id=actor.id, meta=meta, entity_type="training_program", entity_id=p.id,
                 details={"title": p.title})
    db.commit()
    return p


def _has_assignments(db: Session, pid: uuid.UUID) -> bool:
    return db.scalar(select(func.count()).select_from(TrainingAssignment).where(TrainingAssignment.program_id == pid)) > 0


def update_program(db: Session, p: TrainingProgram, data: ProgramPatch, actor: User, meta: RequestMeta) -> None:
    _unique_title(db, data.title, p.id)
    changes = {}
    for f in ("title", "description", "for_new_joiners", "is_mandatory", "due_days", "pass_mark_percent", "max_attempts"):
        val = getattr(data, f)
        if f in ("is_mandatory", "pass_mark_percent", "max_attempts") and val is None:
            continue
        if getattr(p, f) != val:
            changes[f] = val
            setattr(p, f, val)
    if data.status and data.status != p.status:
        if data.status == ProgramStatus.published and not p.steps:
            raise conflict("no_steps", "Add at least one step before publishing.")
        if data.status == ProgramStatus.published and p.is_mandatory and not any(s.kind == StepKind.quiz for s in p.steps):
            raise conflict("quiz_required", "Mandatory training requires a quiz step before publishing.")
        if data.status == ProgramStatus.draft and _has_assignments(db, p.id):
            raise conflict("assigned", "People are already assigned to this training. Archive it instead.")
        changes["status"] = data.status.value
        p.status = data.status
    if changes:
        audit.record(db, "training.program.updated", actor_id=actor.id, meta=meta, entity_type="training_program", entity_id=p.id,
                     details={"title": p.title, **{k: (v.value if hasattr(v, "value") else v) for k, v in changes.items()}})
    db.commit()


def delete_program(db: Session, p: TrainingProgram, actor: User, meta: RequestMeta) -> None:
    if _has_assignments(db, p.id):
        raise conflict("assigned", "People are assigned to this training, so it can’t be deleted. Archive it instead.")
    keys = [s.file_key for s in p.steps if s.file_key]
    audit.record(db, "training.program.deleted", actor_id=actor.id, meta=meta, entity_type="training_program", entity_id=p.id,
                 details={"title": p.title})
    db.delete(p)
    db.commit()
    for k in keys:
        storage.delete(k)


# ---------------------------------------------------------------- steps

def _get_step(p: TrainingProgram, sid: uuid.UUID) -> TrainingStep:
    for s in p.steps:
        if s.id == sid:
            return s
    raise not_found("Step not found.")


def _check_step(kind: str, body: str | None, url: str | None, quiz_questions: list | None = None) -> None:
    if kind == "link" and (not url or not url.lower().startswith(("https://", "http://"))):
        raise bad_request("invalid_url", "Enter a full web address.", {"url": "Enter a full web address starting with https://"})
    if kind == "text" and not body:
        raise bad_request("missing_text", "Write the text people should read.", {"body": "Write the text people should read."})
    if kind == "quiz":
        if not quiz_questions:
            raise bad_request("missing_questions", "Add at least one quiz question.", {"quiz_questions": "Required."})
        for idx, q in enumerate(quiz_questions):
            opts = q.options if hasattr(q, "options") else q["options"]
            cidx = q.correct_index if hasattr(q, "correct_index") else q["correct_index"]
            if cidx < 0 or cidx >= len(opts):
                raise bad_request("invalid_answer", f"Question {idx + 1} has an invalid correct answer index.")


def _settle(db: Session, p: TrainingProgram) -> None:
    """After steps are removed, finish anyone who has now ticked every remaining step."""
    step_ids = {s.id for s in p.steps}
    if not step_ids:
        return
    open_rows = db.scalars(select(TrainingAssignment).where(TrainingAssignment.program_id == p.id,
                                                            TrainingAssignment.completed_at.is_(None))).unique().all()
    for a in open_rows:
        if step_ids <= _done_ids(a):
            a.completed_at = _now()
            a.completed_by_id = a.employee.user.id if a.employee.user else None


def _next_position(p: TrainingProgram) -> int:
    return max((s.position for s in p.steps), default=-1) + 1


def add_step(db: Session, p: TrainingProgram, data: StepIn, actor: User, meta: RequestMeta) -> None:
    _check_step(data.kind, data.body, data.url, data.quiz_questions)
    if p.status == ProgramStatus.archived:
        raise conflict("archived", "This training is archived. Restore it to change it.")
    qs = [q.model_dump() for q in data.quiz_questions] if data.kind == "quiz" and data.quiz_questions else None
    s = TrainingStep(program_id=p.id, position=_next_position(p), kind=StepKind(data.kind), title=data.title, body=data.body,
                     url=data.url if data.kind == "link" else None, quiz_questions=qs)
    p.steps.append(s)
    db.flush()
    audit.record(db, "training.step.added", actor_id=actor.id, meta=meta, entity_type="training_program", entity_id=p.id,
                 details={"title": p.title, "step": s.title, "kind": data.kind})
    db.commit()


def _sniff(data: bytes, filename: str | None) -> tuple[str, str] | None:
    found = emp_service._sniff(data)
    if found:
        return found
    ext = PurePath(filename or "").suffix.lower()
    if data.startswith(b"PK\x03\x04") and ext in _OFFICE:
        try:
            with zipfile.ZipFile(BytesIO(data)) as z:
                if "[Content_Types].xml" in z.namelist():
                    return _OFFICE[ext], ext
        except zipfile.BadZipFile:
            return None
    return None


def add_document(db: Session, p: TrainingProgram, *, data: bytes, filename: str | None, title: str | None, body: str | None,
                 actor: User, meta: RequestMeta) -> None:
    if p.status == ProgramStatus.archived:
        raise conflict("archived", "This training is archived. Restore it to change it.")
    mb = get_settings().max_upload_mb
    if not data:
        raise bad_request("empty_file", "The file is empty.", {"file": "Choose a file that isn’t empty."})
    if len(data) > mb * 1024 * 1024:
        raise bad_request("file_too_large", "The file is too large.", {"file": f"Files can be up to {mb} MB."})
    sniffed = _sniff(data, filename)
    if sniffed is None:
        raise bad_request("unsupported_file", "That file type isn’t allowed.",
                          {"file": "Upload a PDF, Word, Excel, PowerPoint, JPG or PNG file."})
    ctype, ext = sniffed
    clean = emp_service._safe_filename(filename)
    if PurePath(clean).suffix.lower() != ext and not (ext == ".jpg" and PurePath(clean).suffix.lower() == ".jpeg"):
        clean = f"{PurePath(clean).stem}{ext}"
    clean_title = " ".join((title or "").split())[:150] or PurePath(clean).stem[:150]
    key = storage.save(data, f"training/{p.id}", ext)
    s = TrainingStep(program_id=p.id, position=_next_position(p), kind=StepKind.document, title=clean_title,
                     body=(body or "").strip() or None, file_key=key, file_name=clean, file_type=ctype, file_size=len(data))
    p.steps.append(s)
    db.flush()
    audit.record(db, "training.step.added", actor_id=actor.id, meta=meta, entity_type="training_program", entity_id=p.id,
                 details={"title": p.title, "step": s.title, "kind": "document", "file": clean})
    db.commit()


def update_step(db: Session, p: TrainingProgram, sid: uuid.UUID, data: StepPatch, actor: User, meta: RequestMeta) -> None:
    s = _get_step(p, sid)
    _check_step(s.kind.value, data.body, data.url, data.quiz_questions)
    s.title = data.title
    s.body = data.body
    if s.kind == StepKind.link:
        s.url = data.url
    if s.kind == StepKind.quiz and data.quiz_questions is not None:
        s.quiz_questions = [q.model_dump() for q in data.quiz_questions]
    audit.record(db, "training.step.updated", actor_id=actor.id, meta=meta, entity_type="training_program", entity_id=p.id,
                 details={"title": p.title, "step": s.title})
    db.commit()


def delete_step(db: Session, p: TrainingProgram, sid: uuid.UUID, actor: User, meta: RequestMeta) -> None:
    s = _get_step(p, sid)
    if len(p.steps) == 1 and p.status != ProgramStatus.draft:
        raise conflict("last_step", "A published training needs at least one step.")
    key = s.file_key
    p.steps.remove(s)
    for i, other in enumerate(p.steps):
        other.position = i
    db.flush()
    _settle(db, p)
    audit.record(db, "training.step.removed", actor_id=actor.id, meta=meta, entity_type="training_program", entity_id=p.id,
                 details={"title": p.title, "step": s.title})
    db.commit()
    if key:
        storage.delete(key)


def reorder(db: Session, p: TrainingProgram, ids: list[uuid.UUID], actor: User, meta: RequestMeta) -> None:
    if sorted(map(str, ids)) != sorted(str(s.id) for s in p.steps):
        raise bad_request("invalid_order", "List every step of this training exactly once.")
    pos = {sid: i for i, sid in enumerate(ids)}
    for s in p.steps:
        s.position = pos[s.id]
    audit.record(db, "training.step.reordered", actor_id=actor.id, meta=meta, entity_type="training_program", entity_id=p.id,
                 details={"title": p.title})
    db.commit()
    db.refresh(p, ["steps"])


def read_file(s: TrainingStep) -> bytes:
    if not s.file_key:
        raise not_found("This step has no file.")
    try:
        return storage.read(s.file_key)
    except FileNotFoundError:
        raise AppError(410, "file_missing", "This file is no longer available. Ask HR to upload it again.") from None


# ---------------------------------------------------------------- assigning

def _due(p: TrainingProgram, explicit: date | None, today: date) -> date | None:
    if explicit:
        return explicit
    return today + timedelta(days=p.due_days) if p.due_days else None


def _assign_email(db: Session, emp: Employee, titles: list[str], due: date | None) -> OutgoingEmail | None:
    user = emp.user
    if user is None or not user.is_active:
        return None
    return queue_email(db, to=emp.work_email or emp.personal_email, template="training_assigned", related_user_id=user.id,
                       context={"full_name": emp.full_name, "titles": titles,
                                "due": due.strftime("%d %b %Y") if due else None,
                                "link": f"{get_settings().frontend_url}/me/training"})


def assign(db: Session, p: TrainingProgram, data: AssignIn, actor: User, meta: RequestMeta) -> tuple[AssignResult, list[OutgoingEmail]]:
    if p.status != ProgramStatus.published:
        raise conflict("not_published", "Publish this training before assigning it.")
    if not data.employee_ids and not data.department_ids:
        raise bad_request("nobody", "Choose at least one person or department.", {"employee_ids": "Choose at least one person or department."})
    today = org_today()
    if data.due_date and data.due_date < today:
        raise bad_request("past_due", "The due date can’t be in the past.", {"due_date": "Choose today or a later date."})
    active = Employee.employment_status == EmploymentStatus.active
    targets: dict[uuid.UUID, tuple[Employee, AssignSource]] = {}
    if data.department_ids:
        for e in db.scalars(select(Employee).where(active, staff(), Employee.department_id.in_(data.department_ids))).unique().all():
            targets[e.id] = (e, AssignSource.department)
    if data.employee_ids:
        people = db.scalars(select(Employee).where(Employee.id.in_(data.employee_ids))).unique().all()
        if len(people) != len(set(data.employee_ids)):
            raise not_found("Some of these people weren’t found.")
        for e in people:
            if e.employment_status != EmploymentStatus.active:
                raise conflict("not_active", f"{e.full_name} has left, so they can’t be assigned training.")
            targets[e.id] = (e, AssignSource.person)  # a direct choice wins over the department
    taken = set(db.scalars(select(TrainingAssignment.employee_id).where(TrainingAssignment.program_id == p.id,
                                                                       TrainingAssignment.employee_id.in_(list(targets)))).all())
    due = _due(p, data.due_date, today)
    added, emails = [], []
    for eid, (e, source) in targets.items():
        if eid in taken:
            continue
        db.add(TrainingAssignment(program_id=p.id, employee_id=eid, source=source, assigned_by_id=actor.id, due_date=due))
        added.append(e)
    db.flush()
    for e in added:
        if (m := _assign_email(db, e, [p.title], due)) is not None:
            emails.append(m)
    if added:
        due_part = f", due {notif.short_date(due)}" if due else ""
        notif.notify_many(
            db,
            [notif.active_user_id(e) for e in added],
            "training_assigned",
            "training",
            f"New training: {p.title}{due_part}",
            link="/me/training",
            entity=("training_program", p.id),
            actor_id=actor.id,
        )
        audit.record(db, "training.assigned", actor_id=actor.id, meta=meta, entity_type="training_program", entity_id=p.id,
                     details={"title": p.title, "people": len(added), "employee_ids": [e.employee_code for e in added][:50],
                              **({"due_date": due.isoformat()} if due else {})})
    db.commit()
    return AssignResult(added=len(added), already_assigned=len(taken), names=sorted(e.full_name for e in added)), emails


def assign_new_joiner(db: Session, emp: Employee, actor: User, meta: RequestMeta) -> OutgoingEmail | None:
    """Called when HR completes onboarding. Doesn't commit; the caller does."""
    programs = db.scalars(select(TrainingProgram).where(TrainingProgram.status == ProgramStatus.published,
                                                        TrainingProgram.for_new_joiners.is_(True))
                          .order_by(func.lower(TrainingProgram.title))).all()
    taken = set(db.scalars(select(TrainingAssignment.program_id).where(TrainingAssignment.employee_id == emp.id)).all())
    today = org_today()
    new = [p for p in programs if p.id not in taken]
    if not new:
        return None
    dues = []
    for p in new:
        due = _due(p, None, today)
        dues.append(due)
        db.add(TrainingAssignment(program_id=p.id, employee_id=emp.id, source=AssignSource.new_joiner, assigned_by_id=actor.id,
                                  due_date=due))
    db.flush()
    audit.record(db, "training.assigned", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "new_joiner": True, "titles": [p.title for p in new]})
    earliest = min((d for d in dues if d), default=None)
    due_part = f", due {notif.short_date(earliest)}" if earliest else ""
    text = f"New training: {new[0].title}{due_part}" if len(new) == 1 else f"New training assigned: {len(new)} programs{due_part}"
    notif.notify(
        db,
        notif.active_user_id(emp),
        "training_assigned",
        "training",
        text,
        link="/me/training",
        entity=("employee", emp.id),
        actor_id=actor.id,
    )
    return _assign_email(db, emp, [p.title for p in new], earliest)


def get_assignment(db: Session, aid: uuid.UUID) -> TrainingAssignment:
    a = db.get(TrainingAssignment, aid)
    if a is None:
        raise not_found("Assignment not found.")
    return a


def visible_assignment(db: Session, viewer: User, aid: uuid.UUID) -> tuple[TrainingAssignment, str]:
    a = db.get(TrainingAssignment, aid)
    rel = relation(viewer, a.employee) if a else None
    if a is None or rel is None:
        raise not_found("Assignment not found.")
    return a, rel


def unassign(db: Session, a: TrainingAssignment, actor: User, meta: RequestMeta) -> None:
    if a.completed_at:
        raise conflict("completed", "This training is already complete, so it stays on their record.")
    audit.record(db, "training.unassigned", actor_id=actor.id, meta=meta, entity_type="training_program", entity_id=a.program_id,
                 details={"title": a.program.title, "employee_id": a.employee.employee_code})
    db.delete(a)
    db.commit()


def complete(db: Session, a: TrainingAssignment, note: str, *, data: bytes, filename: str | None,
             actor: User, meta: RequestMeta) -> None:
    if actor.employee_id == a.employee_id:
        raise forbidden("self_change_not_allowed", "You can’t mark your own training complete.")
    if a.completed_at:
        raise conflict("completed", "This training is already complete.")
    mb = get_settings().max_upload_mb
    if not data:
        raise bad_request("empty_file", "The evidence file is empty.", {"file": "Choose a file that isn’t empty."})
    if len(data) > mb * 1024 * 1024:
        raise bad_request("file_too_large", "The evidence file is too large.", {"file": f"Files can be up to {mb} MB."})
    sniffed = _sniff(data, filename)
    if sniffed is None:
        raise bad_request("unsupported_file", "That file type isn’t allowed.",
                          {"file": "Upload a PDF, Word, Excel, PowerPoint, JPG or PNG file."})
    ctype, ext = sniffed
    clean = emp_service._safe_filename(filename)
    key = storage.save(data, f"training/evidence/{a.id}", ext)
    a.completed_at = _now()
    a.completed_by_id = actor.id
    a.completion_note = note
    a.started_at = a.started_at or a.completed_at
    a.evidence_key = key
    a.evidence_name = clean
    a.evidence_type = ctype
    a.evidence_size = len(data)
    audit.record(db, "training.completed_by_hr", actor_id=actor.id, meta=meta, entity_type="training_program", entity_id=a.program_id,
                 details={"title": a.program.title, "employee_id": a.employee.employee_code, "note": note, "evidence": clean})
    db.commit()


def read_evidence(a: TrainingAssignment) -> tuple[bytes, str, str]:
    if not a.evidence_key:
        raise not_found("No evidence file on this record.")
    return storage.read(a.evidence_key), a.evidence_type or "application/octet-stream", a.evidence_name or "evidence"


# ---------------------------------------------------------------- the employee

def my_list(db: Session, user: User) -> list[AssignmentOut]:
    rows = db.scalars(select(TrainingAssignment).where(TrainingAssignment.employee_id == user.employee_id)
                      .order_by(TrainingAssignment.completed_at.is_not(None), TrainingAssignment.due_date.asc().nulls_last(),
                                TrainingAssignment.assigned_at.desc())).unique().all()
    return _outs(db, list(rows), user)


def my_assignment(db: Session, user: User, aid: uuid.UUID) -> TrainingAssignment:
    a = db.get(TrainingAssignment, aid)
    if a is None or a.employee_id != user.employee_id:
        raise not_found("Training not found.")
    return a


def tick(db: Session, user: User, a: TrainingAssignment, sid: uuid.UUID, done: bool, meta: RequestMeta) -> None:
    if a.completed_at:
        raise conflict("completed", "This training is already complete.")
    step = _get_step(a.program, sid)
    if step.kind == StepKind.quiz:
        raise conflict("quiz_step", "Submit the quiz to complete this step.")
    existing = next((p for p in a.progress if p.step_id == sid), None)
    if done and existing is None:
        a.progress.append(StepProgress(step_id=sid))
        a.started_at = a.started_at or _now()
    elif not done and existing is not None:
        a.progress.remove(existing)
    db.flush()
    if {s.id for s in a.program.steps} <= _done_ids(a):
        a.completed_at = _now()
        a.completed_by_id = user.id
        audit.record(db, "training.completed", actor_id=user.id, meta=meta, entity_type="training_program", entity_id=a.program_id,
                     details={"title": a.program.title, "employee_id": a.employee.employee_code})
    elif done:
        audit.record(db, "training.step.done", actor_id=user.id, meta=meta, entity_type="training_program", entity_id=a.program_id,
                     details={"title": a.program.title, "step": step.title})
    db.commit()
    db.refresh(a)


def submit_quiz(db: Session, user: User, a: TrainingAssignment, sid: uuid.UUID, answers: list[int],
                meta: RequestMeta) -> None:
    if a.completed_at:
        raise conflict("completed", "This training is already complete.")
    step = _get_step(a.program, sid)
    if step.kind != StepKind.quiz or not step.quiz_questions:
        raise bad_request("not_a_quiz", "This step is not a quiz.")
    used = [x for x in a.quiz_attempts if x.step_id == sid]
    allowed = a.program.max_attempts + (a.extra_attempts or 0)
    if len(used) >= allowed:
        raise conflict("quiz_locked", "You have used all allowed attempts. Ask HR to allow another attempt.")
    if any(x.passed for x in used):
        raise conflict("already_passed", "You have already passed this quiz.")
    if len(answers) != len(step.quiz_questions):
        raise bad_request("incomplete_answers", "Answer every question before submitting.")

    correct = sum(1 for q, ans in zip(step.quiz_questions, answers, strict=True) if ans == q["correct_index"])
    score = round(correct * 100 / len(step.quiz_questions))
    passed = score >= a.program.pass_mark_percent
    a.started_at = a.started_at or _now()
    attempt = TrainingQuizAttempt(
        assignment_id=a.id,
        step_id=sid,
        attempt_number=len(used) + 1,
        score_percent=score,
        passed=passed,
    )
    a.quiz_attempts.append(attempt)
    if passed and not any(p.step_id == sid for p in a.progress):
        a.progress.append(StepProgress(step_id=sid))
    db.flush()
    if passed and {s.id for s in a.program.steps} <= _done_ids(a):
        a.completed_at = _now()
        a.completed_by_id = user.id
    audit.record(
        db,
        "training.quiz.submitted",
        actor_id=user.id,
        meta=meta,
        entity_type="training_program",
        entity_id=a.program_id,
        details={"title": a.program.title, "attempt": attempt.attempt_number, "score_percent": score, "passed": passed},
    )
    db.commit()
    db.refresh(a)


def allow_another_attempt(db: Session, a: TrainingAssignment, reason: str, actor: User, meta: RequestMeta) -> None:
    if a.completed_at is not None:
        raise conflict("completed", "This training is already complete.")
    a.extra_attempts = (a.extra_attempts or 0) + 1
    a.events.append(TrainingAssignmentEvent(action="attempt_allowed", note=reason, actor_id=actor.id))
    audit.record(
        db,
        "training.quiz.attempt_allowed",
        actor_id=actor.id,
        meta=meta,
        entity_type="training_program",
        entity_id=a.program_id,
        details={"title": a.program.title, "employee_id": a.employee.employee_code, "reason": reason},
    )
    db.commit()
    db.refresh(a)


def change_due_date(db: Session, a: TrainingAssignment, due_date: date, reason: str, actor: User, meta: RequestMeta) -> None:
    if a.completed_at is not None:
        raise conflict("completed", "This training is already complete.")
    a.due_date = due_date
    a.overdue_reminded_at = None
    a.overdue_escalated_at = None
    a.events.append(TrainingAssignmentEvent(action="due_date_changed", note=f"{due_date.isoformat()}: {reason}", actor_id=actor.id))
    audit.record(
        db,
        "training.due_date_changed",
        actor_id=actor.id,
        meta=meta,
        entity_type="training_program",
        entity_id=a.program_id,
        details={"title": a.program.title, "employee_id": a.employee.employee_code, "due_date": due_date.isoformat(), "reason": reason},
    )
    db.commit()
    db.refresh(a)


def require_retake(db: Session, a: TrainingAssignment, reason: str, actor: User, meta: RequestMeta) -> None:
    if a.completed_at is not None:
        raise conflict("completed", "This training is already complete.")
    quiz_step_ids = {s.id for s in a.program.steps if s.kind == StepKind.quiz}
    a.quiz_attempts.clear()
    a.extra_attempts = 0
    for p in [x for x in a.progress if x.step_id in quiz_step_ids]:
        a.progress.remove(p)
    a.events.append(TrainingAssignmentEvent(action="retake_required", note=reason, actor_id=actor.id))
    audit.record(
        db,
        "training.retake_required",
        actor_id=actor.id,
        meta=meta,
        entity_type="training_program",
        entity_id=a.program_id,
        details={"title": a.program.title, "employee_id": a.employee.employee_code, "reason": reason},
    )
    db.commit()
    db.refresh(a)


def escalate_to_director(db: Session, a: TrainingAssignment, note: str, actor: User, meta: RequestMeta) -> list[OutgoingEmail]:
    if a.completed_at is not None:
        raise conflict("completed", "This training is already complete.")
    holders = notif.users_with_permission(db, "training.escalations")
    emp = a.employee
    actor_name = actor.employee.full_name if actor.employee else actor.email
    emails: list[OutgoingEmail] = []
    rec_ids: list[uuid.UUID] = []
    for u in holders:
        addr = (u.employee.work_email or u.employee.personal_email) if u.employee else u.email
        if addr:
            emails.append(
                queue_email(
                    db,
                    to=addr,
                    template="training_director_escalation",
                    related_user_id=u.id,
                    context={
                        "full_name": u.employee.full_name if u.employee else u.email,
                        "employee_name": emp.full_name,
                        "employee_code": emp.employee_code,
                        "title": a.program.title,
                        "by": actor_name,
                        "note": note,
                    },
                )
            )
        rec_ids.append(u.id)
    if rec_ids:
        notif.notify_many(
            db,
            rec_ids,
            "training_director_escalation",
            "training",
            f"Training escalated: {emp.full_name} — {a.program.title}",
            link="/",
            entity=("training_assignment", a.id),
            actor_id=actor.id,
        )
    a.events.append(TrainingAssignmentEvent(action="escalated_to_director", note=note, actor_id=actor.id))
    audit.record(
        db,
        "training.escalated",
        actor_id=actor.id,
        meta=meta,
        entity_type="training_program",
        entity_id=a.program_id,
        details={"title": a.program.title, "employee_id": emp.employee_code, "note": note},
    )
    db.commit()
    db.refresh(a)
    return emails

def tracker(db: Session, viewer: User, *, program_id: uuid.UUID | None, department_id: uuid.UUID | None, state: str | None,
            q: str | None) -> list[AssignmentOut]:
    stmt = select(TrainingAssignment).join(Employee, Employee.id == TrainingAssignment.employee_id)
    if program_id:
        stmt = stmt.where(TrainingAssignment.program_id == program_id)
    if department_id:
        stmt = stmt.where(Employee.department_id == department_id)
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(Employee.full_name).like(like), func.lower(Employee.employee_code).like(like)))
    today = org_today()
    if state == "completed":
        stmt = stmt.where(TrainingAssignment.completed_at.is_not(None))
    elif state == "in_progress":
        stmt = stmt.where(TrainingAssignment.completed_at.is_(None), TrainingAssignment.started_at.is_not(None))
    elif state == "not_started":
        stmt = stmt.where(TrainingAssignment.started_at.is_(None), TrainingAssignment.completed_at.is_(None))
    elif state == "overdue":
        stmt = stmt.where(TrainingAssignment.completed_at.is_(None), TrainingAssignment.due_date < today)
    elif state == "open":
        stmt = stmt.where(TrainingAssignment.completed_at.is_(None))
    rows = db.scalars(stmt.order_by(TrainingAssignment.completed_at.is_not(None), TrainingAssignment.due_date.asc().nulls_last(),
                                    Employee.full_name).limit(2000)).unique().all()
    return _outs(db, list(rows), viewer)


def send_overdue_reminders_and_escalations(db: Session) -> list[OutgoingEmail]:
    """Daily job (F3): remind employee 1 day after due_date; escalate to manager + HR 7 days later."""
    today = org_today()
    now = _now()
    emails: list[OutgoingEmail] = []
    open_rows = db.scalars(
        select(TrainingAssignment).where(
            TrainingAssignment.completed_at.is_(None),
            TrainingAssignment.due_date.is_not(None),
            TrainingAssignment.due_date < today,
        )
    ).unique().all()

    hr_users = notif.users_with_permission(db, "training.manage")
    for a in open_rows:
        emp = a.employee
        if emp.employment_status != EmploymentStatus.active:
            continue
        due_str = a.due_date.isoformat()
        if a.overdue_reminded_at is None and today >= a.due_date + timedelta(days=1):
            a.overdue_reminded_at = now
            if emp.user is not None and emp.user.is_active:
                addr = emp.work_email or emp.personal_email
                if addr:
                    emails.append(
                        queue_email(
                            db,
                            to=addr,
                            template="training_overdue_reminder",
                            related_user_id=emp.user.id,
                            context={"full_name": emp.full_name, "title": a.program.title, "due_date": due_str},
                        )
                    )
                notif.notify(
                    db,
                    emp.user.id,
                    "training_overdue_reminder",
                    "training",
                    f"Your training ({a.program.title}) was due on {due_str}",
                    link=f"/me/training/{a.id}",
                    entity=("training_assignment", a.id),
                )

        if a.overdue_reminded_at is not None and a.overdue_escalated_at is None:
            rem_date = (a.overdue_reminded_at + timedelta(minutes=get_settings().org_utc_offset_minutes)).date()
            if today >= max(a.due_date + timedelta(days=8), rem_date + timedelta(days=7)):
                a.overdue_escalated_at = now
                if emp.reporting_manager_id:
                    mgr = db.get(Employee, emp.reporting_manager_id)
                    if mgr and mgr.employment_status == EmploymentStatus.active and mgr.user and mgr.user.is_active:
                        m_addr = mgr.work_email or mgr.personal_email
                        if m_addr:
                            emails.append(
                                queue_email(
                                    db,
                                    to=m_addr,
                                    template="training_overdue_escalation_manager",
                                    related_user_id=mgr.user.id,
                                    context={"full_name": mgr.full_name, "employee_name": emp.full_name,
                                             "title": a.program.title, "due_date": due_str},
                                )
                            )
                for hu in hr_users:
                    if hu.employee_id == emp.id:
                        continue
                    h_addr = (hu.employee.work_email or hu.employee.personal_email) if hu.employee else hu.email
                    if h_addr:
                        emails.append(
                            queue_email(
                                db,
                                to=h_addr,
                                template="training_overdue_escalation_hr",
                                related_user_id=hu.id,
                                context={"full_name": hu.employee.full_name if hu.employee else hu.email,
                                         "employee_name": emp.full_name, "employee_code": emp.employee_code,
                                         "title": a.program.title, "due_date": due_str},
                            )
                        )
    db.commit()
    return emails


# ---------------------------------------------------------------- recommendations (F6)

def _rec_out(r: TrainingRecommendation, names: dict) -> RecommendationOut:
    return RecommendationOut(
        id=r.id,
        employee=emp_service.to_list_item(r.employee),
        topic=r.topic,
        reason=r.reason,
        status=r.status.value,
        manager_name=names.get(r.manager_id),
        decided_by=names.get(r.decided_by_id),
        decided_at=r.decided_at,
        decision_note=r.decision_note,
        created_at=r.created_at,
    )


def recommend_training(db: Session, manager: User, employee_ids: list[uuid.UUID], topic: str, reason: str,
                       meta: RequestMeta) -> list[RecommendationOut]:
    recs: list[TrainingRecommendation] = []
    for eid in dict.fromkeys(employee_ids):
        emp = db.get(Employee, eid)
        if emp is None or emp.reporting_manager_id != manager.employee_id:
            raise not_found("Employee not found in your team.")
        r = TrainingRecommendation(manager_id=manager.id, employee_id=emp.id, topic=topic, reason=reason)
        db.add(r)
        recs.append(r)
    db.flush()
    hr_users = notif.users_with_permission(db, "training.manage")
    mgr_name = manager.employee.full_name if manager.employee else manager.email
    if hr_users:
        notif.notify_many(
            db,
            [u.id for u in hr_users],
            "training_recommended",
            "training",
            f"{mgr_name} recommended training ({topic}) for {len(recs)} team member(s)",
            link="/hr/training?view=progress",
            actor_id=manager.id,
        )
    audit.record(
        db,
        "training.recommended",
        actor_id=manager.id,
        meta=meta,
        entity_type="training_recommendation",
        entity_id=recs[0].id if recs else None,
        details={"topic": topic, "people": len(recs)},
    )
    db.commit()
    names = _names(db, {manager.id})
    return [_rec_out(r, names) for r in recs]


def list_team_recommendations(db: Session, manager: User) -> list[RecommendationOut]:
    rows = list(
        db.scalars(
            select(TrainingRecommendation)
            .where(TrainingRecommendation.manager_id == manager.id)
            .order_by(TrainingRecommendation.created_at.desc())
        ).all()
    )
    names = _names(db, {r.manager_id for r in rows} | {r.decided_by_id for r in rows})
    return [_rec_out(r, names) for r in rows]


def list_hr_recommendations(db: Session) -> list[RecommendationOut]:
    rows = list(db.scalars(select(TrainingRecommendation).order_by(TrainingRecommendation.created_at.desc())).all())
    names = _names(db, {r.manager_id for r in rows} | {r.decided_by_id for r in rows})
    return [_rec_out(r, names) for r in rows]


def decide_recommendation(db: Session, rec_id: uuid.UUID, status_str: str, note: str, actor: User,
                          meta: RequestMeta) -> RecommendationOut:
    r = db.get(TrainingRecommendation, rec_id)
    if r is None:
        raise not_found("Recommendation not found.")
    r.status = RecommendationStatus(status_str)
    r.decided_by_id = actor.id
    r.decided_at = _now()
    r.decision_note = note
    audit.record(
        db,
        "training.recommendation_decided",
        actor_id=actor.id,
        meta=meta,
        entity_type="training_recommendation",
        entity_id=r.id,
        details={"status": status_str, "note": note},
    )
    db.commit()
    names = _names(db, {r.manager_id, r.decided_by_id})
    return _rec_out(r, names)


def assign_refresher(db: Session, a: TrainingAssignment, due_date: date | None, reason: str, actor: User,
                     meta: RequestMeta) -> tuple[TrainingAssignment, OutgoingEmail | None]:
    if a.program.status != ProgramStatus.published:
        raise conflict("not_published", "Publish this training before assigning a refresher.")
    open_exists = db.scalar(
        select(TrainingAssignment.id).where(
            TrainingAssignment.program_id == a.program_id,
            TrainingAssignment.employee_id == a.employee_id,
            TrainingAssignment.completed_at.is_(None),
        ).limit(1)
    ) is not None
    if open_exists:
        raise conflict("already_open", "This person still has this course open.")
    today = org_today()
    due = _due(a.program, due_date, today)
    new_a = TrainingAssignment(
        program_id=a.program_id,
        employee_id=a.employee_id,
        source=AssignSource.person,
        assigned_by_id=actor.id,
        due_date=due,
        refresher_reason=reason,
    )
    db.add(new_a)
    db.flush()
    new_a.events.append(TrainingAssignmentEvent(action="refresher_assigned", note=reason, actor_id=actor.id))
    emp = a.employee
    due_part = f", due {notif.short_date(due)}" if due else ""
    notif.notify(
        db,
        notif.active_user_id(emp),
        "training_assigned",
        "training",
        f"Refresher training: {a.program.title}{due_part}",
        link=f"/me/training/{new_a.id}",
        entity=("training_assignment", new_a.id),
        actor_id=actor.id,
    )
    email = _assign_email(db, emp, [a.program.title], due)
    audit.record(
        db,
        "training.refresher_assigned",
        actor_id=actor.id,
        meta=meta,
        entity_type="training_program",
        entity_id=a.program_id,
        details={"title": a.program.title, "employee_id": emp.employee_code, "reason": reason},
    )
    db.commit()
    db.refresh(new_a)
    return new_a, email
