"""Phase 9: training programs, assignment by person/department/new joiner, progress and completion."""

import io
import zipfile
from datetime import timedelta

from app.core.db import SessionLocal
from app.models import Employee, EmploymentStatus, OnboardingStatus, User
from app.services import attendance as att
from app.services import email as email_service
from tests.conftest import auth, login, make_user

TODAY = att.org_today()
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def _setup(client):
    people = {}
    for key, roles, name, email in (("hr", ["hr_admin"], "Hema Rao", "hema@example.com"),
                                    ("mgr", ["manager"], "Mohan Das", "mohan@example.com"),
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
        db.get(Employee, ids["emp"]).manager_id = ids["mgr"]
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
    for who in ("emp", "mgr", "admin"):
        code = 403 if who in ("emp", "mgr") else 200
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
    assert client.post(f"/api/v1/training/assignments/{ravi['id']}/complete", headers=h, json={"note": ""}).status_code == 422
    done = client.post(f"/api/v1/training/assignments/{ravi['id']}/complete", headers=h, json={"note": "Attended the session in person"}).json()
    assert done["state"] == "completed" and done["completed_by_hr"] and done["completed_by"] == "Hema Rao"
    esha = next(t for t in track if t["employee"]["full_name"] == "Esha Nair")
    assert client.delete(f"/api/v1/training/assignments/{esha['id']}", headers=h).json()["code"] == "completed"
    sam = next(t for t in track if t["employee"]["full_name"] == "Sam Iyer")
    assert client.delete(f"/api/v1/training/assignments/{sam['id']}", headers=h).status_code == 204

    hr_self = client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={"employee_ids": [ids["hr"]]})
    assert hr_self.json()["added"] == 1
    mine = client.get("/api/v1/me/training", headers=h).json()[0]
    assert client.post(f"/api/v1/training/assignments/{mine['id']}/complete", headers=h,
                       json={"note": "I did it"}).json()["code"] == "self_change_not_allowed"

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


def test_new_joiners_get_training_on_activation(client):
    s = _setup(client)
    h = s["hr"]
    auto = _steps(client, h, _program(client, h, "Induction", for_new_joiners=True, due_days=7)["id"])
    _publish(client, h, auto)
    _steps(client, h, _program(client, h, "Draft only", for_new_joiners=True)["id"])  # draft: not assigned
    other = _steps(client, h, _program(client, h, "Optional")["id"])
    _publish(client, h, other)

    _, _, uid = make_user(["employee"], "Nina Paul", "nina@example.com")
    with SessionLocal() as db:
        emp = db.get(User, uid).employee
        emp.onboarding_status = OnboardingStatus.submitted
        eid = str(emp.id)
        db.commit()
    email_service.OUTBOX.clear()
    r = client.post(f"/api/v1/onboarding/{eid}/activate", headers=h)
    assert r.status_code == 200, r.text
    subjects = [m["Subject"] for m in email_service.OUTBOX if m["To"] == "nina@example.com"]
    assert any("Induction" in x for x in subjects) and len(subjects) == 2
    track = client.get("/api/v1/training/assignments", headers=h, params={"q": "nina"}).json()
    assert [(t["program"]["title"], t["source"], t["due_date"]) for t in track] == [("Induction", "new_joiner", str(TODAY + timedelta(days=7)))]


def test_managers_see_their_team_only(client):
    s = _setup(client)
    h, ids = s["hr"], s["ids"]
    p = _steps(client, h, _program(client, h)["id"])
    _publish(client, h, p)
    client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={"employee_ids": [ids["emp"], ids["ops"]]})
    team = client.get("/api/v1/training/assignments", headers=s["mgr"]).json()
    assert [t["employee"]["full_name"] for t in team] == ["Esha Nair"] and not team[0]["can_complete"]
    assert client.get(f"/api/v1/training/assignments/{team[0]['id']}", headers=s["mgr"]).json()["steps"][0]["done"] is False
    other = next(t for t in client.get("/api/v1/training/assignments", headers=h).json() if t["employee"]["full_name"] == "Sam Iyer")
    assert client.get(f"/api/v1/training/assignments/{other['id']}", headers=s["mgr"]).status_code == 404
    assert client.post(f"/api/v1/training/assignments/{team[0]['id']}/complete", headers=s["mgr"], json={"note": "done"}).status_code == 403
    assert client.get("/api/v1/training/assignments", headers=s["emp"]).status_code == 403
    # People who have left can't be given new training.
    with SessionLocal() as db:
        db.get(Employee, ids["eng2"]).employment_status = EmploymentStatus.exited
        db.commit()
    r = client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={"employee_ids": [ids["eng2"]]})
    assert r.json()["code"] == "not_active"
    r = client.post(f"/api/v1/training/programs/{p['id']}/assign", headers=h, json={"department_ids": [s["dept"]["eng"]]})
    assert r.json()["added"] == 0 and r.json()["already_assigned"] == 1
