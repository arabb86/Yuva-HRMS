"""Phase 5: office-network attendance, day rules, requests and approvals."""

from datetime import date, time, timedelta

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core import client_ip as cip
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.main import app
from app.models import AttendanceDay, AuditLog, User
from app.seed import ensure_attendance_defaults
from app.services import attendance as svc
from tests.conftest import auth, login, make_user

OFFICE = "183.83.38.235"
OFFICE_V6 = "2406:b400:d13:4434:9d4c:21b8:c5a5:fbb6"
HOME = "49.37.10.20"


@pytest.fixture
def at():
    """A test client whose requests come from the given address."""
    clients = []

    def make(ip: str) -> TestClient:
        c = TestClient(app, base_url="http://testserver", client=(ip, 50000))
        c.__enter__()
        clients.append(c)
        return c

    yield make
    for c in clients:
        c.__exit__(None, None, None)


def _setup(client):
    with SessionLocal() as db:
        ensure_attendance_defaults(db)
    hr_code, _, hr_uid = make_user(["hr_admin"], "Hema Rao", "hema@example.com")
    mgr_code, _, mgr_uid = make_user(["hr_admin"], "Harsh Pal", "harsh@example.com")
    emp_code, _, emp_uid = make_user(["employee"], "Esha Nair", "esha@example.com")
    solo_code, _, solo_uid = make_user(["employee"], "Sam Iyer", "sam@example.com")
    other_code, _, _ = make_user(["employee"], "Omar Khan", "omar@example.com")
    admin_code, _, _ = make_user(["super_admin"], "Arun Sen", "arun@example.com")
    with SessionLocal() as db:
        for uid in (hr_uid, mgr_uid, emp_uid, solo_uid):
            db.get(User, uid).employee.date_of_joining = date(2024, 1, 1)
        db.commit()
        ids = {k: str(db.get(User, u).employee_id) for k, u in (("hr", hr_uid), ("mgr", mgr_uid), ("emp", emp_uid), ("solo", solo_uid))}
    tok = lambda code: auth(login(client, code)["access_token"])  # noqa: E731
    return {"hr": tok(hr_code), "mgr": tok(mgr_code), "emp": tok(emp_code), "solo": tok(solo_code), "other": tok(other_code),
            "admin": tok(admin_code), "ids": ids}


def _put_day(emp_id, d: date, ci: str | None, co: str | None):
    """Record a past day directly, as a check-in on that day would have."""
    with SessionLocal() as db:
        from app.models import Employee

        emp = db.get(Employee, emp_id)
        row = AttendanceDay(employee_id=emp.id, work_date=d)
        svc._snapshot(row, svc.rules_on(svc.shift_for(emp, svc.default_shift(db)), d))
        if ci:
            row.check_in_at = svc._at(d, time.fromisoformat(ci))
            row.check_in_network = "Lakdipul office (IPv4)"
        if co:
            row.check_out_at = svc._at(d, time.fromisoformat(co))
        db.add(row)
        db.commit()


# ---------------------------------------------------------------- the network check

def test_check_in_only_from_the_office_network(client, at):
    s = _setup(client)
    office, home, v6 = at(OFFICE), at(HOME), at(OFFICE_V6)

    t = office.get("/api/v1/me/attendance/today", headers=s["emp"]).json()
    assert t["network"] == {"ip": OFFICE, "network": "Lakdipul office (IPv4)", "allowed": True} and t["can_check_in"]
    assert home.get("/api/v1/me/attendance/today", headers=s["emp"]).json()["network"]["allowed"] is False

    r = home.post("/api/v1/me/attendance/check-in", headers=s["emp"])
    assert r.status_code == 403 and r.json()["code"] == "not_office_network" and HOME in r.json()["message"]
    # A header claiming to be the office is ignored when no proxy is trusted.
    r = home.post("/api/v1/me/attendance/check-in", headers={**s["emp"], "X-Forwarded-For": OFFICE})
    assert r.status_code == 403

    r = office.post("/api/v1/me/attendance/check-in", headers=s["emp"])
    assert r.status_code == 200, r.text
    day = r.json()["day"]
    assert day["check_in"] and day["check_in_network"] == "Lakdipul office (IPv4)" and day["status"] in ("working", "present")
    assert office.post("/api/v1/me/attendance/check-in", headers=s["emp"]).json()["code"] == "already_checked_in"
    assert home.post("/api/v1/me/attendance/check-out", headers=s["emp"]).status_code == 403
    r = office.post("/api/v1/me/attendance/check-out", headers=s["emp"])
    assert r.status_code == 200 and r.json()["day"]["check_out"]

    # Any device in the office IPv6 range counts.
    assert v6.post("/api/v1/me/attendance/check-in", headers=s["solo"]).json()["day"]["check_in_network"] == "Lakdipul office (IPv6)"
    assert client.post("/api/v1/me/attendance/check-out", headers=s["mgr"]).json()["code"] == "not_checked_in"

    # HR sees the rejected attempts (a sign the office IP may have changed) and their own address.
    view = home.get("/api/v1/attendance/networks", headers=s["hr"]).json()
    assert view["your_ip"] == HOME and view["your_network"] is None
    assert view["rejected_recently"][0]["ip"] == HOME and view["rejected_recently"][0]["attempts"] == 3
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "attendance.check_in").count() == 2


def _req(peer: str, xff: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "client": (peer, 1), "headers": headers, "method": "GET", "path": "/"})


def test_forwarded_header_trusted_only_from_configured_proxies(monkeypatch):
    assert str(cip.client_ip(_req("8.8.8.8", OFFICE))) == "8.8.8.8"
    assert str(cip.client_ip(_req("::ffff:183.83.38.235"))) == OFFICE
    monkeypatch.setattr(get_settings(), "trusted_proxies", ["10.0.0.0/8"])
    cip._trusted.cache_clear()
    try:
        assert str(cip.client_ip(_req("10.1.2.3", OFFICE))) == OFFICE
        # The client can prepend anything; only the right-most untrusted hop counts.
        assert str(cip.client_ip(_req("10.1.2.3", f"{OFFICE}, 8.8.8.8"))) == "8.8.8.8"
        assert str(cip.client_ip(_req("10.1.2.3", "8.8.8.8, 10.9.9.9"))) == "8.8.8.8"
        assert str(cip.client_ip(_req("10.1.2.3", "not-an-ip"))) == "10.1.2.3"
        assert str(cip.client_ip(_req("8.8.4.4", OFFICE))) == "8.8.4.4"  # not a trusted proxy
    finally:
        cip._trusted.cache_clear()


# ---------------------------------------------------------------- day rules

def test_day_statuses_follow_the_shift(client):
    s = _setup(client)
    emp = s["ids"]["emp"]
    mon = date(2026, 10, 5)
    assert mon.weekday() == 0
    d = lambda n: mon + timedelta(days=n)  # noqa: E731
    _put_day(emp, d(0), "10:05", "19:10")  # present, within grace
    _put_day(emp, d(1), "10:35", "19:00")  # late (>30 min grace) and <9h -> half_day, counted late mark
    _put_day(emp, d(2), "10:00", "15:00")  # 5 hours: half day
    _put_day(emp, d(3), "10:00", "12:00")  # 2 hours: absent
    # d(4) Friday: nothing recorded -> absent
    _put_day(emp, d(5), "10:00", "14:00")  # Saturday 4h (<9h full day): half day
    # d(6) Sunday -> weekly off
    _put_day(emp, d(8), "09:55", None)  # Tuesday, forgot to check out
    _put_day(emp, d(9), "10:00", "18:00")  # Wednesday, 8h (<9h full day): half day, left an hour early
    client.post("/api/v1/attendance/holidays", headers=s["hr"], json={"date": d(7).isoformat(), "name": "Dussehra"})

    days = {x["date"]: x for x in client.get("/api/v1/me/attendance?month=2026-10", headers=s["emp"]).json()["days"]}
    st = lambda n: days[d(n).isoformat()]["status"]  # noqa: E731
    assert [st(n) for n in range(10)] == ["present", "half_day", "half_day", "absent", "absent", "half_day", "weekly_off",
                                          "holiday", "missing_checkout", "half_day"]
    assert days[d(1).isoformat()]["late"] and days[d(1).isoformat()]["late_minutes"] == 35
    assert not days[d(0).isoformat()]["late"]
    assert days[d(5).isoformat()]["shift"]["end"] == "19:00"
    assert days[d(7).isoformat()]["holiday_name"] == "Dussehra"
    assert days[d(9).isoformat()]["left_early"] is False  # off until HR switches it on

    assert client.put("/api/v1/attendance/rules", headers=s["hr"], json={"left_early_enabled": True}).status_code == 200
    m = client.get("/api/v1/me/attendance?month=2026-10", headers=s["emp"]).json()
    w = next(x for x in m["days"] if x["date"] == d(9).isoformat())
    assert w["left_early"] and w["early_minutes"] == 60
    assert m["summary"]["late"] == 1 and m["summary"]["left_early"] == 4 and m["summary"]["half_day"] == 4
    assert m["summary"]["holidays"] == 1 and m["summary"]["missing_checkout"] == 1
    before = next(x for x in client.get("/api/v1/me/attendance?month=2023-12", headers=s["emp"]).json()["days"])
    assert before["status"] == "not_employed"


def test_general_shift_new_defaults(client):
    s = _setup(client)
    emp = s["ids"]["emp"]
    mon = date(2026, 10, 5)
    d = lambda n: mon + timedelta(days=n)  # noqa: E731
    _put_day(emp, d(0), "10:30", "19:30")  # on grace boundary -> not late, 9h -> present
    _put_day(emp, d(1), "10:31", "19:00")  # 31 min after start, <9h -> counted late mark
    _put_day(emp, d(2), "10:00", "18:50")  # 8h 50m -> half_day
    _put_day(emp, d(3), "10:00", "19:00")  # 9h -> present
    _put_day(emp, d(5), "10:00", "14:00")  # Saturday 4h -> half_day

    days = {x["date"]: x for x in client.get("/api/v1/me/attendance?month=2026-10", headers=s["emp"]).json()["days"]}
    assert days[d(0).isoformat()]["late"] is False and days[d(0).isoformat()]["status"] == "present"
    assert days[d(1).isoformat()]["late"] is True and days[d(1).isoformat()]["late_minutes"] == 31
    assert days[d(2).isoformat()]["status"] == "half_day"
    assert days[d(3).isoformat()]["status"] == "present"
    assert days[d(5).isoformat()]["status"] == "half_day"


def test_overtime_covers_late_mark(client):
    s = _setup(client)
    emp = s["ids"]["emp"]
    mon = date(2026, 10, 5)
    d = lambda n: mon + timedelta(days=n)  # noqa: E731
    _put_day(emp, d(0), "10:45", "19:50")  # 9h 05m: Late, covered + 5 min overtime
    _put_day(emp, d(1), "10:45", "19:00")  # 8h 15m: counted late mark, 0 overtime

    m = client.get("/api/v1/me/attendance?month=2026-10", headers=s["emp"]).json()
    days = {x["date"]: x for x in m["days"]}
    covered = days[d(0).isoformat()]
    assert covered["status"] == "present"
    assert covered["late"] is False and covered["late_covered"] is True
    assert covered["overtime_minutes"] == 5

    counted = days[d(1).isoformat()]
    assert counted["late"] is True and counted["late_covered"] is False
    assert counted["overtime_minutes"] == 0

    assert m["summary"]["late"] == 1
    assert m["summary"]["late_covered"] == 1
    assert m["summary"]["overtime_minutes"] == 5

    csv_text = client.get("/api/v1/attendance/report.csv?month=2026-10", headers=s["hr"]).text
    assert "Overtime (h)" in csv_text


def test_parallel_approvers_first_action_wins(client):
    s = _setup(client)
    from sqlalchemy import select

    from app.models import Employee, User
    from app.services.attendance import org_today
    from tests.conftest import auth, login, make_user

    mgr_username, _, mgr_user_id = make_user(["manager"], "Maya Manager")
    with SessionLocal() as db:
        mgr_emp_id = db.scalar(select(User.employee_id).where(User.id == mgr_user_id))
        emp = db.get(Employee, s["ids"]["emp"])
        emp.reporting_manager_id = mgr_emp_id
        db.commit()
    mgr_hdr = auth(login(client, mgr_username)["access_token"])

    today = org_today()
    d1 = today - timedelta(days=1)
    while d1.weekday() == 6:
        d1 -= timedelta(days=1)
    r1 = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                     json={"kind": "correction", "start_date": d1.isoformat(), "check_in_time": "10:00",
                           "check_out_time": "19:00", "reason": "Missed punch"}).json()
    assert r1["status"] == "pending"

    # Both manager and HR see it as reviewable, and both received a notification.
    hr_list = client.get("/api/v1/attendance/requests?status=pending", headers=s["hr"]).json()
    assert any(x["id"] == r1["id"] and x["can_review"] for x in hr_list)
    mgr_list = client.get("/api/v1/team/approvals", headers=mgr_hdr).json()["attendance"]
    assert any(x["id"] == r1["id"] and x["can_review"] for x in mgr_list)

    # Manager approves -> immediately approved; HR's buttons are gone and day counts as present.
    app_res = client.post(f"/api/v1/attendance/requests/{r1['id']}/approve", headers=mgr_hdr, json={"note": None})
    assert app_res.status_code == 200 and app_res.json()["status"] == "approved"
    assert client.post(f"/api/v1/attendance/requests/{r1['id']}/approve", headers=s["hr"], json={"note": None}).json()["code"] == "already_reviewed"
    hr_done = client.get("/api/v1/attendance/requests?status=approved", headers=s["hr"]).json()
    assert any(x["id"] == r1["id"] and not x["can_review"] for x in hr_done)

    # Second request: HR rejects first -> immediately rejected; manager cannot approve.
    d2 = d1 - timedelta(days=1)
    while d2.weekday() == 6:
        d2 -= timedelta(days=1)
    r2 = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                     json={"kind": "correction", "start_date": d2.isoformat(), "check_in_time": "10:00",
                           "check_out_time": "19:00", "reason": "Missed punch 2"}).json()
    rej_res = client.post(f"/api/v1/attendance/requests/{r2['id']}/reject", headers=s["hr"], json={"note": "Not valid"})
    assert rej_res.status_code == 200 and rej_res.json()["status"] == "rejected"
    assert client.post(f"/api/v1/attendance/requests/{r2['id']}/approve", headers=mgr_hdr, json={"note": None}).json()["code"] == "already_reviewed"


def test_attendance_request_emails(client):
    s = _setup(client)
    from sqlalchemy import select

    from app.models import Employee, User
    from app.services import email as email_service
    from app.services.attendance import org_today
    from tests.conftest import auth, login, make_user

    mgr_username, _, mgr_user_id = make_user(["manager"], "Maya Manager", email="maya.mgr@example.com")
    with SessionLocal() as db:
        mgr_emp_id = db.scalar(select(User.employee_id).where(User.id == mgr_user_id))
        emp = db.get(Employee, s["ids"]["emp"])
        emp.reporting_manager_id = mgr_emp_id
        db.commit()
    mgr_hdr = auth(login(client, mgr_username)["access_token"])

    today = org_today()
    d1 = today - timedelta(days=1)
    while d1.weekday() == 6:
        d1 -= timedelta(days=1)

    email_service.OUTBOX.clear()
    r1 = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                     json={"kind": "correction", "start_date": d1.isoformat(), "check_in_time": "10:00",
                           "check_out_time": "19:00", "reason": "Network down"}).json()
    # One email each to manager and HR users; none to employee.
    tos = [m["To"] for m in email_service.OUTBOX]
    assert len(tos) == 3 and set(tos) == {"maya.mgr@example.com", "hema@example.com", "harsh@example.com"}

    email_service.OUTBOX.clear()
    assert client.post(f"/api/v1/attendance/requests/{r1['id']}/approve", headers=mgr_hdr, json={"note": None}).status_code == 200
    assert len(email_service.OUTBOX) == 1
    assert "approved" in email_service.OUTBOX[0]["Subject"].lower()
    assert email_service.OUTBOX[0]["To"] != "maya.mgr@example.com"

    d2 = d1 - timedelta(days=1)
    while d2.weekday() == 6:
        d2 -= timedelta(days=1)
    r2 = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                     json={"kind": "correction", "start_date": d2.isoformat(), "check_in_time": "10:00",
                           "check_out_time": "19:00", "reason": "Network down 2"}).json()
    email_service.OUTBOX.clear()
    assert client.post(f"/api/v1/attendance/requests/{r2['id']}/reject", headers=s["hr"], json={"note": "No proof"}).status_code == 200
    assert len(email_service.OUTBOX) == 1
    assert "No proof" in email_service.OUTBOX[0].get_body(preferencelist=("plain",)).get_content()


def test_employee_corrections_window_and_finalized_payroll(client):
    s = _setup(client)
    from app.models import PayrollRun, RunStatus, Timesheet, TimesheetStatus
    from app.services.attendance import org_today

    today = org_today()
    prev_month_end = today.replace(day=1) - timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)
    two_months_back = (prev_month_start - timedelta(days=1)).replace(day=15)

    # 1. Two months back is refused.
    r_old = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                        json={"kind": "correction", "start_date": two_months_back.isoformat(),
                              "check_in_time": "10:00", "check_out_time": "19:00", "reason": "Too old"})
    assert r_old.status_code == 400 and r_old.json()["code"] == "invalid_date"

    # 2. Day in previous month with an approved timesheet is refused with the exact message.
    d_ts = prev_month_start + timedelta(days=1)
    d_free = prev_month_start + timedelta(days=2)
    with SessionLocal() as db:
        db.add(Timesheet(employee_id=s["ids"]["emp"], work_date=d_ts, status=TimesheetStatus.approved, total_minutes=480))
        db.commit()
    r_ts = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                       json={"kind": "correction", "start_date": d_ts.isoformat(),
                             "check_in_time": "10:00", "check_out_time": "19:00", "reason": "Late punch"})
    assert r_ts.status_code == 409
    assert r_ts.json()["message"] == "This month’s timesheet is approved. Ask HR to correct it."
    with SessionLocal() as db:
        from app.models import Employee
        emp = db.get(Employee, s["ids"]["emp"])
        assert svc.timesheet_locked(db, emp, d_ts) is True
        assert svc.timesheet_locked(db, emp, d_free) is False

    # 3. Day in previous month without a timesheet is accepted.
    r_ok = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                       json={"kind": "correction", "start_date": d_free.isoformat(),
                             "check_in_time": "10:00", "check_out_time": "19:00", "reason": "No punch"})
    assert r_ok.status_code == 201
    req_id = r_ok.json()["id"]

    # 4. Approving a correction for a month whose payroll is finalised is refused.
    with SessionLocal() as db:
        db.add(PayrollRun(month=prev_month_start, status=RunStatus.finalized, version=1))
        db.commit()
    r_fin = client.post(f"/api/v1/attendance/requests/{req_id}/approve", headers=s["hr"], json={"note": None})
    assert r_fin.status_code == 409
    assert r_fin.json()["message"] == "Payroll for this month is finalised. Reopen it first."


def test_hr_corrections_blocked_when_payroll_finalized(client):
    s = _setup(client)
    from app.models import PayrollRun, RunStatus
    from app.services.attendance import org_today

    today = org_today()
    last_month_end = today.replace(day=1) - timedelta(days=1)
    d = last_month_end
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    with SessionLocal() as db:
        run = PayrollRun(month=d.replace(day=1), status=RunStatus.finalized, version=1)
        db.add(run)
        db.commit()
        run_id = run.id

    url = f"/api/v1/attendance/employees/{s['ids']['emp']}/days/{d.isoformat()}"
    body = {"check_in_time": "10:00", "check_out_time": "19:00", "note": "Missed punch"}
    r1 = client.put(url, headers=s["hr"], json=body)
    assert r1.status_code == 409
    assert r1.json()["message"] == "Payroll for this month is finalised. Reopen it first."

    # After reopening payroll (status -> draft), HR correction succeeds.
    with SessionLocal() as db:
        run = db.get(PayrollRun, run_id)
        run.status = RunStatus.draft
        db.commit()
    assert client.put(url, headers=s["hr"], json=body).status_code == 204


# ---------------------------------------------------------------- requests and approvals

def test_correction_goes_to_hr(client):
    s = _setup(client)
    from app.services.attendance import org_today

    today = org_today()
    last_month_end = today.replace(day=1) - timedelta(days=1)
    fri = last_month_end
    while fri.weekday() >= 5:
        fri -= timedelta(days=1)
    mon_str = fri.strftime("%Y-%m")
    body = {"kind": "correction", "start_date": fri.isoformat(), "check_in_time": "10:00", "check_out_time": "19:00",
            "reason": "Office internet was down"}
    assert client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                       json={**body, "check_in_time": None}).json()["code"] == "check_in_needed"
    assert client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                       json={**body, "check_out_time": "09:00"}).status_code == 422
    r = client.post("/api/v1/me/attendance/requests", headers=s["emp"], json=body)
    assert r.status_code == 201, r.text
    req = r.json()
    assert req["status"] == "pending" and req["can_cancel"] and not req["can_review"]
    assert client.post("/api/v1/me/attendance/requests", headers=s["emp"], json=body).json()["code"] == "request_exists"
    month = client.get(f"/api/v1/me/attendance?month={mon_str}", headers=s["emp"]).json()
    assert next(x for x in month["days"] if x["date"] == fri.isoformat())["has_pending_request"]

    # HR sees it; nobody else does; the employee can't approve their own.
    queue = client.get("/api/v1/attendance/requests", headers=s["mgr"]).json()
    assert [q["id"] for q in queue] == [req["id"]] and queue[0]["can_review"]
    assert client.get("/api/v1/attendance/requests", headers=s["other"]).status_code == 403
    assert client.get("/api/v1/attendance/requests", headers=s["admin"]).json() == []
    assert client.post(f"/api/v1/attendance/requests/{req['id']}/approve", headers=s["admin"], json={}).status_code == 404
    assert client.post(f"/api/v1/attendance/requests/{req['id']}/approve", headers=s["emp"], json={}).status_code == 403
    assert client.post(f"/api/v1/attendance/requests/{req['id']}/reject", headers=s["mgr"], json={}).json()["code"] == "note_required"
    r = client.post(f"/api/v1/attendance/requests/{req['id']}/approve", headers=s["mgr"], json={"note": "OK"})
    assert r.json()["status"] == "approved" and r.json()["reviewed_by"] == "Harsh Pal"
    assert client.post(f"/api/v1/attendance/requests/{req['id']}/approve", headers=s["mgr"], json={}).json()["code"] == "already_reviewed"
    day = next(x for x in client.get(f"/api/v1/me/attendance?month={mon_str}", headers=s["emp"]).json()["days"]
               if x["date"] == fri.isoformat())
    assert day["status"] == "present" and day["is_corrected"] and day["check_in"] == "10:00"

    # Only HR sees other people's attendance.
    assert client.get(f"/api/v1/attendance/employees/{s['ids']['emp']}?month={mon_str}", headers=s["other"]).status_code == 404
    assert client.get(f"/api/v1/attendance/employees/{s['ids']['emp']}?month={mon_str}", headers=s["admin"]).status_code == 404
    for who in ("emp", "admin"):
        assert client.get("/api/v1/attendance/register", headers=s[who]).status_code == 403

    # HR's own request goes to the System Admin (until someone else is named), not to other HR.
    hr_req = client.post("/api/v1/me/attendance/requests", headers=s["hr"], json=body).json()
    assert client.post(f"/api/v1/attendance/requests/{hr_req['id']}/approve", headers=s["mgr"], json={}).status_code == 403
    assert [q["id"] for q in client.get("/api/v1/attendance/requests", headers=s["admin"]).json()] == [hr_req["id"]]
    assert client.post(f"/api/v1/attendance/requests/{hr_req['id']}/approve", headers=s["admin"], json={}).json()["status"] == "approved"


def test_work_from_home_skips_the_network(client, at):
    s = _setup(client)
    assert client.put("/api/v1/attendance/rules", headers=s["hr"], json={"allow_wfh_requests": True}).status_code == 200
    home = at(HOME)
    today = svc.org_today()
    wfh = {"kind": "work_from_home", "start_date": today.isoformat(), "end_date": today.isoformat(),
           "reason": "Plumber visit"}
    r = client.post("/api/v1/me/attendance/requests", headers=s["solo"], json=wfh)
    assert r.status_code == 201
    assert client.post("/api/v1/me/attendance/requests", headers=s["solo"], json=wfh).json()["code"] == "request_exists"
    hr_q = client.get("/api/v1/attendance/requests", headers=s["hr"]).json()
    assert len(hr_q) == 1 and hr_q[0]["can_review"]
    assert home.post("/api/v1/me/attendance/check-in", headers=s["solo"]).status_code == 403  # still pending
    client.post(f"/api/v1/attendance/requests/{r.json()['id']}/approve", headers=s["hr"], json={})
    r = home.post("/api/v1/me/attendance/check-in", headers=s["solo"])
    assert r.status_code == 200 and r.json()["day"]["check_in_network"] == "Work from home" and r.json()["day"]["remote"]

    # Cancelling: only your own, only while pending.
    r = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                    json={"kind": "on_duty", "start_date": today.isoformat(), "reason": "Client visit in Gachibowli"})
    rid = r.json()["id"]
    assert client.post(f"/api/v1/me/attendance/requests/{rid}/cancel", headers=s["solo"]).status_code == 404
    assert client.post(f"/api/v1/me/attendance/requests/{rid}/cancel", headers=s["emp"]).json()["status"] == "cancelled"


def test_wfh_switch_and_one_day_rule(client):
    s = _setup(client)
    today = svc.org_today()
    assert client.get("/api/v1/me/attendance/rules", headers=s["emp"]).json()["allow_wfh_requests"] is False

    # Off by default -> new WFH request is refused.
    one_day = {"kind": "work_from_home", "start_date": today.isoformat(), "end_date": today.isoformat(), "reason": "Repair"}
    r_off = client.post("/api/v1/me/attendance/requests", headers=s["emp"], json=one_day)
    assert r_off.status_code == 403 and r_off.json()["code"] == "wfh_disabled"

    # Switch on -> 2-day request refused, 1-day accepted.
    assert client.put("/api/v1/attendance/rules", headers=s["hr"], json={"allow_wfh_requests": True}).status_code == 200
    two_days = {**one_day, "end_date": (today + timedelta(days=1)).isoformat()}
    assert client.post("/api/v1/me/attendance/requests", headers=s["emp"], json=two_days).status_code == 422
    r_ok = client.post("/api/v1/me/attendance/requests", headers=s["emp"], json=one_day)
    assert r_ok.status_code == 201
    req_id = r_ok.json()["id"]

    # Switch back off -> new WFH refused, but waiting request can still be approved.
    assert client.put("/api/v1/attendance/rules", headers=s["hr"], json={"allow_wfh_requests": False}).status_code == 200
    assert client.post("/api/v1/me/attendance/requests", headers=s["solo"], json=one_day).status_code == 403
    app_r = client.post(f"/api/v1/attendance/requests/{req_id}/approve", headers=s["hr"], json={"note": None})
    assert app_r.status_code == 200 and app_r.json()["status"] == "approved"


def test_client_site_requests(client, at, monkeypatch):
    s = _setup(client)
    from app.models import AttendanceRequest, RequestKind, RequestStatus
    from app.services import email as email_service

    # Run on a working day: on a Sunday the approved day shows as weekly off, not present.
    today = svc.org_today()
    while today.weekday() >= 5:
        today -= timedelta(days=1)
    monkeypatch.setattr(svc, "org_today", lambda: today)
    # Two-day Client site request is refused.
    two_days = {"kind": "on_duty", "start_date": today.isoformat(), "end_date": (today + timedelta(days=1)).isoformat(),
                "reason": "Client visit"}
    assert client.post("/api/v1/me/attendance/requests", headers=s["emp"], json=two_days).status_code == 422

    # One-day Client site request is accepted and email uses "client site".
    email_service.OUTBOX.clear()
    one_day = {"kind": "on_duty", "start_date": today.isoformat(), "end_date": today.isoformat(), "reason": "Client visit"}
    r = client.post("/api/v1/me/attendance/requests", headers=s["emp"], json=one_day)
    assert r.status_code == 201
    assert "client site" in email_service.OUTBOX[0]["Subject"].lower()

    # Approved Client site counts as present, but check-in from outside office network is still refused.
    assert client.post(f"/api/v1/attendance/requests/{r.json()['id']}/approve", headers=s["hr"], json={"note": None}).status_code == 200
    home = at(HOME)
    assert home.post("/api/v1/me/attendance/check-in", headers=s["emp"]).status_code == 403
    today_card = home.get("/api/v1/me/attendance/today", headers=s["emp"]).json()
    assert today_card["day"]["status"] == "present" and today_card["day"]["remote"] == "on_duty"

    # Legacy waiting multi-day on_duty request can still be approved as-is.
    with SessionLocal() as db:
        legacy = AttendanceRequest(
            employee_id=s["ids"]["solo"], kind=RequestKind.on_duty,
            start_date=today + timedelta(days=2), end_date=today + timedelta(days=4),
            reason="Legacy multi-day", status=RequestStatus.pending,
        )
        db.add(legacy)
        db.commit()
        legacy_id = legacy.id
    assert client.post(f"/api/v1/attendance/requests/{legacy_id}/approve", headers=s["hr"], json={"note": None}).status_code == 200


def test_attendance_request_optional_document(client):
    s = _setup(client)
    from sqlalchemy import select

    from app.models import Employee, User
    from tests.conftest import auth, login, make_user

    mgr_username, _, mgr_user_id = make_user(["manager"], "Maya Manager")
    with SessionLocal() as db:
        mgr_emp_id = db.scalar(select(User.employee_id).where(User.id == mgr_user_id))
        emp = db.get(Employee, s["ids"]["emp"])
        emp.reporting_manager_id = mgr_emp_id
        db.commit()
    mgr_hdr = auth(login(client, mgr_username)["access_token"])

    today = svc.org_today()
    # 1. Request without file works.
    r_no_file = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                            json={"kind": "on_duty", "start_date": today.isoformat(), "reason": "Site A"})
    assert r_no_file.status_code == 201 and r_no_file.json()["document_name"] is None

    # 2. Request with a valid PDF works.
    d2 = today + timedelta(days=1)
    r_with_file = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                              json={"kind": "on_duty", "start_date": d2.isoformat(), "reason": "Site B"})
    assert r_with_file.status_code == 201
    req_id = r_with_file.json()["id"]
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    up = client.post(f"/api/v1/me/attendance/requests/{req_id}/document", headers=s["emp"],
                     files={"file": ("proof.pdf", pdf_bytes, "application/pdf")})
    assert up.status_code == 200 and up.json()["document_name"] == "proof.pdf"

    # 3. Renamed non-PDF (e.g. .exe or HTML renamed to .pdf) is refused.
    bad_exe = client.post(f"/api/v1/me/attendance/requests/{req_id}/document", headers=s["emp"],
                          files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")})
    assert bad_exe.status_code == 400 and bad_exe.json()["code"] == "unsupported_file"
    bad_renamed = client.post(f"/api/v1/me/attendance/requests/{req_id}/document", headers=s["emp"],
                              files={"file": ("fake.pdf", b"<html>not a pdf</html>", "application/pdf")})
    assert bad_renamed.status_code == 400 and bad_renamed.json()["code"] == "unsupported_file"

    # 4. 12 MB file is refused.
    big = client.post(f"/api/v1/me/attendance/requests/{req_id}/document", headers=s["emp"],
                      files={"file": ("big.pdf", b"%PDF-1.4\n" + b"0" * (12 * 1024 * 1024), "application/pdf")})
    assert big.status_code in (400, 413)

    # 5. Requester, reporting manager, and HR can open it; another employee gets 404.
    dl_url = f"/api/v1/attendance/requests/{req_id}/document"
    assert client.get(dl_url, headers=s["emp"]).status_code == 200
    assert client.get(dl_url, headers=mgr_hdr).status_code == 200
    assert client.get(dl_url, headers=s["hr"]).status_code == 200
    assert client.get(dl_url, headers=s["solo"]).status_code == 404


def test_hr_fixes_days_but_not_their_own(client):
    s = _setup(client)
    d = date(2026, 10, 8)
    body = {"check_in_time": "10:00", "check_out_time": "19:00", "note": "Badge reader log"}
    url = f"/api/v1/attendance/employees/{s['ids']['emp']}/days/{d.isoformat()}"
    assert client.put(url, headers=s["other"], json=body).status_code == 403
    assert client.put(url, headers=s["hr"], json=body).status_code == 204
    m = client.get(f"/api/v1/attendance/employees/{s['ids']['emp']}?month=2026-10", headers=s["hr"]).json()
    assert m["can_edit"] and next(x for x in m["days"] if x["date"] == d.isoformat())["status"] == "present"
    own = f"/api/v1/attendance/employees/{s['ids']['hr']}/days/{d.isoformat()}"
    assert client.put(own, headers=s["hr"], json=body).json()["code"] == "self_change_not_allowed"
    future = f"/api/v1/attendance/employees/{s['ids']['emp']}/days/{(svc.org_today() + timedelta(days=2)).isoformat()}"
    assert client.put(future, headers=s["hr"], json=body).status_code == 400


# ---------------------------------------------------------------- settings and reports

def test_shifts_holidays_networks_and_report(client):
    s = _setup(client)
    shifts = client.get("/api/v1/attendance/shifts", headers=s["hr"]).json()
    general = shifts[0]
    assert general["is_default"] and [d["weekday"] for d in general["days"]] == [0, 1, 2, 3, 4, 5]
    assert general["days"][5] == {"weekday": 5, "start_time": "10:00", "end_time": "19:00", "full_day_minutes": 540,
                                  "half_day_minutes": 240}
    early = {"name": "Early", "grace_minutes": 10, "days": [
        {"weekday": wd, "start_time": "08:00", "end_time": "17:00", "full_day_minutes": 480, "half_day_minutes": 240}
        for wd in range(5)]}
    assert client.post("/api/v1/attendance/shifts", headers=s["other"], json=early).status_code == 403
    r = client.post("/api/v1/attendance/shifts", headers=s["hr"], json=early)
    assert r.status_code == 201 and not r.json()["is_default"]
    sid = r.json()["id"]
    assert client.post("/api/v1/attendance/shifts", headers=s["hr"], json=early).json()["code"] == "name_taken"

    # Assign it to Esha: her days now follow it, and Saturday becomes a weekly off for her.
    assert client.patch(f"/api/v1/employees/{s['ids']['emp']}", headers=s["hr"], json={"shift_id": sid}).status_code == 200
    assert client.get(f"/api/v1/employees/{s['ids']['emp']}", headers=s["hr"]).json()["shift"]["name"] == "Early"
    days = {x["date"]: x for x in client.get("/api/v1/me/attendance?month=2026-10", headers=s["emp"]).json()["days"]}
    assert days["2026-10-05"]["shift"]["start"] == "08:00" and days["2026-10-10"]["status"] == "weekly_off"
    assert client.patch(f"/api/v1/attendance/shifts/{sid}", headers=s["hr"], json={"is_active": False}).json()["code"] == "shift_in_use"
    assert client.patch(f"/api/v1/attendance/shifts/{general['id']}", headers=s["hr"],
                        json={"is_active": False}).json()["code"] == "default_shift"
    r = client.patch(f"/api/v1/attendance/shifts/{sid}", headers=s["hr"], json={"is_default": True})
    assert r.json()["is_default"]
    assert [x["name"] for x in client.get("/api/v1/attendance/shifts", headers=s["hr"]).json() if x["is_default"]] == ["Early"]

    # Holidays.
    h = client.post("/api/v1/attendance/holidays", headers=s["hr"], json={"date": "2026-12-25", "name": "Christmas"})
    assert h.status_code == 201
    dup = client.post("/api/v1/attendance/holidays", headers=s["hr"], json={"date": "2026-12-25", "name": "X-mas"})
    assert dup.status_code == 409 and dup.json()["message"] == "25 Dec 2026 is already a holiday: Christmas."
    assert [x["name"] for x in client.get("/api/v1/attendance/holidays?year=2026", headers=s["emp"]).json()] == ["Christmas"]
    assert client.delete(f"/api/v1/attendance/holidays/{h.json()['id']}", headers=s["hr"]).status_code == 204

    # Networks: normalised, de-duplicated, too-wide ranges refused.
    r = client.post("/api/v1/attendance/networks", headers=s["hr"], json={"name": "Backup line", "cidr": "203.0.113.7"})
    assert r.status_code == 201 and r.json()["cidr"] == "203.0.113.7/32"
    assert client.post("/api/v1/attendance/networks", headers=s["hr"], json={"name": "Dup", "cidr": "203.0.113.7/32"}).status_code == 409
    assert client.post("/api/v1/attendance/networks", headers=s["hr"], json={"name": "All", "cidr": "0.0.0.0/0"}).status_code == 422
    assert client.post("/api/v1/attendance/networks", headers=s["hr"], json={"name": "Bad", "cidr": "office"}).status_code == 422
    nid = r.json()["id"]
    assert client.patch(f"/api/v1/attendance/networks/{nid}", headers=s["hr"], json={"is_active": False}).json()["is_active"] is False
    assert client.delete(f"/api/v1/attendance/networks/{nid}", headers=s["hr"]).status_code == 204

    # Monthly report: HR sees everyone; CSV downloads.
    _put_day(s["ids"]["emp"], date(2026, 10, 5), "08:00", "17:00")
    rows = client.get("/api/v1/attendance/report?month=2026-10", headers=s["hr"]).json()
    assert len(rows) == 5  # staff only: the System Admin isn't listed
    assert client.get("/api/v1/attendance/report?month=2026-10", headers=s["admin"]).status_code == 403
    csv = client.get("/api/v1/attendance/report.csv?month=2026-10", headers=s["hr"])
    assert csv.headers["content-type"].startswith("text/csv") and "attendance-2026-10.csv" in csv.headers["content-disposition"]
    assert csv.text.splitlines()[0].startswith("Employee ID,Name") and "Esha Nair" in csv.text
    summ = client.get("/api/v1/attendance/summary", headers=s["hr"]).json()
    assert {"expected", "checked_in", "late", "pending_requests"} <= set(summ)



def test_before_joining_the_card_shows_when_check_in_opens(client, at):
    """Before the joining date the check-in card stays, switched off, with the date and that day's shift (20 Nov 2026)."""
    from app.services.onboarding import org_today

    s = _setup(client)
    joins = org_today() + timedelta(days=3)
    with SessionLocal() as db:
        from app.models import Employee

        db.get(Employee, s["ids"]["emp"]).date_of_joining = joins
        db.commit()
    office = at(OFFICE)
    t = office.get("/api/v1/me/attendance/today", headers=s["emp"]).json()
    assert t["day"]["status"] == "not_employed" and t["can_check_in"] is False
    assert t["starts_on"] == joins.isoformat() and t["first_day"]["date"] == joins.isoformat()
    assert office.post("/api/v1/me/attendance/check-in", headers=s["emp"]).json()["code"] == "not_employed"
    # A check-in from before HR moved the joining date later doesn't offer Check out.
    _put_day(s["ids"]["emp"], org_today(), "09:40", None)
    t = office.get("/api/v1/me/attendance/today", headers=s["emp"]).json()
    assert t["can_check_out"] is False and t["starts_on"] == joins.isoformat()
    # Someone who has already joined gets neither.
    t = office.get("/api/v1/me/attendance/today", headers=s["solo"]).json()
    assert t["starts_on"] is None and t["first_day"] is None


def test_saturday_is_full_day(client):
    """A1: General shift Saturday is 10:00-19:00 (540m full, 240m half, 30m grace)."""
    s = _setup(client)
    today = svc.org_today()
    # Find the most recent Saturday strictly before today, and two Saturdays before that.
    days_since_sat = (today.weekday() - 5) % 7 or 7
    sat1 = today - timedelta(days=days_since_sat)
    sat2 = sat1 - timedelta(days=7)
    sat3 = sat1 - timedelta(days=14)

    _put_day(s["ids"]["emp"], sat1, "10:00", "14:00")
    _put_day(s["ids"]["emp"], sat2, "10:00", "19:00")
    _put_day(s["ids"]["emp"], sat3, "10:31", "19:00")

    with SessionLocal() as db:
        from app.models import Employee

        emp = db.get(Employee, s["ids"]["emp"])
        ctx = svc.load_context(db, [emp.id], sat3, sat1)
        d1 = svc.build_day(emp, sat1, ctx)
        d2 = svc.build_day(emp, sat2, ctx)
        d3 = svc.build_day(emp, sat3, ctx)

    assert d1.status == "half_day" and d1.late is False
    assert d2.status == "present" and d2.late is False
    assert d3.late is True and d3.late_minutes == 31


def test_who_approves_attendance_requests(client):
    """A3: HR chooses who approves attendance requests (either, manager_only, hr_only)."""
    s = _setup(client)
    rm_code, _, rm_uid = make_user(["manager"], "Ravi Menon", "ravi@example.com")
    with SessionLocal() as db:
        from app.models import Employee

        rm_user = db.get(User, rm_uid)
        rm_user.employee.date_of_joining = date(2024, 1, 1)
        db.get(Employee, s["ids"]["emp"]).reporting_manager_id = rm_user.employee_id
        db.commit()
    rm_hdr = auth(login(client, rm_code)["access_token"])

    today = svc.org_today()
    # Last week's Monday, so both Monday and Tuesday are always in the past.
    mon = today - timedelta(days=today.weekday() + 7)
    d1 = mon.isoformat()
    d2 = (mon + timedelta(days=1)).isoformat()

    assert client.get("/api/v1/attendance/rules", headers=s["hr"]).json()["request_approver"] == "either"

    # 1. Request created while setting is "either" keeps both approvers even after switching to "manager_only".
    r_either = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                           json={"kind": "correction", "start_date": d1, "check_in_time": "10:00", "reason": "Either"})
    assert r_either.status_code == 201
    either_id = r_either.json()["id"]

    # Switch to manager_only.
    assert client.put("/api/v1/attendance/rules", headers=s["hr"], json={"request_approver": "manager_only"}).status_code == 200

    # Waiting request from earlier ("either") can still be approved by HR.
    assert client.post(f"/api/v1/attendance/requests/{either_id}/approve", headers=s["hr"], json={}).status_code == 200

    # New request from someone with a manager: HR gets 403, manager can approve.
    r_mgr = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                        json={"kind": "correction", "start_date": d2, "check_in_time": "10:00", "reason": "Mgr only"})
    assert r_mgr.status_code == 201
    mgr_req_id = r_mgr.json()["id"]
    assert client.post(f"/api/v1/attendance/requests/{mgr_req_id}/approve", headers=s["hr"], json={}).status_code == 403
    assert client.post(f"/api/v1/attendance/requests/{mgr_req_id}/approve", headers=rm_hdr, json={}).status_code == 200

    # New request from someone without a manager (solo): HR can act.
    r_solo = client.post("/api/v1/me/attendance/requests", headers=s["solo"],
                         json={"kind": "correction", "start_date": d1, "check_in_time": "10:00", "reason": "No mgr"})
    assert r_solo.status_code == 201
    assert client.post(f"/api/v1/attendance/requests/{r_solo.json()['id']}/approve", headers=s["hr"], json={}).status_code == 200

    # 2. Switch to hr_only: manager has no buttons (can_review=False) and gets 403; HR can approve.
    assert client.put("/api/v1/attendance/rules", headers=s["hr"], json={"request_approver": "hr_only"}).status_code == 200
    r_hr = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                       json={"kind": "correction", "start_date": d1, "check_in_time": "10:00", "reason": "HR only"})
    assert r_hr.status_code == 201
    hr_req_id = r_hr.json()["id"]
    rm_q = [x for x in client.get("/api/v1/team/approvals", headers=rm_hdr).json()["attendance"] if x["id"] == hr_req_id]
    assert rm_q and rm_q[0]["can_review"] is False
    assert client.post(f"/api/v1/attendance/requests/{hr_req_id}/approve", headers=rm_hdr, json={}).status_code == 403
    hr_q = [x for x in client.get("/api/v1/attendance/requests", headers=s["hr"]).json() if x["id"] == hr_req_id]
    assert hr_q and hr_q[0]["can_review"] is True
    assert client.post(f"/api/v1/attendance/requests/{hr_req_id}/approve", headers=s["hr"], json={}).status_code == 200

    # 3. HR's own request still goes to the chosen person (System Admin).
    r_own = client.post("/api/v1/me/attendance/requests", headers=s["hr"],
                        json={"kind": "correction", "start_date": d1, "check_in_time": "10:00", "reason": "HR own"})
    assert r_own.status_code == 201
    assert client.post(f"/api/v1/attendance/requests/{r_own.json()['id']}/approve", headers=s["admin"], json={}).status_code == 200

    # 4. Manager only + manager's account switched off -> HR is notified and can approve (200).
    from app.services import email as email_service

    assert client.put("/api/v1/attendance/rules", headers=s["hr"], json={"request_approver": "manager_only"}).status_code == 200
    with SessionLocal() as db:
        db.get(User, rm_uid).is_active = False
        db.commit()
    email_service.OUTBOX.clear()
    r_inact = client.post("/api/v1/me/attendance/requests", headers=s["emp"],
                          json={"kind": "correction", "start_date": (mon + timedelta(days=2)).isoformat(),
                                "check_in_time": "10:00", "reason": "Mgr inactive"})
    assert r_inact.status_code == 201
    assert sorted(m["To"] for m in email_service.OUTBOX) == ["harsh@example.com", "hema@example.com"]
    assert client.post(f"/api/v1/attendance/requests/{r_inact.json()['id']}/approve", headers=s["hr"], json={}).status_code == 200
