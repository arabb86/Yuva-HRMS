"""Phase 4: resignations, exits, the exit checklist, and switching off access after the last day."""

from datetime import date, timedelta

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import AuditLog, Employee, User
from app.seed import ensure_exit_checklist
from app.services import offboarding as svc
from app.services.onboarding import org_today
from tests.conftest import PASSWORD, auth, login, make_user


def _setup(client):
    """HR, another employee and the System Admin, all signed in."""
    with SessionLocal() as db:
        ensure_exit_checklist(db)
    hr_code, _, hr_uid = make_user(["hr_admin"], "Hema Rao", "hema@example.com")
    mgr_code, _, _ = make_user(["super_admin"], "Arun Sen", "arun@example.com")
    emp_code, _, emp_uid = make_user(["employee"], "Esha Nair", "esha@example.com")
    other_code, _, _ = make_user(["employee"], "Omar Khan", "omar@example.com")
    with SessionLocal() as db:
        emp = db.get(User, emp_uid).employee
        emp.date_of_joining = date(2024, 1, 1)
        db.commit()
        emp_id = str(emp.id)
        hr_emp_id = str(db.get(User, hr_uid).employee_id)
    return {
        "hr": auth(login(client, hr_code)["access_token"]),
        "mgr": auth(login(client, mgr_code)["access_token"]),
        "emp": auth(login(client, emp_code)["access_token"]),
        "other": auth(login(client, other_code)["access_token"]),
        "emp_id": emp_id, "emp_code": emp_code, "hr_emp_id": hr_emp_id,
    }


def test_resignation_accept_checklist_and_automatic_cut_off(client):
    s = _setup(client)
    asked = (org_today() + timedelta(days=60)).isoformat()

    r = client.post("/api/v1/me/resignation", headers=s["emp"], json={"requested_last_day": asked, "reason": "Moving cities"})
    assert r.status_code == 201, r.text
    case = r.json()
    assert case["status"] == "requested" and case["viewer"]["can_withdraw"] and case["items"] == []
    assert client.post("/api/v1/me/resignation", headers=s["emp"], json={"requested_last_day": asked}).status_code == 409

    # HR sees it waiting for review; nobody else can see it, the System Admin included.
    assert [x["id"] for x in client.get("/api/v1/exits?status=requested", headers=s["hr"]).json()] == [case["id"]]
    assert client.get("/api/v1/exits/summary", headers=s["hr"]).json()["requested"] == 1
    assert client.get(f"/api/v1/employees/{s['emp_id']}/exit", headers=s["mgr"]).status_code == 404
    assert client.get(f"/api/v1/exits/{case['id']}", headers=s["other"]).status_code == 404
    assert client.get("/api/v1/exits", headers=s["mgr"]).status_code == 403
    assert client.post(f"/api/v1/exits/{case['id']}/accept", headers=s["mgr"], json={"last_working_day": asked}).status_code == 404

    # HR accepts with an agreed day: the 8-item checklist is copied and the date shows on the profile.
    agreed = (org_today() + timedelta(days=20)).isoformat()
    r = client.post(f"/api/v1/exits/{case['id']}/accept", headers=s["hr"], json={"last_working_day": agreed})
    assert r.status_code == 200, r.text
    case = r.json()
    assert case["status"] == "scheduled" and case["last_working_day"] == agreed and case["progress_total"] == 8
    assert case["days_left"] == 20 and not case["viewer"]["can_complete"]
    assert client.get(f"/api/v1/employees/{s['emp_id']}", headers=s["hr"]).json()["date_of_exit"] == agreed
    assert client.post("/api/v1/me/resignation/withdraw", headers=s["emp"]).status_code == 409

    # HR ticks every item; nobody else can.
    signoff = next(i for i in case["items"] if i["title"] == "Manager sign-off")
    laptop = next(i for i in case["items"] if i["title"].startswith("Return laptop"))
    assert all(i["can_tick"] for i in case["items"])
    r = client.patch(f"/api/v1/exits/{case['id']}/items/{signoff['id']}", headers=s["hr"], json={"done": True, "note": "Docs shared"})
    assert r.status_code == 200 and r.json()["progress_done"] == 1
    assert next(i for i in r.json()["items"] if i["id"] == signoff["id"])["done_by"] == "Hema Rao"
    assert client.patch(f"/api/v1/exits/{case['id']}/items/{laptop['id']}", headers=s["mgr"], json={"done": True}).status_code == 404
    assert client.patch(f"/api/v1/exits/{case['id']}/items/{laptop['id']}", headers=s["hr"], json={"done": True}).status_code == 200
    assert client.patch(f"/api/v1/exits/{case['id']}/items/{laptop['id']}", headers=s["emp"], json={"done": False}).status_code == 403

    # Completing early is refused.
    assert client.post(f"/api/v1/exits/{case['id']}/complete", headers=s["hr"]).json()["code"] == "too_early"

    # The day after the last working day the job switches everything off.
    last = date.fromisoformat(agreed)
    with SessionLocal() as db:
        assert svc.complete_due_exits(db, today=last) == 0
        assert svc.complete_due_exits(db, today=last + timedelta(days=1)) == 1
        assert svc.complete_due_exits(db, today=last + timedelta(days=1)) == 0
        emp = db.get(Employee, s["emp_id"])
        assert emp.employment_status.value == "exited" and emp.user.is_active is False
        assert db.scalar(select(AuditLog).where(AuditLog.action == "offboarding.completed")).details["automatic"] is True
    assert client.get("/api/v1/me", headers=s["emp"]).status_code == 401
    r = client.post("/api/v1/auth/login", json={"employee_id": s["emp_code"], "password": "Correct-horse-9battery"})
    assert r.status_code in (401, 403)
    done = client.get(f"/api/v1/exits/{case['id']}", headers=s["hr"]).json()
    assert done["status"] == "completed" and done["settlement_status"] == "pending_payroll"
    # The record stays, and the history tells the story.
    notes = [h["note"] for h in client.get(f"/api/v1/employees/{s['emp_id']}/history", headers=s["hr"]).json()["items"]]
    assert "Resignation submitted" in notes and "Resignation accepted" in notes
    assert any(n and n.startswith("Left the company") for n in notes)


def test_hr_starts_changes_cancels_and_completes(client):
    s = _setup(client)
    start = {"employee_id": s["emp_id"], "exit_type": "termination", "last_working_day": org_today().isoformat(), "reason": "Internal"}
    assert client.post("/api/v1/exits", headers=s["mgr"], json=start).status_code == 403
    bad = {**start, "last_working_day": "2023-06-01"}
    assert client.post("/api/v1/exits", headers=s["hr"], json=bad).json()["details"]["last_working_day"]

    r = client.post("/api/v1/exits", headers=s["hr"], json=start)
    assert r.status_code == 201, r.text
    case = r.json()
    assert case["status"] == "scheduled" and case["reason"] == "Internal"
    assert client.post("/api/v1/exits", headers=s["hr"], json=start).json()["code"] == "exit_exists"
    # The employee sees their exit but not HR's actions.
    mine = client.get("/api/v1/me/exit", headers=s["emp"]).json()
    assert mine["id"] == case["id"] and not mine["viewer"]["can_cancel"]

    later = (org_today() + timedelta(days=5)).isoformat()
    r = client.patch(f"/api/v1/exits/{case['id']}", headers=s["hr"], json={"last_working_day": later, "exit_type": "contract_end"})
    assert r.json()["last_working_day"] == later and r.json()["exit_type"] == "contract_end"

    r = client.post(f"/api/v1/exits/{case['id']}/cancel", headers=s["hr"], json={"reason": "Contract extended"})
    assert r.json()["status"] == "cancelled"
    assert client.get(f"/api/v1/employees/{s['emp_id']}", headers=s["hr"]).json()["date_of_exit"] is None
    assert client.get("/api/v1/me/exit", headers=s["emp"]).json() is None

    # A new exit can be started after a cancelled one, and HR can complete it on the last day itself.
    r = client.post("/api/v1/exits", headers=s["hr"], json=start)
    case = r.json()
    assert case["viewer"]["can_complete"]
    r = client.post(f"/api/v1/exits/{case['id']}/complete", headers=s["hr"])
    assert r.status_code == 200 and r.json()["status"] == "completed"
    assert client.get("/api/v1/me", headers=s["emp"]).status_code == 401
    assert client.post("/api/v1/exits", headers=s["hr"], json=start).json()["code"] == "not_active"


def test_withdraw_and_no_self_processing(client):
    s = _setup(client)
    day = (org_today() + timedelta(days=10)).isoformat()
    assert client.post("/api/v1/me/resignation", headers=s["emp"], json={"requested_last_day": "2020-01-01"}).status_code == 400
    client.post("/api/v1/me/resignation", headers=s["emp"], json={"requested_last_day": day})
    assert client.post("/api/v1/me/resignation/withdraw", headers=s["emp"]).status_code == 204
    assert client.get("/api/v1/me/exit", headers=s["emp"]).json() is None
    assert client.get("/api/v1/exits?status=cancelled", headers=s["hr"]).json()[0]["status"] == "cancelled"

    # HR can resign, but can't accept or process their own exit.
    r = client.post("/api/v1/me/resignation", headers=s["hr"], json={"requested_last_day": day})
    assert r.status_code == 201
    r = client.post(f"/api/v1/exits/{r.json()['id']}/accept", headers=s["hr"], json={"last_working_day": day})
    assert r.json()["code"] == "self_change_not_allowed"
    r = client.post("/api/v1/exits", headers=s["hr"], json={"employee_id": s["hr_emp_id"], "exit_type": "other",
                                                            "last_working_day": day})
    assert r.json()["code"] == "self_change_not_allowed"


def test_checklist_template(client):
    s = _setup(client)
    items = client.get("/api/v1/exit-checklist", headers=s["hr"]).json()
    assert len(items) == 8
    assert client.get("/api/v1/exit-checklist", headers=s["mgr"]).status_code == 403
    r = client.post("/api/v1/exit-checklist", headers=s["hr"], json={"title": "Return parking pass"})
    assert r.status_code == 201
    client.patch(f"/api/v1/exit-checklist/{items[4]['id']}", headers=s["hr"], json={"is_active": False})
    start = {"employee_id": s["emp_id"], "exit_type": "other", "last_working_day": (org_today() + timedelta(days=3)).isoformat()}
    titles = [i["title"] for i in client.post("/api/v1/exits", headers=s["hr"], json=start).json()["items"]]
    assert "Return parking pass" in titles and items[4]["title"] not in titles and len(titles) == 8


def test_leaver_is_switched_off_at_once_without_the_hourly_job(client):
    """If the job is late (server asleep), a leaver past their last day is still locked out on their next request."""
    s = _setup(client)
    start = {"employee_id": s["emp_id"], "exit_type": "termination", "last_working_day": (org_today() - timedelta(days=2)).isoformat()}
    assert client.post("/api/v1/exits", headers=s["hr"], json=start).status_code == 201
    # No job has run. The leaver's next request ends the session and finishes the exit.
    r = client.get("/api/v1/me", headers=s["emp"])
    assert r.status_code == 401
    with SessionLocal() as db:
        emp = db.scalar(select(Employee).where(Employee.employee_code == s["emp_code"]))
        assert emp.employment_status.value == "exited" and emp.user.is_active is False
    # And signing in again is refused.
    r = client.post("/api/v1/auth/login", json={"employee_id": s["emp_code"], "password": PASSWORD})
    assert r.status_code == 401


def test_relieving_and_experience_letter(client, monkeypatch, tmp_path):
    """HR releases two separate letters (Relieving and Experience) from the last working day once checklist is done."""
    from app.services import email as email_service

    _local_storage(monkeypatch, tmp_path)
    s = _setup(client)
    later = (org_today() + timedelta(days=3)).isoformat()
    case = client.post("/api/v1/exits", headers=s["hr"], json={
        "employee_id": s["emp_id"], "exit_type": "termination", "last_working_day": later}).json()
    v = case["viewer"]
    assert v["can_release_letter"] is False and "from the last working day" in v["letter_blockers"][0]
    assert case["relieving_letter"] is None and case["experience_letter"] is None
    assert client.post(f"/api/v1/exits/{case['id']}/release-letter", headers=s["hr"]).json()["code"] == "cannot_release_letter"
    # The leaver never sees the letter controls.
    assert client.get("/api/v1/me/exit", headers=s["emp"]).json()["viewer"]["letter_blockers"] == []

    today = org_today().isoformat()
    case = client.patch(f"/api/v1/exits/{case['id']}", headers=s["hr"], json={"last_working_day": today}).json()
    # Checklist must be completed first
    for item in case["items"]:
        if item["file_required_label"]:
            client.post(f"/api/v1/exits/{case['id']}/items/{item['id']}/file", headers=s["hr"],
                        files={"file": ("doc.pdf", b"%PDF-1.4 ok", "application/pdf")})
        client.patch(f"/api/v1/exits/{case['id']}/items/{item['id']}", headers=s["hr"], json={"done": True})
    case = client.get(f"/api/v1/exits/{case['id']}", headers=s["hr"]).json()
    assert case["viewer"]["can_release_letter"] is True
    assert client.get("/api/v1/exits/summary", headers=s["hr"]).json()["letters_to_release"] == 1
    assert [c["id"] for c in client.get("/api/v1/exits", headers=s["hr"], params={"status": "letters"}).json()] == [case["id"]]

    pre = client.get(f"/api/v1/exits/{case['id']}/letter-preview", headers=s["hr"])
    assert pre.status_code == 200 and pre.content.startswith(b"%PDF")
    assert client.get(f"/api/v1/exits/{case['id']}/letter-preview", headers=s["emp"]).status_code == 403

    email_service.OUTBOX.clear()
    r = client.post(f"/api/v1/exits/{case['id']}/release-letter", headers=s["hr"])
    assert r.status_code == 200, r.text
    letter = r.json()["relieving_letter"]
    assert letter["released_by"] == "Hema Rao" and letter["emailed_at"] and letter["doc_id"]
    mail = email_service.OUTBOX[-1]
    assert mail["To"] == "esha@example.com" and mail["Subject"].startswith("Your relieving and experience letter")
    att = [p for p in mail.iter_attachments() if p.get_content_type() == "application/pdf"]
    assert len(att) == 2
    assert client.get("/api/v1/exits/summary", headers=s["hr"]).json()["letters_to_release"] == 0
    docs = client.get(f"/api/v1/employees/{s['emp_id']}/documents", headers=s["hr"]).json()
    assert [d["category"] for d in docs] == ["exit_letter", "exit_letter"]

    # Email again sends the same files; reissue makes new ones and keeps the old.
    r = client.post(f"/api/v1/exits/{case['id']}/email-letter", headers=s["hr"])
    assert r.status_code == 200 and len(email_service.OUTBOX) == 2
    r = client.post(f"/api/v1/exits/{case['id']}/release-letter", headers=s["hr"])
    assert r.json()["relieving_letter"]["doc_id"] != letter["doc_id"]
    assert len(client.get(f"/api/v1/employees/{s['emp_id']}/documents", headers=s["hr"]).json()) == 4
    with SessionLocal() as db:
        acts = {a.action for a in db.scalars(select(AuditLog).where(AuditLog.action.like("offboarding.letter.%")))}
    assert acts == {"offboarding.letter.released", "offboarding.letter.emailed", "offboarding.letter.reissued"}

    # After the exit completes (sign-in off), HR can still email it.
    client.post(f"/api/v1/exits/{case['id']}/complete", headers=s["hr"])
    assert client.post(f"/api/v1/exits/{case['id']}/email-letter", headers=s["hr"]).status_code == 200


def test_manager_and_hr_handle_resignation(client):
    """Task 1: Manager & HR both notified; first accept wins; only HR declines (manager gets 403); manager sees no reason."""
    s = _setup(client)
    mgr_code, _, mgr_uid = make_user(["manager"], "Manoj Verma", "manoj@example.com")
    other_code, _, _ = make_user(["manager"], "Other Manager", "other_mgr@example.com")
    mgr_headers = auth(login(client, mgr_code)["access_token"])
    other_headers = auth(login(client, other_code)["access_token"])
    with SessionLocal() as db:
        mgr_emp_id = str(db.get(User, mgr_uid).employee_id)
    # Assign mgr as Esha's reporting manager
    r = client.patch(f"/api/v1/employees/{s['emp_id']}", headers=s["hr"], json={"reporting_manager_id": mgr_emp_id})
    assert r.status_code == 200, r.text

    later = (org_today() + timedelta(days=60)).isoformat()
    res = client.post("/api/v1/me/resignation", headers=s["emp"], json={"requested_last_day": later, "reason": "Private reason"})
    assert res.status_code == 201, res.text
    case_id = res.json()["id"]

    # Manager and HR are both notified.
    mgr_notifs = client.get("/api/v1/notifications", headers=mgr_headers).json()
    hr_notifs = client.get("/api/v1/notifications", headers=s["hr"]).json()
    assert any(n["kind"] == "resignation_submitted" for n in mgr_notifs)
    assert any(n["kind"] == "resignation_submitted" for n in hr_notifs)

    # Another manager cannot see this exit.
    assert client.get(f"/api/v1/exits/{case_id}", headers=other_headers).status_code == 404
    assert client.get("/api/v1/team/exits", headers=other_headers).json() == []

    # Direct manager sees dates & status, NOT reason text or personal email, and has no Decline (can_cancel=False).
    mgr_view = client.get(f"/api/v1/exits/{case_id}", headers=mgr_headers).json()
    assert mgr_view["reason"] is None
    assert mgr_view["employee"]["personal_email"] is None
    assert mgr_view["viewer"]["relation"] == "manager"
    assert mgr_view["viewer"]["can_accept"] is True
    assert mgr_view["viewer"]["can_cancel"] is False
    assert [x["id"] for x in client.get("/api/v1/team/exits", headers=mgr_headers).json()] == [case_id]

    # Manager gets 403 on Decline.
    assert client.post(f"/api/v1/exits/{case_id}/cancel", headers=mgr_headers, json={"reason": "Nope"}).status_code == 403

    # Manager accepts -> exit is scheduled, HR's Accept is gone.
    acc = client.post(f"/api/v1/exits/{case_id}/accept", headers=mgr_headers, json={"last_working_day": later})
    assert acc.status_code == 200, acc.text
    assert acc.json()["status"] == "scheduled"
    hr_view = client.get(f"/api/v1/exits/{case_id}", headers=s["hr"]).json()
    assert hr_view["status"] == "scheduled"
    assert hr_view["viewer"]["can_accept"] is False
    assert client.post(f"/api/v1/exits/{case_id}/accept", headers=s["hr"], json={"last_working_day": later}).status_code == 409


def test_notice_period_and_buyout(client, monkeypatch):
    """Task 2: 60-day default notice (1 Jan 2027 -> 2 Mar 2027); earlier date is buy-out; HR can't accept before manager approves."""
    from app.services import offboarding as off_svc

    monkeypatch.setattr(off_svc, "org_today", lambda: date(2027, 1, 1))
    s = _setup(client)
    mgr_code, _, mgr_uid = make_user(["manager"], "Manoj Verma", "manoj@example.com")
    mgr_headers = auth(login(client, mgr_code)["access_token"])
    with SessionLocal() as db:
        mgr_emp_id = str(db.get(User, mgr_uid).employee_id)
    client.patch(f"/api/v1/employees/{s['emp_id']}", headers=s["hr"], json={"reporting_manager_id": mgr_emp_id})

    # Offboarding settings default to 60 days
    assert client.get("/api/v1/offboarding/settings", headers=s["emp"]).json()["notice_period_days"] == 60

    # Notice on 1 Jan 2027 with omitted date defaults to 2 Mar 2027
    r_def = client.post("/api/v1/me/resignation", headers=s["emp"], json={})
    assert r_def.status_code == 201, r_def.text
    assert r_def.json()["requested_last_day"] == "2027-03-02"
    assert r_def.json()["buyout_status"] == "none"
    client.post("/api/v1/me/resignation/withdraw", headers=s["emp"])

    # Request for 1 Feb 2027 -> buyout_status == requested
    r_buy = client.post("/api/v1/me/resignation", headers=s["emp"], json={"requested_last_day": "2027-02-01"})
    assert r_buy.status_code == 201, r_buy.text
    case_id = r_buy.json()["id"]
    assert r_buy.json()["buyout_status"] == "requested"

    # HR can't accept or decide buy-out before manager decides
    assert client.post(f"/api/v1/exits/{case_id}/accept", headers=s["hr"], json={"last_working_day": "2027-02-01"}).status_code == 409
    assert client.post(f"/api/v1/exits/{case_id}/buyout", headers=s["hr"], json={"approved": True}).status_code == 403

    # Manager rejects -> requested_last_day becomes 2027-03-02
    rej = client.post(f"/api/v1/exits/{case_id}/buyout", headers=mgr_headers, json={"approved": False})
    assert rej.status_code == 200, rej.text
    assert rej.json()["buyout_status"] == "rejected"
    assert rej.json()["requested_last_day"] == "2027-03-02"

    # Withdraw and submit another buy-out, manager approves, then HR accepts
    client.post("/api/v1/me/resignation/withdraw", headers=s["emp"])
    case2 = client.post("/api/v1/me/resignation", headers=s["emp"], json={"requested_last_day": "2027-02-01"}).json()["id"]
    app = client.post(f"/api/v1/exits/{case2}/buyout", headers=mgr_headers, json={"approved": True})
    assert app.status_code == 200 and app.json()["buyout_status"] == "approved"
    acc = client.post(f"/api/v1/exits/{case2}/accept", headers=s["hr"], json={"last_working_day": "2027-02-01"})
    assert acc.status_code == 200 and acc.json()["status"] == "scheduled"


def test_post_acceptance_withdraw_request(client):
    """Task 3: Accepted exit can't be cancelled by employee; employee requests withdrawal; HR accepts -> exit date cleared."""
    s = _setup(client)
    later = (org_today() + timedelta(days=60)).isoformat()
    case_id = client.post("/api/v1/me/resignation", headers=s["emp"], json={"requested_last_day": later}).json()["id"]
    client.post(f"/api/v1/exits/{case_id}/accept", headers=s["hr"], json={"last_working_day": later})

    # Accepted exit can't be cancelled directly by employee
    assert client.post("/api/v1/me/resignation/withdraw", headers=s["emp"]).status_code == 409
    my_exit = client.get("/api/v1/me/exit", headers=s["emp"]).json()
    assert my_exit["viewer"]["can_withdraw"] is False
    assert my_exit["viewer"]["can_request_withdraw"] is True

    # Employee requests withdrawal (reason required)
    req = client.post("/api/v1/me/resignation/request-withdraw", headers=s["emp"], json={"reason": "Decided to stay"})
    assert req.status_code == 200 and req.json()["withdraw_request_status"] == "requested"

    # HR declines with a reason -> employee notified, exit stays scheduled
    dec_no = client.post(f"/api/v1/exits/{case_id}/withdraw-decision", headers=s["hr"], json={"approved": False, "reason": "Role already backfilled"})
    assert dec_no.status_code == 200 and dec_no.json()["status"] == "scheduled"
    assert dec_no.json()["withdraw_request_status"] == "declined"

    # Employee requests again and HR accepts -> exit cancelled, employee has no exit date
    client.post("/api/v1/me/resignation/request-withdraw", headers=s["emp"], json={"reason": "Personal circumstances changed"})
    dec_yes = client.post(f"/api/v1/exits/{case_id}/withdraw-decision", headers=s["hr"], json={"approved": True})
    assert dec_yes.status_code == 200
    assert dec_yes.json()["status"] == "cancelled"
    assert dec_yes.json()["employee"]["date_of_exit"] is None
    emp_detail = client.get(f"/api/v1/employees/{s['emp_id']}", headers=s["hr"]).json()
    assert emp_detail["date_of_exit"] is None and emp_detail["employment_status"] == "active"


def test_absconding_flag_and_exit(client, monkeypatch):
    """Task 4: 7 absent working days raise flag, 6 don't; approved leave resets count; absconding exit gets no letters."""
    from datetime import datetime, timezone

    from app.models import AttendanceDay, LeaveRequest, LeaveStatus, LeaveType
    from app.services import attendance as att_svc
    from app.services import offboarding as off_svc

    # Pick a Monday (2027-02-15) as org_today so previous 7 working days are cleanly known
    today_fixed = date(2027, 2, 15)
    monkeypatch.setattr(off_svc, "org_today", lambda: today_fixed)
    monkeypatch.setattr(att_svc, "org_today", lambda: today_fixed)

    s = _setup(client)
    mgr_code, _, mgr_uid = make_user(["manager"], "Manoj Verma", "manoj@example.com")
    mgr_headers = auth(login(client, mgr_code)["access_token"])
    with SessionLocal() as db:
        mgr_emp_id = str(db.get(User, mgr_uid).employee_id)
    client.patch(f"/api/v1/employees/{s['emp_id']}", headers=s["hr"], json={"reporting_manager_id": mgr_emp_id})

    # Working days before 2027-02-15 (Mon):
    # Feb 12 (Fri)=1, 11 (Thu)=2, 10 (Wed)=3, 9 (Tue)=4, 8 (Mon)=5, 5 (Fri)=6, 4 (Thu)=7
    # Put a check-in on Feb 4 (Thu) -> only 6 absent working days -> NO flag!
    with SessionLocal() as db:
        db.add(AttendanceDay(
            employee_id=s["emp_id"],
            work_date=date(2027, 2, 4),
            check_in_at=datetime(2027, 2, 4, 9, 0, tzinfo=timezone.utc),
        ))
        db.commit()
    assert [f["employee_id"] for f in client.get("/api/v1/team/absconding", headers=mgr_headers).json()] == []

    # Remove check-in on Feb 4 -> now 7 absent working days -> FLAGGED!
    with SessionLocal() as db:
        row = db.scalar(select(AttendanceDay).where(AttendanceDay.employee_id == s["emp_id"], AttendanceDay.work_date == date(2027, 2, 4)))
        db.delete(row)
        db.commit()
    team_flags = client.get("/api/v1/team/absconding", headers=mgr_headers).json()
    assert len(team_flags) == 1 and team_flags[0]["employee_id"] == s["emp_id"] and team_flags[0]["absent_working_days"] >= 7
    hr_dash = client.get("/api/v1/dashboard/hr", headers=s["hr"]).json()
    assert any(f["employee_id"] == s["emp_id"] for f in hr_dash["absconding_flags"])

    # Approved leave in between (Feb 10) resets count -> NO flag!
    with SessionLocal() as db:
        from app.models.leave import CreditMethod
        lt = LeaveType(name="Casual", code="CL", credit_method=CreditMethod.yearly, annual_days=12)
        db.add(lt)
        db.flush()
        db.add(LeaveRequest(
            employee_id=s["emp_id"],
            leave_type_id=lt.id,
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 10),
            days=1,
            leave_year=2027,
            reason="Personal",
            status=LeaveStatus.approved,
        ))
        db.commit()
    assert [f["employee_id"] for f in client.get("/api/v1/team/absconding", headers=mgr_headers).json()] == []

    # Manager reports absconding to HR -> HR notified
    rep = client.post(f"/api/v1/team/absconding/{s['emp_id']}/report", headers=mgr_headers, json={"note": "Unreachable for a week"})
    assert rep.status_code == 204
    assert any(n["kind"] == "absconding_reported" for n in client.get("/api/v1/notifications", headers=s["hr"]).json())

    # HR starts an Absconding exit -> letter release is refused
    ex = client.post("/api/v1/exits", headers=s["hr"], json={
        "employee_id": s["emp_id"],
        "exit_type": "absconding",
        "last_working_day": today_fixed.isoformat(),
    })
    assert ex.status_code == 201, ex.text
    case = ex.json()
    assert case["viewer"]["can_release_letter"] is False
    assert client.post(f"/api/v1/exits/{case['id']}/release-letter", headers=s["hr"]).status_code == 409


def _local_storage(monkeypatch, tmp_path):
    from app.core import storage

    def _save(data, prefix, ext):
        key = f"{prefix.replace('/', '_')}_{len(list(tmp_path.iterdir()))}{ext}"
        (tmp_path / key).write_bytes(data)
        return key

    monkeypatch.setattr(storage, "save", _save)
    monkeypatch.setattr(storage, "save_employee_document", lambda data, *, local_prefix, extension, **kw: _save(data, local_prefix, extension))
    monkeypatch.setattr(storage, "read", lambda key: (tmp_path / key).read_bytes())
    return storage


def test_checklist_owners_files_and_mandatory_gate(client, monkeypatch, tmp_path):
    """Task 5: 8 items with owners; manager ticks Manager items only; file-needed gate; letters refused while item open."""
    _local_storage(monkeypatch, tmp_path)

    s = _setup(client)
    mgr_code, _, mgr_uid = make_user(["manager"], "Manoj Verma", "manoj@example.com")
    mgr_headers = auth(login(client, mgr_code)["access_token"])
    with SessionLocal() as db:
        mgr_emp_id = str(db.get(User, mgr_uid).employee_id)
    client.patch(f"/api/v1/employees/{s['emp_id']}", headers=s["hr"], json={"reporting_manager_id": mgr_emp_id})

    today = org_today().isoformat()
    case = client.post("/api/v1/exits", headers=s["hr"], json={
        "employee_id": s["emp_id"], "exit_type": "termination", "last_working_day": today,
    }).json()
    items = case["items"]
    assert len(items) == 8

    handover = next(i for i in items if i["title"].startswith("Work handover"))
    laptop = next(i for i in items if i["title"].startswith("Return laptop"))
    interview = next(i for i in items if i["title"] == "Exit interview")

    # Manager can't tick HR's Return laptop item (403)
    assert client.patch(f"/api/v1/exits/{case['id']}/items/{laptop['id']}", headers=mgr_headers, json={"done": True}).status_code == 403

    # Handover requires a file before ticking
    assert client.patch(f"/api/v1/exits/{case['id']}/items/{handover['id']}", headers=mgr_headers, json={"done": True}).status_code == 409
    up = client.post(
        f"/api/v1/exits/{case['id']}/items/{handover['id']}/file",
        headers=mgr_headers,
        files={"file": ("handover.pdf", b"%PDF-1.4 ok", "application/pdf")},
    )
    assert up.status_code == 200
    assert client.patch(f"/api/v1/exits/{case['id']}/items/{handover['id']}", headers=mgr_headers, json={"done": True}).status_code == 200

    # Exit interview can't be ticked without a file
    assert client.patch(f"/api/v1/exits/{case['id']}/items/{interview['id']}", headers=s["hr"], json={"done": True}).status_code == 409
    client.post(
        f"/api/v1/exits/{case['id']}/items/{interview['id']}/file",
        headers=s["hr"],
        files={"file": ("interview.png", b"\x89PNG\r\n\x1a\n", "image/png")},
    )
    assert client.patch(f"/api/v1/exits/{case['id']}/items/{interview['id']}", headers=s["hr"], json={"done": True}).status_code == 200

    # Release is refused while any checklist item is open
    rel = client.post(f"/api/v1/exits/{case['id']}/release-letter", headers=s["hr"])
    assert rel.status_code == 409 and rel.json()["code"] == "cannot_release_letter"


def test_split_relieving_and_experience_letters(client, monkeypatch, tmp_path):
    """Task 6: Release creates two PDFs (Relieving & Experience) with Director's signature; preview, email again, reissue work for each."""
    import io

    from PIL import Image

    from app.services import email as email_service

    storage = _local_storage(monkeypatch, tmp_path)

    s = _setup(client)
    # Save Director's name, designation and signature in offer_letter settings
    img_buf = io.BytesIO()
    Image.new("RGB", (60, 20), color="black").save(img_buf, format="PNG")
    sig_key = storage.save(img_buf.getvalue(), "offer_letter", ".png")
    with SessionLocal() as db:
        from app.services import settings as settings_svc
        settings_svc.put(db, "offer_letter", {
            "director_name": "Syed Adnan", "director_designation": "Managing Director",
            "signature_key": sig_key, "signature_content_type": "image/png",
        }, db.scalar(select(User).limit(1)), svc.RequestMeta(ip=None, user_agent=None))

    today = org_today().isoformat()
    case = client.post("/api/v1/exits", headers=s["hr"], json={
        "employee_id": s["emp_id"], "exit_type": "termination", "last_working_day": today,
    }).json()

    # Complete all 8 checklist items
    for item in case["items"]:
        if item["file_required_label"]:
            client.post(f"/api/v1/exits/{case['id']}/items/{item['id']}/file", headers=s["hr"],
                        files={"file": ("doc.pdf", b"%PDF-1.4 ok", "application/pdf")})
        assert client.patch(f"/api/v1/exits/{case['id']}/items/{item['id']}", headers=s["hr"], json={"done": True}).status_code == 200

    # Preview works for each
    for kind in ("relieving", "experience"):
        pre = client.get(f"/api/v1/exits/{case['id']}/letter-preview", headers=s["hr"], params={"kind": kind})
        assert pre.status_code == 200 and pre.content.startswith(b"%PDF")

    # Release creates 2 PDFs and emails both
    email_service.OUTBOX.clear()
    rel = client.post(f"/api/v1/exits/{case['id']}/release-letter", headers=s["hr"])
    assert rel.status_code == 200, rel.text
    data = rel.json()
    assert data["relieving_letter"] is not None and data["experience_letter"] is not None
    assert data["relieving_letter"]["doc_id"] != data["experience_letter"]["doc_id"]
    atts = [p for p in email_service.OUTBOX[-1].iter_attachments() if p.get_content_type() == "application/pdf"]
    assert len(atts) == 2

    # Email again & reissue work for each
    for kind in ("relieving", "experience"):
        assert client.post(f"/api/v1/exits/{case['id']}/email-letter", headers=s["hr"], params={"kind": kind}).status_code == 200
        re = client.post(f"/api/v1/exits/{case['id']}/release-letter", headers=s["hr"], params={"kind": kind})
        assert re.status_code == 200
        key = "relieving_letter" if kind == "relieving" else "experience_letter"
        assert re.json()[key]["doc_id"] != data[key]["doc_id"]


def test_resignation_acceptance_email(client):
    """Task 7: One email after acceptance, sent to work email (or personal if there is none)."""
    from app.services import email as email_service

    s = _setup(client)
    later = (org_today() + timedelta(days=60)).isoformat()

    # Case A: employee has work_email -> sent to work_email
    with SessionLocal() as db:
        emp = db.get(Employee, s["emp_id"])
        emp.work_email = "esha.work@yuva.test"
        db.commit()
    c1 = client.post("/api/v1/me/resignation", headers=s["emp"], json={"requested_last_day": later}).json()["id"]
    email_service.OUTBOX.clear()
    assert client.post(f"/api/v1/exits/{c1}/accept", headers=s["hr"], json={"last_working_day": later}).status_code == 200
    assert len(email_service.OUTBOX) == 1
    assert email_service.OUTBOX[0]["To"] == "esha.work@yuva.test"
    assert "Resignation accepted" in email_service.OUTBOX[0]["Subject"]

    # Case B: employee has no work_email -> sent to personal_email
    emp2_code, _, emp2_uid = make_user(["employee"], "Priya Das", "priya.personal@example.com")
    with SessionLocal() as db:
        u2 = db.get(User, emp2_uid)
        u2.employee.work_email = None
        u2.employee.personal_email = "priya.personal@example.com"
        db.commit()
    emp2_headers = auth(login(client, emp2_code)["access_token"])
    c2 = client.post("/api/v1/me/resignation", headers=emp2_headers, json={"requested_last_day": later}).json()["id"]
    email_service.OUTBOX.clear()
    assert client.post(f"/api/v1/exits/{c2}/accept", headers=s["hr"], json={"last_working_day": later}).status_code == 200
    assert len(email_service.OUTBOX) == 1
    assert email_service.OUTBOX[0]["To"] == "priya.personal@example.com"


def test_final_settlement_due_date(client, monkeypatch):
    """Task 8: last day 2 Mar 2027 -> due 1 May 2027; appears on HR's Home from 24 Apr until Final settlement item is ticked."""
    from app.services import attendance as att_svc
    from app.services import offboarding as off_svc

    monkeypatch.setattr(off_svc, "org_today", lambda: date(2027, 4, 23))
    monkeypatch.setattr(att_svc, "org_today", lambda: date(2027, 4, 23))
    s = _setup(client)
    # HR renames the item; the alert still follows it (12 Dec 2026: found by a fixed key, not its title)
    tpl = next(t for t in client.get("/api/v1/exit-checklist", headers=s["hr"]).json() if t["title"].startswith("Final settlement"))
    assert client.patch(f"/api/v1/exit-checklist/{tpl['id']}", headers=s["hr"], json={"title": "Salary paid to the leaver"}).status_code == 200

    case = client.post("/api/v1/exits", headers=s["hr"], json={
        "employee_id": s["emp_id"], "exit_type": "termination", "last_working_day": "2027-03-02",
    }).json()
    assert case["settlement_due_date"] == "2027-05-01"

    # On 23 Apr (8 days before 1 May): not on HR's Home
    assert client.get("/api/v1/dashboard/hr", headers=s["hr"]).json()["settlements_due"] == []

    # On 24 Apr (7 days before 1 May): appears on HR's Home
    monkeypatch.setattr(off_svc, "org_today", lambda: date(2027, 4, 24))
    monkeypatch.setattr(att_svc, "org_today", lambda: date(2027, 4, 24))
    due = client.get("/api/v1/dashboard/hr", headers=s["hr"]).json()["settlements_due"]
    assert len(due) == 1 and due[0]["due_date"] == "2027-05-01"

    # Tick Final settlement -> disappears from HR's Home
    fs_item = next(i for i in case["items"] if i["title"] == "Salary paid to the leaver")
    other = next(i for i in case["items"] if i["title"].startswith("Return ID card"))
    client.patch(f"/api/v1/exits/{case['id']}/items/{other['id']}", headers=s["hr"], json={"done": True})
    assert len(client.get("/api/v1/dashboard/hr", headers=s["hr"]).json()["settlements_due"]) == 1  # another item doesn't clear it
    assert client.patch(f"/api/v1/exits/{case['id']}/items/{fs_item['id']}", headers=s["hr"], json={"done": True}).status_code == 200
    assert client.get("/api/v1/dashboard/hr", headers=s["hr"]).json()["settlements_due"] == []


def test_rehire_former_employee(client):
    """Task 9: Completed resignation with full 60d notice can be rehired; Absconding/Termination refused; old record stays exited."""
    s = _setup(client)
    today = org_today()
    notice_date = (today - timedelta(days=60)).isoformat()
    last_day = today.isoformat()

    # 1. Completed resignation with 60 days served -> CAN be rehired
    c1 = client.post("/api/v1/exits", headers=s["hr"], json={
        "employee_id": s["emp_id"], "exit_type": "resignation",
        "notice_given_on": notice_date, "last_working_day": last_day,
    }).json()
    assert client.post(f"/api/v1/exits/{c1['id']}/complete", headers=s["hr"]).status_code == 200

    rehire_join = (today + timedelta(days=5)).isoformat()
    # A rehire can't skip onboarding, even if the screen is bypassed
    r_skip = client.post("/api/v1/employees", headers=s["hr"], json={
        "full_name": "Esha Nair", "personal_email": "esha@example.com", "mobile": "9876543210",
        "date_of_joining": rehire_join, "employment_type": "full_time",
        "previous_employee_id": s["emp_id"], "skip_onboarding": True,
    })
    assert r_skip.status_code == 400 and r_skip.json()["code"] == "rehire_needs_onboarding"
    r_ok = client.post("/api/v1/employees", headers=s["hr"], json={
        "full_name": "Esha Nair",
        "personal_email": "esha@example.com",
        "mobile": "9876543210",
        "date_of_joining": rehire_join,
        "employment_type": "full_time",
        "previous_employee_id": s["emp_id"],
    })
    assert r_ok.status_code == 201, r_ok.text
    new_emp = r_ok.json()
    assert new_emp["employee_id"] != s["emp_code"]
    assert new_emp["onboarding_status"] == "invited"
    assert new_emp["previous_employee"]["id"] == s["emp_id"]
    assert new_emp["previous_employee"]["employee_id"] == s["emp_code"]
    old_emp = client.get(f"/api/v1/employees/{s['emp_id']}", headers=s["hr"]).json()
    assert old_emp["employment_status"] == "exited"

    # 2. Absconding exit -> REFUSED
    abs_code, _, abs_uid = make_user(["employee"], "Absconder One", "abs@example.com")
    with SessionLocal() as db:
        abs_id = str(db.get(User, abs_uid).employee_id)
    c_abs = client.post("/api/v1/exits", headers=s["hr"], json={
        "employee_id": abs_id, "exit_type": "absconding", "last_working_day": last_day,
    }).json()
    client.post(f"/api/v1/exits/{c_abs['id']}/complete", headers=s["hr"])
    r_abs = client.post("/api/v1/employees", headers=s["hr"], json={
        "full_name": "Absconder One", "personal_email": "abs@example.com", "mobile": "9876543211",
        "date_of_joining": rehire_join, "employment_type": "full_time", "previous_employee_id": abs_id,
    })
    assert r_abs.status_code == 409 and r_abs.json()["code"] == "rehire_not_allowed"

    # 3. Termination exit -> REFUSED
    term_code, _, term_uid = make_user(["employee"], "Terminated One", "term@example.com")
    with SessionLocal() as db:
        term_id = str(db.get(User, term_uid).employee_id)
    c_term = client.post("/api/v1/exits", headers=s["hr"], json={
        "employee_id": term_id, "exit_type": "termination", "last_working_day": last_day,
    }).json()
    client.post(f"/api/v1/exits/{c_term['id']}/complete", headers=s["hr"])
    r_term = client.post("/api/v1/employees", headers=s["hr"], json={
        "full_name": "Terminated One", "personal_email": "term@example.com", "mobile": "9876543212",
        "date_of_joining": rehire_join, "employment_type": "full_time", "previous_employee_id": term_id,
    })
    assert r_term.status_code == 409 and r_term.json()["code"] == "rehire_not_allowed"


def test_checklist_files_who_can_see_them(client, monkeypatch, tmp_path):
    """12 Dec 2026: HR sees every checklist file, a manager only files on Manager items, the leaver none.
    Uploads are judged by their contents, not their name."""
    _local_storage(monkeypatch, tmp_path)
    s = _setup(client)
    mgr_code, _, mgr_uid = make_user(["manager"], "Manoj Verma", "manoj@example.com")
    mgr = auth(login(client, mgr_code)["access_token"])
    with SessionLocal() as db:
        mgr_emp_id = str(db.get(User, mgr_uid).employee_id)
    client.patch(f"/api/v1/employees/{s['emp_id']}", headers=s["hr"], json={"reporting_manager_id": mgr_emp_id})
    case = client.post("/api/v1/exits", headers=s["hr"], json={
        "employee_id": s["emp_id"], "exit_type": "termination", "last_working_day": org_today().isoformat(),
    }).json()
    handover = next(i for i in case["items"] if i["title"].startswith("Work handover"))
    interview = next(i for i in case["items"] if i["title"] == "Exit interview")
    base = f"/api/v1/exits/{case['id']}/items"

    # A web page renamed to .pdf is refused; a real PDF is accepted
    fake = client.post(f"{base}/{interview['id']}/file", headers=s["hr"],
                       files={"file": ("form.pdf", b"<html><script>alert(1)</script></html>", "application/pdf")})
    assert fake.status_code == 400 and fake.json()["code"] == "invalid_file_type"
    assert client.post(f"{base}/{interview['id']}/file", headers=s["hr"],
                       files={"file": ("form.pdf", b"%PDF-1.4 interview", "application/pdf")}).status_code == 200
    assert client.post(f"{base}/{handover['id']}/file", headers=mgr,
                       files={"file": ("handover.pdf", b"%PDF-1.4 handover", "application/pdf")}).status_code == 200

    # HR: every file
    assert client.get(f"{base}/{interview['id']}/file", headers=s["hr"]).status_code == 200
    assert client.get(f"{base}/{handover['id']}/file", headers=s["hr"]).status_code == 200
    # Manager: the Manager item only; the HR item's file name is hidden too
    assert client.get(f"{base}/{handover['id']}/file", headers=mgr).status_code == 200
    assert client.get(f"{base}/{interview['id']}/file", headers=mgr).status_code == 404
    seen = {i["id"]: i for i in client.get(f"/api/v1/exits/{case['id']}", headers=mgr).json()["items"]}
    assert seen[interview["id"]]["has_file"] and not seen[interview["id"]]["can_view_file"] and seen[interview["id"]]["file_name"] is None
    assert seen[handover["id"]]["can_view_file"]
    # The leaver: none
    assert client.get(f"{base}/{handover['id']}/file", headers=s["emp"]).status_code == 404
    assert client.get(f"{base}/{interview['id']}/file", headers=s["emp"]).status_code == 404


def test_absconding_counts_from_attendance_go_live(client, monkeypatch):
    """12 Dec 2026: absences count only from the attendance go-live (1 Jan 2027 by default, HR can change it),
    so staff with no check-ins from before go-live aren't flagged."""
    from app.services import attendance as att_svc
    from app.services import offboarding as off_svc

    def on(day):
        monkeypatch.setattr(off_svc, "org_today", lambda: day)
        monkeypatch.setattr(att_svc, "org_today", lambda: day)

    s = _setup(client)  # Esha joined 1 Jan 2024 and has never checked in
    flagged = lambda: [f["employee_id"] for f in client.get("/api/v1/dashboard/hr", headers=s["hr"]).json()["absconding_flags"]]  # noqa: E731

    settings = client.get("/api/v1/offboarding/settings", headers=s["hr"]).json()
    assert settings == {"notice_period_days": 60, "absconding_count_from": "2027-01-01"}

    on(date(2026, 12, 28))  # before go-live: nobody flagged, whatever their history
    assert flagged() == []
    on(date(2027, 1, 5))  # only a few working days since go-live
    assert s["emp_id"] not in flagged()
    on(date(2027, 1, 20))  # well past 7 working days with no check-in since go-live
    assert s["emp_id"] in flagged()

    # HR moves go-live later: the count restarts from the new date. Changing it keeps the notice period.
    r = client.patch("/api/v1/offboarding/settings", headers=s["hr"], json={"absconding_count_from": "2027-01-18"})
    assert r.status_code == 200 and r.json() == {"notice_period_days": 60, "absconding_count_from": "2027-01-18"}
    assert s["emp_id"] not in flagged()
    r = client.patch("/api/v1/offboarding/settings", headers=s["hr"], json={"notice_period_days": 45})
    assert r.json() == {"notice_period_days": 45, "absconding_count_from": "2027-01-18"}
    # Only HR changes it
    assert client.patch("/api/v1/offboarding/settings", headers=s["emp"], json={"absconding_count_from": "2026-01-01"}).status_code == 403
