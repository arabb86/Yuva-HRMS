"""Phase 7: daily timesheets against projects and task categories, reviewed by HR."""

from datetime import date, time, timedelta

from app.core.db import SessionLocal
from app.models import AttendanceDay, Employee, User
from app.seed import ensure_attendance_defaults
from app.services import attendance as att
from tests.conftest import auth, login, make_user

TODAY = att.org_today()


def _setup(client):
    with SessionLocal() as db:
        ensure_attendance_defaults(db)
    codes = {}
    for key, roles, name, email in (("hr", ["hr_admin"], "Hema Rao", "hema@example.com"),
                                    ("hr2", ["hr_admin"], "Harsh Pal", "harsh@example.com"),
                                    ("admin", ["super_admin"], "Arun Sen", "arun@example.com"),
                                    ("emp", ["employee"], "Esha Nair", "esha@example.com"),
                                    ("solo", ["employee"], "Sam Iyer", "sam@example.com"),
                                    ("other", ["employee"], "Omar Khan", "omar@example.com")):
        codes[key] = make_user(roles, name, email)
    with SessionLocal() as db:
        ids = {k: db.get(User, v[2]).employee_id for k, v in codes.items()}
        for k in ids:
            db.get(Employee, ids[k]).date_of_joining = date(2024, 1, 1)
        db.commit()
    s = {k: auth(login(client, v[0])["access_token"]) for k, v in codes.items()}
    s["ids"] = {k: str(v) for k, v in ids.items()}
    hr = s["hr"]
    s["web"] = client.post("/api/v1/timesheets/setup/projects", headers=hr, json={"name": "Client X website", "client": "Client X"}).json()["id"]
    s["dev"] = client.post("/api/v1/timesheets/setup/categories", headers=hr, json={"name": "Development"}).json()["id"]
    s["meet"] = client.post("/api/v1/timesheets/setup/categories", headers=hr, json={"name": "Meeting"}).json()["id"]
    return s


def _workday(back: int = 1) -> date:
    d = TODAY - timedelta(days=back)
    while d.weekday() >= 5:  # a Monday to Friday, 10:00-19:00 on the General shift
        d -= timedelta(days=1)
    return d


def _office(emp_id, d: date, start: str, end: str):
    with SessionLocal() as db:
        emp = db.get(Employee, emp_id)
        row = AttendanceDay(employee_id=emp.id, work_date=d)
        att._snapshot(row, att.rules_on(att.shift_for(emp, att.default_shift(db)), d))
        row.check_in_at, row.check_out_at = att._at(d, time.fromisoformat(start)), att._at(d, time.fromisoformat(end))
        db.add(row)
        db.commit()


def _entries(s, dev=300, meet=120):
    return {"entries": [{"project_id": s["web"], "category_id": s["dev"], "minutes": dev, "description": "Checkout page"},
                        {"category_id": s["meet"], "minutes": meet, "description": "Sprint planning"}]}


def test_setup_is_hr_only(client):
    s = _setup(client)
    assert client.post("/api/v1/timesheets/setup/projects", headers=s["admin"], json={"name": "Nope"}).status_code == 403
    assert client.post("/api/v1/timesheets/setup/categories", headers=s["hr"], json={"name": "development"}).json()["code"] == "name_taken"
    opts = client.get("/api/v1/me/timesheets/options", headers=s["emp"]).json()
    assert [p["name"] for p in opts["projects"]] == ["Client X website"] and len(opts["categories"]) == 2
    client.put(f"/api/v1/timesheets/setup/categories/{s['meet']}", headers=s["hr"], json={"name": "Meeting", "is_active": False})
    assert len(client.get("/api/v1/me/timesheets/options", headers=s["emp"]).json()["categories"]) == 1
    assert client.put("/api/v1/timesheets/setup/settings", headers=s["hr"], json={"discrepancy_minutes": 30}).json() == {"discrepancy_minutes": 30}


def test_daily_flow_and_review(client):
    s = _setup(client)
    d = _workday()
    url = f"/api/v1/me/timesheets/{d.isoformat()}"
    blank = client.get(url, headers=s["emp"]).json()
    assert blank["id"] is None and blank["can_edit"] and not blank["can_submit"]

    # Validation: 15-minute steps, active choices, at most 24 hours, a window of 30 days, not the future.
    bad = _entries(s, dev=50)
    assert client.put(url, headers=s["emp"], json=bad).status_code == 422
    assert client.put(url, headers=s["emp"], json=_entries(s, dev=1380, meet=120)).json()["code"] == "too_many_hours"
    future = (TODAY + timedelta(days=1)).isoformat()
    assert client.put(f"/api/v1/me/timesheets/{future}", headers=s["emp"], json=_entries(s)).json()["code"] == "outside_window"
    old = (TODAY - timedelta(days=45)).isoformat()
    assert client.put(f"/api/v1/me/timesheets/{old}", headers=s["emp"], json=_entries(s)).json()["code"] == "outside_window"

    r = client.put(url, headers=s["emp"], json=_entries(s))
    assert r.status_code == 200 and r.json()["status"] == "draft" and r.json()["total_minutes"] == 420 and r.json()["can_submit"]
    r = client.post(f"{url}/submit", headers=s["emp"])
    sheet = r.json()
    assert sheet["status"] == "submitted" and sheet["can_recall"] and not sheet["can_edit"]
    assert client.put(url, headers=s["emp"], json=_entries(s)).json()["code"] == "locked"

    # Recall, edit, send again.
    assert client.post(f"{url}/recall", headers=s["emp"]).json()["status"] == "draft"
    client.put(url, headers=s["emp"], json=_entries(s, dev=360))
    client.post(f"{url}/submit", headers=s["emp"])

    # HR reviews; others can't.
    q = client.get("/api/v1/timesheets", headers=s["hr2"]).json()
    assert [x["id"] for x in q] == [sheet["id"]] and q[0]["can_review"] and q[0]["total_minutes"] == 480
    assert client.get("/api/v1/timesheets", headers=s["other"]).status_code == 403
    assert client.get("/api/v1/timesheets", headers=s["admin"]).json() == []
    assert client.post(f"/api/v1/timesheets/{sheet['id']}/approve", headers=s["other"], json={}).status_code == 403
    assert client.post(f"/api/v1/timesheets/{sheet['id']}/approve", headers=s["admin"], json={}).status_code == 404
    assert client.post(f"/api/v1/timesheets/{sheet['id']}/approve", headers=s["emp"], json={}).status_code == 403
    assert client.post(f"/api/v1/timesheets/{sheet['id']}/reject", headers=s["hr2"], json={}).json()["code"] == "note_required"
    r = client.post(f"/api/v1/timesheets/{sheet['id']}/reject", headers=s["hr2"], json={"note": "Split the meeting by project"})
    assert r.json()["status"] == "rejected"
    mine = client.get(url, headers=s["emp"]).json()
    assert mine["can_edit"] and mine["review_note"] == "Split the meeting by project"
    client.post(f"{url}/submit", headers=s["emp"])
    r = client.post(f"/api/v1/timesheets/{sheet['id']}/approve", headers=s["hr2"], json={})
    assert r.json()["status"] == "approved" and r.json()["reviewed_by"] == "Harsh Pal"
    actions = [h["action"] for h in client.get(url, headers=s["emp"]).json()["history"]]
    assert actions == ["Sent for approval", "Recalled to edit", "Sent again", "Sent back", "Sent again", "Approved"]

    # Approved is final for the employee; HR can reopen with a reason.
    assert client.post(f"{url}/recall", headers=s["emp"]).json()["code"] == "not_submitted"
    assert client.post(f"/api/v1/timesheets/{sheet['id']}/reopen", headers=s["admin"], json={"note": "x"}).status_code == 403
    assert client.post(f"/api/v1/timesheets/{sheet['id']}/reopen", headers=s["hr"], json={}).json()["code"] == "note_required"
    r = client.post(f"/api/v1/timesheets/{sheet['id']}/reopen", headers=s["hr"], json={"note": "Wrong project"})
    assert r.json()["status"] == "draft"
    assert client.get(url, headers=s["emp"]).json()["can_edit"]


def test_bulk_approve_and_hr_own_days(client):
    s = _setup(client)
    days = [_workday(1), _workday(2)]
    days = [days[0], days[1] if days[1] != days[0] else _workday(4)]
    ids = []
    for d in days:
        client.put(f"/api/v1/me/timesheets/{d.isoformat()}", headers=s["solo"], json=_entries(s))
        ids.append(client.post(f"/api/v1/me/timesheets/{d.isoformat()}/submit", headers=s["solo"]).json()["id"])
    assert client.get("/api/v1/timesheets/summary", headers=s["hr"]).json()["pending"] == 2
    assert client.get("/api/v1/timesheets/summary", headers=s["admin"]).json()["pending"] == 0
    r = client.post("/api/v1/timesheets/approve", headers=s["hr"], json={"ids": ids + [s["web"]]})
    assert r.json() == {"approved": 2, "skipped": 1}

    # HR can't approve their own, nor can other HR: the System Admin does (until someone else is named).
    d = _workday()
    client.put(f"/api/v1/me/timesheets/{d.isoformat()}", headers=s["hr"], json=_entries(s))
    own = client.post(f"/api/v1/me/timesheets/{d.isoformat()}/submit", headers=s["hr"]).json()["id"]
    assert client.post(f"/api/v1/timesheets/{own}/approve", headers=s["hr"], json={}).status_code == 403
    assert client.post(f"/api/v1/timesheets/{own}/approve", headers=s["hr2"], json={}).status_code == 403
    assert [x["id"] for x in client.get("/api/v1/timesheets", headers=s["admin"]).json()] == [own]
    assert client.get("/api/v1/timesheets/summary", headers=s["admin"]).json()["pending"] == 1
    assert client.post(f"/api/v1/timesheets/{own}/approve", headers=s["admin"], json={}).json()["status"] == "approved"


def test_attendance_comparison_flags(client):
    s = _setup(client)
    emp = s["ids"]["emp"]
    # Three different weekdays, whatever day the test runs (on a Monday, 1 and 3 days back are both Friday).
    picked: list[date] = []
    back = 1
    while len(picked) < 3:
        d = _workday(back)
        if d not in picked:
            picked.append(d)
        back += 2
    a, b, c = picked
    _office(emp, a, "10:00", "19:00")  # 9 hours in the office
    _office(emp, b, "10:00", "19:00")
    put = lambda d, dev, meet: client.put(f"/api/v1/me/timesheets/{d.isoformat()}", headers=s["emp"], json=_entries(s, dev, meet))  # noqa: E731
    assert put(a, 420, 60).json()["flag"] is None  # 8h logged vs 9h: within 1 hour
    f = put(b, 240, 60).json()["flag"]  # 5h vs 9h
    assert f["kind"] == "less_than_office" and "4h" in f["message"]
    assert put(c, 240, 60).json()["flag"]["kind"] == "no_attendance"
    client.put("/api/v1/timesheets/setup/settings", headers=s["hr"], json={"discrepancy_minutes": 300})
    assert client.get(f"/api/v1/me/timesheets/{b.isoformat()}", headers=s["emp"]).json()["flag"] is None

    # The month: days at work with nothing sent are "missing"; drafts don't count as sent.
    month = client.get(f"/api/v1/me/timesheets?month={a.strftime('%Y-%m')}", headers=s["emp"]).json()
    row = next(r for r in month["days"] if r["date"] == a.isoformat())
    assert row["missing"] and row["status"] == "draft" and row["attendance"]["minutes"] == 540
    client.post(f"/api/v1/me/timesheets/{a.isoformat()}/submit", headers=s["emp"])
    month = client.get(f"/api/v1/me/timesheets?month={a.strftime('%Y-%m')}", headers=s["emp"]).json()
    assert not next(r for r in month["days"] if r["date"] == a.isoformat())["missing"]

    # HR views and reports; nobody else sees other people's.
    assert client.get(f"/api/v1/timesheets/employees/{emp}?month={a.strftime('%Y-%m')}", headers=s["hr"]).status_code == 200
    assert client.get(f"/api/v1/timesheets/employees/{emp}", headers=s["other"]).status_code == 404
    assert client.get(f"/api/v1/timesheets/employees/{emp}", headers=s["admin"]).status_code == 404
    rep = client.get(f"/api/v1/timesheets/report?month={a.strftime('%Y-%m')}", headers=s["hr"]).json()
    assert rep["by_project"][0] == {"project": "Client X website", "client": "Client X", "minutes": 420, "people": 1}
    esha = next(p for p in rep["by_person"] if p["employee"]["full_name"] == "Esha Nair")
    assert esha["logged_minutes"] == 480 and esha["office_minutes"] >= 540
    csv = client.get(f"/api/v1/timesheets/entries.csv?month={a.strftime('%Y-%m')}", headers=s["hr"])
    assert csv.text.startswith("Date,Employee ID") and "Checkout page" in csv.text
    assert client.get("/api/v1/timesheets/report", headers=s["admin"]).status_code == 403
