"""Phase 9: training programs, assignment by person/department/new joiner, progress and completion."""

import io
import zipfile
from datetime import timedelta
from decimal import Decimal

from app.core.db import SessionLocal
from app.models import Employee, EmployeeSalary, EmploymentStatus, OnboardingStatus, User
from app.services import attendance as att
from app.services import email as email_service
from tests.conftest import auth, login, make_user

TODAY = att.org_today()
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def _setup(client):
    people = {}
    for key, roles, name, email in (("hr", ["hr_admin"], "Hema Rao", "hema@example.com"),
                                    ("emp", ["employee"], "Esha Nair", "esha@example.com"),
                                    ("eng2", ["employee"], "Ravi Kumar", "ravi@example.com"),
                                    ("ops", ["employee"], "Sam Iyer", "sam@example.com"),
                                    ("admin", ["super_admin"], "Arun Sen", "arun@example.com")):
        people[key] = make_user(roles, name, email)
    s = {k: auth(login(client, v[0])["access_token"]) for k, v in people.items()}
    eng = client.post("/api/v1/departments", headers=s["hr"], json={"name": "Engineering"}).json()["id"]
    ops = client.post("/api/v1/departments", headers=s["hr"], json={"name": "Operations"}).json()["id"]
    with SessionLocal() as db:
        ids = {k: db.get(User, v[2]).employee_id for k, v in people.items()}
        for k in ("emp", "eng2"):
            db.get(Employee, ids[k]).department_id = eng
        db.get(Employee, ids["ops"]).department_id = ops
        db.commit()
    s["ids"] = {k: str(v) for k, v in ids.items()}
    s["dept"] = {"eng": eng, "ops": ops}
    return s


def _program(client, h, title="Code of conduct", **extra):
    r = client.post("/api/v1/training/programs", headers=h, json={"title": title, "description": "Read and agree.\n\nThanks.", **extra})
    assert r.status_code == 201, r.text
    return r.json()


def _publish(client, h, p):
    body = {k: p[k] for k in ("title", "description", "for_new_joiners", "due_days")} | {"status": "published"}
    return client.put(f"/api/v1/training/programs/{p['id']}", headers=h, json=body)


def _steps(client, h, pid):
    r = client.post(f"/api/v1/training/programs/{pid}/steps", headers=h, json={"kind": "text", "title": "Our values", "body": "Be kind."})
    assert r.status_code == 201, r.text
    r = client.post(f"/api/v1/training/programs/{pid}/steps", headers=h,
                    json={"kind": "link", "title": "Welcome video", "url": "https://example.com/video"})
    assert r.status_code == 201
    r = client.post(f"/api/v1/training/programs/{pid}/documents", headers=h, data={"title": "Policy"},
                    files={"file": ("policy.pdf", PDF, "application/pdf")})
    assert r.status_code == 201, r.text
    return r.json()


def test_building_a_program(client):
    s = _setup(client)
    h = s["hr"]
    for who in ("emp", "admin"):
        code = 403
        assert client.get("/api/v1/training/programs", headers=s[who]).status_code == code
    p = _program(client, h)
    assert p["status"] == "draft" and p["description"] == "Read and agree.\n\nThanks."
    assert client.post("/api/v1/training/programs", headers=h, json={"title": " code OF conduct "}).json()["code"] == "duplicate"
    assert _publish(client, h, p).json()["code"] == "no_steps"

    bad = client.post(f"/api/v1/training/programs/{p['id']}/steps", headers=h, json={"kind": "link", "title": "Video", "url": "example.com"})
    assert bad.status_code == 400 and "url" in bad.json()["details"]
    bad = client.post(f"/api/v1/training/programs/{p['id']}/steps", headers=h, json={"kind": "text", "title": "Empty"})
    assert "body" in bad.json()["details"]
    exe = client.post(f"/api/v1/training/programs/{p['id']}/documents", headers=h,
                      files={"file": ("x.exe", b"MZ\x90\x00", "application/octet-stream")})
    assert exe.json()["code"] == "unsupported_file"
    # A real Word file is fine; a zip pretending to be one isn't.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
    assert client.post(f"/api/v1/training/programs/{p['id']}/documents", headers=h,
                       files={"file": ("guide.docx", buf.getvalue(), "application/octet-stream")}).status_code == 201
    fake = io.BytesIO()
    with zipfile.ZipFile(fake, "w") as z:
        z.writestr("a.txt", "hi")
    assert client.post(f"/api/v1/training/programs/{p['id']}/documents", headers=h,
                       files={"file": ("guide.docx", fake.getvalue(), "application/octet-stream")}).json()["code"] == "unsupported_file"

    p = _steps(client, h, p["id"])
    assert [x["kind"] for x in p["steps"]] == ["document", "text", "link", "document"] and p["steps"][0]["file_name"] == "guide.docx"
    ids = [x["id"] for x in p["steps"]]
    p = client.put(f"/api/v1/training/programs/{p['id']}/order", headers=h, json={"step_ids": list(reversed(ids))}).json()
    assert [x["id"] for x in p["steps"]] == list(reversed(ids))
    assert client.put(f"/api/v1/training/programs/{p['id']}/order", headers=h, json={"step_ids": ids[:2]}).json()["code"] == "invalid_order"
    p = client.delete(f"/api/v1/training/programs/{p['id']}/steps/{ids[0]}", headers=h).json()
    assert len(p["steps"]) == 3 and [x["position"] for x in p["steps"]] == [0, 1, 2]
    doc = next(x for x in p["steps"] if x["kind"] == "document")
    f = client.get(f"/api/v1/training/programs/{p['id']}/steps/{doc['id']}/file", headers=h)
    assert f.status_code == 200 and f.content == PDF

    assert _publish(client, h, p).json()["status"] == "published"
    listed = client.get("/api/v1/training/programs", headers=h).json()
    assert listed[0]["step_count"] == 3 and listed[0]["counts"]["assigned"] == 0
    # A draft with nobody assigned can be deleted.
    d = _program(client, h, "Scratch")
    assert client.delete(f"/api/v1/training/programs/{d['id']}", headers=h).status_code == 204


def test_assign_progress_and_complete(client):
    s = _setup(client)
    h, ids = s["hr"], s["ids"]
    p = _program(client, h, due_days=14)
    assert client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h,
                       json={"employee_ids": [ids["ops"]]}).json()["code"] == "not_published"
    p = _steps(client, h, p["id"])
    _publish(client, h, p)
    assert client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={}).json()["code"] == "nobody"
    assert client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h,
                       json={"employee_ids": [ids["ops"]], "due_date": str(TODAY - timedelta(days=1))}).json()["code"] == "past_due"

    email_service.OUTBOX.clear()
    r = client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h,
                    json={"department_ids": [s["dept"]["eng"]], "employee_ids": [ids["ops"]]})
    assert r.status_code == 200 and r.json()["added"] == 3 and r.json()["names"] == ["Esha Nair", "Ravi Kumar", "Sam Iyer"]
    assert sorted(m["To"] for m in email_service.OUTBOX) == ["esha@example.com", "ravi@example.com", "sam@example.com"]
    assert "Code of conduct" in email_service.OUTBOX[0]["Subject"]
    again = client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={"department_ids": [s["dept"]["eng"]]}).json()
    assert again["added"] == 0 and again["already_assigned"] == 2

    mine = client.get("/api/v1/me/training", headers=s["emp"]).json()
    assert len(mine) == 1 and mine[0]["source"] == "department" and mine[0]["state"] == "not_started"
    assert mine[0]["due_date"] == str(TODAY + timedelta(days=14)) and mine[0]["steps_total"] == 3
    aid = mine[0]["id"]
    one = client.get(f"/api/v1/me/training/{aid}", headers=s["emp"]).json()
    assert one["can_tick"] and one["description"].startswith("Read") and [x["done"] for x in one["steps"]] == [False] * 3
    # Others can't open it.
    assert client.get(f"/api/v1/me/training/{aid}", headers=s["eng2"]).status_code == 404
    doc = next(x for x in one["steps"] if x["kind"] == "document")
    assert client.get(f"/api/v1/me/training/{aid}/steps/{doc['id']}/file", headers=s["emp"]).content == PDF
    assert client.get(f"/api/v1/me/training/{aid}/steps/{doc['id']}/file", headers=s["eng2"]).status_code == 404

    step_ids = [x["id"] for x in one["steps"]]
    one = client.put(f"/api/v1/me/training/{aid}/steps/{step_ids[0]}", headers=s["emp"], json={"done": True}).json()
    assert one["state"] == "in_progress" and one["steps_done"] == 1 and one["started_at"]
    one = client.put(f"/api/v1/me/training/{aid}/steps/{step_ids[0]}", headers=s["emp"], json={"done": False}).json()
    assert one["steps_done"] == 0 and one["state"] == "in_progress"
    for sid in step_ids:
        one = client.put(f"/api/v1/me/training/{aid}/steps/{sid}", headers=s["emp"], json={"done": True}).json()
    assert one["state"] == "completed" and one["completed_by"] == "Esha Nair" and not one["completed_by_hr"] and not one["can_tick"]
    locked = client.put(f"/api/v1/me/training/{aid}/steps/{step_ids[0]}", headers=s["emp"], json={"done": False})
    assert locked.json()["code"] == "completed"

    # HR tracks progress and can mark someone complete with a note, but not themselves.
    track = client.get("/api/v1/training/assignments", headers=h, params={"program_id": p["id"]}).json()
    assert {t["employee"]["full_name"]: t["state"] for t in track} == {"Esha Nair": "completed", "Ravi Kumar": "not_started",
                                                                       "Sam Iyer": "not_started"}
    assert [t["employee"]["full_name"] for t in client.get("/api/v1/training/assignments", headers=h,
                                                            params={"state": "completed"}).json()] == ["Esha Nair"]
    assert len(client.get("/api/v1/training/assignments", headers=h, params={"department_id": s["dept"]["ops"]}).json()) == 1
    ravi = next(t for t in track if t["employee"]["full_name"] == "Ravi Kumar")
    assert ravi["can_complete"] and ravi["can_unassign"]
    assert client.post(f"/api/v1/training/assignments/{ravi['id']}/complete", headers=h, data={"note": ""}).status_code == 422
    assert client.post(f"/api/v1/training/assignments/{ravi['id']}/complete", headers=h,
                       data={"note": "Attended the session in person"}).status_code == 422
    done = client.post(
        f"/api/v1/training/assignments/{ravi['id']}/complete",
        headers=h,
        data={"note": "Attended the session in person"},
        files={"file": ("cert.pdf", b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF", "application/pdf")},
    ).json()
    assert done["state"] == "completed" and done["completed_by_hr"] and done["completed_by"] == "Hema Rao"
    assert client.get(f"/api/v1/training/assignments/{ravi['id']}/evidence", headers=h).status_code == 200
    assert client.get(f"/api/v1/training/assignments/{ravi['id']}/evidence", headers=s["emp"]).status_code == 404
    esha = next(t for t in track if t["employee"]["full_name"] == "Esha Nair")
    assert client.delete(f"/api/v1/training/assignments/{esha['id']}", headers=h).json()["code"] == "completed"
    sam = next(t for t in track if t["employee"]["full_name"] == "Sam Iyer")
    assert client.delete(f"/api/v1/training/assignments/{sam['id']}", headers=h).status_code == 204

    hr_self = client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={"employee_ids": [ids["hr"]]})
    assert hr_self.json()["added"] == 1
    mine = client.get("/api/v1/me/training", headers=h).json()[0]
    assert client.post(f"/api/v1/training/assignments/{mine['id']}/complete", headers=h,
                       data={"note": "I did it"},
                       files={"file": ("cert.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")}).json()["code"] == "self_change_not_allowed"

    counts = client.get(f"/api/v1/training/programs/{p['id']}", headers=h).json()["counts"]
    assert counts == {"assigned": 3, "not_started": 1, "in_progress": 0, "completed": 2, "overdue": 0}
    # Assigned training keeps the program from going back to draft or being deleted; archiving is fine.
    body = {k: p[k] for k in ("title", "description", "for_new_joiners", "due_days")}
    assert client.put(f"/api/v1/training/programs/{p['id']}", headers=h, json=body | {"status": "draft"}).json()["code"] == "assigned"
    assert client.delete(f"/api/v1/training/programs/{p['id']}", headers=h).json()["code"] == "assigned"
    assert client.put(f"/api/v1/training/programs/{p['id']}", headers=h, json=body | {"status": "archived"}).json()["status"] == "archived"
    assert client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h,
                       json={"employee_ids": [ids["ops"]]}).json()["code"] == "not_published"
    assert client.get("/api/v1/training/programs", headers=h).json() == []
    assert len(client.get("/api/v1/training/programs", headers=h, params={"status": "archived"}).json()) == 1


def test_overdue_and_removed_steps(client):
    s = _setup(client)
    h, ids = s["hr"], s["ids"]
    p = _steps(client, h, _program(client, h)["id"])
    _publish(client, h, p)
    client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={"employee_ids": [ids["emp"], ids["eng2"]],
                                                                               "due_date": str(TODAY)})
    with SessionLocal() as db:
        from app.models import TrainingAssignment
        for a in db.query(TrainingAssignment).all():
            a.due_date = TODAY - timedelta(days=1)
        db.commit()
    mine = client.get("/api/v1/me/training", headers=s["emp"]).json()[0]
    assert mine["overdue"] is True
    assert len(client.get("/api/v1/training/assignments", headers=h, params={"state": "overdue"}).json()) == 2
    # Esha ticks two of three; when HR removes the last step she's done.
    one = client.get(f"/api/v1/me/training/{mine['id']}", headers=s["emp"]).json()
    for st in one["steps"][:2]:
        client.put(f"/api/v1/me/training/{mine['id']}/steps/{st['id']}", headers=s["emp"], json={"done": True})
    client.delete(f"/api/v1/training/programs/{p['id']}/steps/{one['steps'][2]['id']}", headers=h)
    mine = client.get("/api/v1/me/training", headers=s["emp"]).json()[0]
    assert mine["state"] == "completed" and mine["overdue"] is False
    # Adding a step to a published program adds it for those still going.
    client.post(f"/api/v1/training/programs/{p['id']}/steps", headers=h, json={"kind": "text", "title": "New rule", "body": "Read it."})
    ravi = client.get("/api/v1/me/training", headers=s["eng2"]).json()[0]
    assert ravi["steps_total"] == 3 and ravi["state"] == "not_started"


def test_new_joiners_get_training_when_signed_offer_uploaded(client):
    s = _setup(client)
    h = s["hr"]
    auto = _steps(client, h, _program(client, h, "Induction", for_new_joiners=True, due_days=7)["id"])
    _publish(client, h, auto)
    _steps(client, h, _program(client, h, "Draft only", for_new_joiners=True)["id"])  # draft: not assigned
    other = _steps(client, h, _program(client, h, "Optional")["id"])
    _publish(client, h, other)

    nina_code, _, uid = make_user(["employee"], "Nina Paul", "nina@example.com")
    _, _, mgr_uid = make_user(["employee", "manager"], "Mani Boss", "mani@example.com")
    with SessionLocal() as db:
        emp = db.get(User, uid).employee
        emp.onboarding_status = OnboardingStatus.offer_released
        emp.reporting_manager_id = db.get(User, mgr_uid).employee_id
        emp.bank_account_encrypted = "enc"
        emp.bank_ifsc = "HDFC0001234"
        emp.bank_name = "HDFC Bank"
        db.add(EmployeeSalary(employee_id=emp.id, effective_from=TODAY, annual_ctc=Decimal("600000")))
        eid = str(emp.id)
        db.commit()
    nina = auth(login(client, nina_code)["access_token"])
    email_service.OUTBOX.clear()
    up = client.post("/api/v1/onboarding/me/signed-offer", headers=nina,
                     files={"file": ("signed.pdf", b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF", "application/pdf")})
    assert up.status_code == 201, up.text
    subjects = [m["Subject"] for m in email_service.OUTBOX if m["To"] == "nina@example.com"]
    assert any("Induction" in x for x in subjects)
    track = client.get("/api/v1/training/assignments", headers=h, params={"q": "nina"}).json()
    assert [(t["program"]["title"], t["source"], t["due_date"]) for t in track] == [("Induction", "new_joiner", str(TODAY + timedelta(days=7)))]

    # HR cannot activate until Nina finishes the assigned training.
    assert client.post(f"/api/v1/onboarding/{eid}/activate", headers=h).status_code == 400
    aid = track[0]["id"]
    detail = client.get(f"/api/v1/me/training/{aid}", headers=nina).json()
    for step in detail["steps"]:
        assert client.put(f"/api/v1/me/training/{aid}/steps/{step['id']}", headers=nina, json={"done": True}).status_code == 200
    r = client.post(f"/api/v1/onboarding/{eid}/activate", headers=h)
    assert r.status_code == 200, r.text


def test_only_hr_tracks_and_leavers_get_nothing(client):
    s = _setup(client)
    h, ids = s["hr"], s["ids"]
    p = _steps(client, h, _program(client, h)["id"])
    _publish(client, h, p)
    client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={"employee_ids": [ids["emp"], ids["ops"]]})
    track = client.get("/api/v1/training/assignments", headers=h).json()
    for who in ("emp", "admin"):
        assert client.get("/api/v1/training/assignments", headers=s[who]).status_code == 403
        assert client.get(f"/api/v1/training/assignments/{track[0]['id']}", headers=s[who]).status_code == 403
    # People who have left can't be given new training.
    with SessionLocal() as db:
        db.get(Employee, ids["eng2"]).employment_status = EmploymentStatus.exited
        db.commit()
    r = client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={"employee_ids": [ids["eng2"]]})
    assert r.json()["code"] == "not_active"
    r = client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={"department_ids": [s["dept"]["eng"]]})
    assert r.json()["added"] == 0 and r.json()["already_assigned"] == 1


def test_f1_mandatory_course_requires_quiz_to_publish(client):
    s = _setup(client)
    h = s["hr"]
    # Mandatory course with only a text step cannot be published (409)
    mand = client.post("/api/v1/training/programs", headers=h,
                       json={"title": "POSH Policy", "is_mandatory": True}).json()
    _steps(client, h, mand["id"])
    res = client.put(f"/api/v1/training/programs/{mand['id']}", headers=h,
                     json={"title": mand["title"], "is_mandatory": True, "status": "published"})
    assert res.status_code == 409 and res.json()["code"] == "quiz_required"

    # Non-mandatory course publishes as today
    opt = _steps(client, h, _program(client, h, title="Optional Tips")["id"])
    _publish(client, h, opt)


def test_f2_quiz_answers_hidden_attempts_lock_hr_reset_and_manager_blocked(client):
    s = _setup(client)
    h = s["hr"]
    emp_h = s["emp"]
    mgr_code, _, _ = make_user(["manager"], name="Manoj Mgr", email="manoj.f2@example.com")
    mgr_h = auth(login(client, mgr_code)["access_token"])

    prog = client.post("/api/v1/training/programs", headers=h, json={
        "title": "InfoSec Quiz",
        "is_mandatory": True,
        "pass_mark_percent": 100,
        "max_attempts": 1,
    }).json()
    with_step = client.post(f"/api/v1/training/programs/{prog['id']}/steps", headers=h, json={
        "kind": "quiz",
        "title": "Assessment",
        "quiz_questions": [
            {"question": "Lock screen?", "options": ["Never", "Always"], "correct_index": 1},
            {"question": "Share password?", "options": ["No", "Yes"], "correct_index": 0},
        ],
    }).json()
    step_id = with_step["steps"][0]["id"]
    _publish(client, h, with_step)
    client.post(f"/api/v1/training/programs/{prog['id']}/assign", headers=h, json={"employee_ids": [s["ids"]["emp"]]})

    aid = client.get("/api/v1/me/training", headers=emp_h).json()[0]["id"]
    det = client.get(f"/api/v1/me/training/{aid}", headers=emp_h).json()
    # Correct answers are never sent to the browser
    for q in det["steps"][0]["quiz_questions"]:
        assert "correct_index" not in q

    # Attempt 1 fails (50% < 100%)
    fail = client.post(f"/api/v1/me/training/{aid}/steps/{step_id}/quiz", headers=emp_h, json={"answers": [0, 0]})
    assert fail.status_code == 200 and fail.json()["quiz_locked"] is True and fail.json()["best_score"] == 50

    # Extra attempt after limit is refused (409)
    assert client.post(f"/api/v1/me/training/{aid}/steps/{step_id}/quiz", headers=emp_h, json={"answers": [1, 0]}).status_code == 409

    # HR allows another attempt with a reason -> employee can submit and pass -> ticks step and completes
    rem = client.post(f"/api/v1/training/assignments/{aid}/allow-attempt", headers=h, json={"note": "Coaching completed"})
    assert rem.status_code == 200 and rem.json()["quiz_locked"] is False and rem.json()["extra_attempts"] == 1
    pas = client.post(f"/api/v1/me/training/{aid}/steps/{step_id}/quiz", headers=emp_h, json={"answers": [1, 0]})
    assert pas.status_code == 200 and pas.json()["quiz_passed"] is True and pas.json()["state"] == "completed"

    # Manager cannot see training results (403 on HR tracker / 404 on employee endpoint)
    assert client.get("/api/v1/training/assignments", headers=mgr_h).status_code == 403
    assert client.get(f"/api/v1/me/training/{aid}", headers=mgr_h).status_code == 404


def test_f3_overdue_reminder_and_escalation_job(client, monkeypatch):
    from datetime import timedelta

    from app.services import email as email_service
    from app.services import training as tr_svc

    s = _setup(client)
    h = s["hr"]
    mgr_code, _, _ = make_user(["manager"], name="Manoj Mgr", email="manoj.f3@example.com")
    with SessionLocal() as db:
        from sqlalchemy import select
        mgr_id = db.scalar(select(Employee.id).where(Employee.full_name == "Manoj Mgr"))
        emp = db.get(Employee, s["ids"]["emp"])
        emp.reporting_manager_id = mgr_id
        db.commit()

    p = _steps(client, h, _program(client, h, title="Safety Course")["id"])
    _publish(client, h, p)
    today = tr_svc.org_today()
    client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={
        "employee_ids": [s["ids"]["emp"], s["ids"]["ops"]],
        "due_date": (today + timedelta(days=1)).isoformat(),
    })

    # Complete ops's assignment -> never reminded
    ops_aid = client.get("/api/v1/me/training", headers=s["ops"]).json()[0]["id"]
    client.post(
        f"/api/v1/training/assignments/{ops_aid}/complete",
        headers=h,
        data={"note": "Completed externally"},
        files={"file": ("cert.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
    )

    # Day after due date (today + 2): employee gets reminder once
    monkeypatch.setattr(tr_svc, "org_today", lambda: today + timedelta(days=2))
    email_service.OUTBOX.clear()
    with SessionLocal() as db:
        for e in tr_svc.send_overdue_reminders_and_escalations(db):
            email_service.deliver(e)
    assert [m["To"] for m in email_service.OUTBOX] == ["esha@example.com"]
    # Running again sends nothing
    email_service.OUTBOX.clear()
    with SessionLocal() as db:
        assert tr_svc.send_overdue_reminders_and_escalations(db) == []

    # 7 days after reminder (today + 9): active manager + HR get escalation once; no progress/scores in manager email
    monkeypatch.setattr(tr_svc, "org_today", lambda: today + timedelta(days=9))
    with SessionLocal() as db:
        for e in tr_svc.send_overdue_reminders_and_escalations(db):
            email_service.deliver(e)
    recipients = {m["To"] for m in email_service.OUTBOX}
    assert "manoj.f3@example.com" in recipients
    mgr_msg = next(m for m in email_service.OUTBOX if m["To"] == "manoj.f3@example.com")
    mgr_body = str(mgr_msg)
    assert "Esha Nair" in mgr_body and "Safety Course" in mgr_body
    assert "score" not in mgr_body.lower() and "step" not in mgr_body.lower()

    # Running again sends nothing
    email_service.OUTBOX.clear()
    with SessionLocal() as db:
        assert tr_svc.send_overdue_reminders_and_escalations(db) == []

    # Manager without the Manager role: manager gets no email, HR still does
    with SessionLocal() as db:
        from app.models import User
        emp2 = db.get(Employee, s["ids"]["eng2"])
        emp2.reporting_manager_id = mgr_id
        mgr_user = db.get(User, mgr_id)
        if mgr_user is None:
            mgr_user = db.scalar(select(User).where(User.employee_id == mgr_id))
        mgr_user.roles = []
        db.commit()
    r_asg = client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={
        "employee_ids": [s["ids"]["eng2"]],
        "due_date": (today + timedelta(days=10)).isoformat(),
    })
    assert r_asg.status_code == 200 and r_asg.json()["added"] == 1
    monkeypatch.setattr(tr_svc, "org_today", lambda: today + timedelta(days=11))
    with SessionLocal() as db:
        tr_svc.send_overdue_reminders_and_escalations(db)
    monkeypatch.setattr(tr_svc, "org_today", lambda: today + timedelta(days=19))
    email_service.OUTBOX.clear()
    with SessionLocal() as db:
        for e in tr_svc.send_overdue_reminders_and_escalations(db):
            email_service.deliver(e)
    assert all(m["To"] != "manoj.f3@example.com" for m in email_service.OUTBOX)
    assert len(email_service.OUTBOX) >= 1


def test_f4_hr_actions_reasons_and_director_escalation(client):
    from datetime import timedelta

    from app.services import email as email_service
    from app.services import training as tr_svc

    s = _setup(client)
    h = s["hr"]
    emp_h = s["emp"]
    dir_role = client.post("/api/v1/roles", headers=s["admin"], json={
        "name": "Director Training", "permissions": ["training.escalations"],
    }).json()
    dir_code, dir_pw, _ = make_user([dir_role["code"]], name="Divya Dir", email="divya.f4@example.com")

    prog = client.post("/api/v1/training/programs", headers=h, json={"title": "Ethics Quiz", "is_mandatory": True}).json()
    with_step = client.post(f"/api/v1/training/programs/{prog['id']}/steps", headers=h, json={
        "kind": "quiz", "title": "Quiz",
        "quiz_questions": [{"question": "Q1?", "options": ["A", "B"], "correct_index": 0}],
    }).json()
    sid = with_step["steps"][0]["id"]
    _publish(client, h, with_step)
    client.post(f"/api/v1/training/programs/{prog['id']}/assign", headers=h, json={"employee_ids": [s["ids"]["emp"]]})
    aid = client.get("/api/v1/me/training", headers=emp_h).json()[0]["id"]

    # Each action requires a reason (422 when missing)
    today = tr_svc.org_today()
    assert client.post(
        f"/api/v1/training/assignments/{aid}/due-date",
        headers=h,
        json={"due_date": (today + timedelta(days=5)).isoformat()},
    ).status_code == 422
    assert client.post(f"/api/v1/training/assignments/{aid}/retake", headers=h, json={}).status_code == 422
    assert client.post(f"/api/v1/training/assignments/{aid}/escalate", headers=h, json={}).status_code == 422

    # Change due date resets reminder/escalation
    dd = client.post(f"/api/v1/training/assignments/{aid}/due-date", headers=h,
                     json={"due_date": (today + timedelta(days=10)).isoformat(), "note": "On medical leave"})
    assert dd.status_code == 200 and any(e["action"] == "due_date_changed" for e in dd.json()["events"])

    # Fail quiz once, then require retake -> resets attempts
    client.post(f"/api/v1/me/training/{aid}/steps/{sid}/quiz", headers=emp_h, json={"answers": [1]})
    ret = client.post(f"/api/v1/training/assignments/{aid}/retake", headers=h, json={"note": "Updated course"})
    assert ret.status_code == 200 and ret.json()["attempts_used"] == 0

    # Escalate to Director -> reaches only training.escalations holders
    email_service.OUTBOX.clear()
    esc = client.post(f"/api/v1/training/assignments/{aid}/escalate", headers=h, json={"note": "Repeatedly overdue"})
    assert esc.status_code == 200
    assert [m["To"] for m in email_service.OUTBOX] == ["divya.f4@example.com"]


def test_f5_complete_refuses_docx_evidence(client):
    import zipfile
    from io import BytesIO

    s = _setup(client)
    h = s["hr"]
    p = _steps(client, h, _program(client, h, title="Evidence Course")["id"])
    _publish(client, h, p)
    client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={"employee_ids": [s["ids"]["emp"]]})
    aid = client.get("/api/v1/me/training", headers=s["emp"]).json()[0]["id"]

    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")
    docx_bytes = buf.getvalue()

    bad = client.post(
        f"/api/v1/training/assignments/{aid}/complete",
        headers=h,
        data={"note": "External cert"},
        files={"file": ("cert.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert bad.status_code == 400

    ok = client.post(
        f"/api/v1/training/assignments/{aid}/complete",
        headers=h,
        data={"note": "External cert"},
        files={"file": ("cert.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
    )
    assert ok.status_code == 200


def test_f6_manager_recommends_training(client):
    s = _setup(client)
    h = s["hr"]
    mgr_code, _, _ = make_user(["manager"], name="Manoj Mgr", email="manoj.f6@example.com")
    mgr_h = auth(login(client, mgr_code)["access_token"])
    with SessionLocal() as db:
        from sqlalchemy import select
        mgr_id = db.scalar(select(Employee.id).where(Employee.full_name == "Manoj Mgr"))
        emp = db.get(Employee, s["ids"]["emp"])
        emp.reporting_manager_id = mgr_id
        db.commit()

    # Employee cannot open/use recommend endpoint (403)
    assert client.post("/api/v1/team/training/recommendations", headers=s["emp"],
                       json={"employee_ids": [s["ids"]["emp"]], "topic": "SQL", "reason": "Project need"}).status_code == 403

    # Manager cannot recommend for someone outside their direct reports (404)
    assert client.post("/api/v1/team/training/recommendations", headers=mgr_h,
                       json={"employee_ids": [s["ids"]["ops"]], "topic": "SQL", "reason": "Project need"}).status_code == 404

    # Manager recommends for direct report -> HR sees it and marks Assigned
    rec = client.post("/api/v1/team/training/recommendations", headers=mgr_h,
                      json={"employee_ids": [s["ids"]["emp"]], "topic": "Cloud Security", "reason": "New client"})
    assert rec.status_code == 201 and rec.json()[0]["status"] == "pending"

    hr_list = client.get("/api/v1/training/recommendations", headers=h).json()
    assert len(hr_list) == 1
    dec = client.post(f"/api/v1/training/recommendations/{hr_list[0]['id']}/decide", headers=h,
                      json={"status": "assigned", "note": "Assigned InfoSec course"}).json()
    assert dec["status"] == "assigned"
    assert client.get("/api/v1/team/training/recommendations", headers=mgr_h).json()[0]["status"] == "assigned"


def test_f7_assign_refresher_history_and_open_course_refused(client):
    s = _setup(client)
    h = s["hr"]
    p = _steps(client, h, _program(client, h, title="Annual Compliance")["id"])
    _publish(client, h, p)
    client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={"employee_ids": [s["ids"]["emp"]]})
    aid1 = client.get("/api/v1/me/training", headers=s["emp"]).json()[0]["id"]

    # Refused while course is still open (409)
    assert client.post(f"/api/v1/training/assignments/{aid1}/refresher", headers=h,
                       json={"note": "Annual refresher"}).status_code == 409

    # Complete first assignment
    client.post(
        f"/api/v1/training/assignments/{aid1}/complete",
        headers=h,
        data={"note": "Completed initial"},
        files={"file": ("cert.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
    )

    # Assign refresher -> creates new assignment, old record stays
    ref = client.post(f"/api/v1/training/assignments/{aid1}/refresher", headers=h,
                      json={"note": "2027 annual refresher"})
    assert ref.status_code == 201 and ref.json()["id"] != aid1 and ref.json()["refresher_reason"] == "2027 annual refresher"
    mine = client.get("/api/v1/me/training", headers=s["emp"]).json()
    assert len(mine) == 2 and {x["id"] for x in mine} == {aid1, ref.json()["id"]}

    # Refused again while new refresher is open
    assert client.post(f"/api/v1/training/assignments/{aid1}/refresher", headers=h,
                       json={"note": "Duplicate refresher"}).status_code == 409
