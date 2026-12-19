"""Phase 6: HR-defined leave types, credits and carry forward, applying, approval, cancellation."""

from datetime import date, time, timedelta
from decimal import Decimal

import pytest

from app.core.db import SessionLocal
from app.models import AttendanceDay, Employee, LeaveType, User
from app.seed import ensure_attendance_defaults
from app.services import attendance as att
from app.services import email as email_service
from app.services import leave as svc
from tests.conftest import auth, login, make_user

TODAY = att.org_today()
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def _type(client, hr, **over):
    body = {"name": "Casual Leave", "code": "cl", "credit_method": "yearly", "annual_days": 12, **over}
    r = client.post("/api/v1/leave/types", headers=hr, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _setup(client, year_from_month=True):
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
    s["users"] = {k: str(v[2]) for k, v in codes.items()}
    if year_from_month:
        # Start the leave year a little before today so every date used below is in one leave year.
        client.put("/api/v1/leave/settings", headers=s["hr"], json={"year_start_month": (TODAY - timedelta(days=20)).month})
    return s


def _weekday(after: date, weekday: int) -> date:
    d = after + timedelta(days=1)
    while d.weekday() != weekday:
        d += timedelta(days=1)
    return d


def _apply(client, h, type_id, start, end=None, half=None, reason="Family function"):
    return client.post("/api/v1/me/leave/requests", headers=h, json={
        "leave_type_id": type_id, "start_date": start.isoformat(), "end_date": (end or start).isoformat(),
        "half_day": half, "reason": reason})


# ---------------------------------------------------------------- policy

def test_hr_defines_leave_types(client):
    s = _setup(client)
    assert client.get("/api/v1/me/leave", headers=s["emp"]).json()["can_apply"] is False  # nothing set up yet
    assert client.post("/api/v1/leave/types", headers=s["other"], json={"name": "X", "code": "X", "credit_method": "none"}).status_code == 403
    assert client.post("/api/v1/leave/types", headers=s["hr"], json={"name": "Casual", "code": "CL", "credit_method": "yearly"}).status_code == 422
    assert client.post("/api/v1/leave/types", headers=s["hr"], json={"name": "Earned", "code": "EL", "credit_method": "yearly",
                                                                    "annual_days": 15, "carry_forward": "capped"}).status_code == 422
    assert client.post("/api/v1/leave/types", headers=s["hr"], json={"name": "Odd", "code": "OD", "credit_method": "yearly",
                                                                    "annual_days": 1.3}).status_code == 422
    cl = _type(client, s["hr"])
    assert cl["code"] == "CL" and cl["annual_days"] == "12.00"
    dup = client.post("/api/v1/leave/types", headers=s["hr"], json={"name": "Other", "code": "CL", "credit_method": "none"})
    assert dup.json()["code"] == "leave_type_exists"
    mat = _type(client, s["hr"], name="Maternity Leave", code="ML", credit_method="none", annual_days=50)
    assert mat["annual_days"] is None
    interns = _type(client, s["hr"], name="Intern Leave", code="IL", employment_types=["intern"])
    me = client.get("/api/v1/me/leave", headers=s["emp"]).json()
    assert me["can_apply"] and {b["leave_type"]["code"]: b["available"] for b in me["balances"]} == {"CL": "12.00", "ML": "0.00"}
    assert interns["id"] not in [b["leave_type"]["id"] for b in me["balances"]]

    # Switching a type off hides it from people who never used it.
    body = {**{k: cl[k] for k in ("name", "code", "color", "credit_method", "annual_days")}, "is_active": False}
    assert client.put(f"/api/v1/leave/types/{cl['id']}", headers=s["hr"], json=body).json()["is_active"] is False
    assert [b["leave_type"]["code"] for b in client.get("/api/v1/me/leave", headers=s["solo"]).json()["balances"]] == ["ML"]
    # Credits alone don't fix the leave year: it moves and balances are credited again.
    assert client.get("/api/v1/leave/settings", headers=s["hr"]).json()["can_change_year"] is True
    r = client.put("/api/v1/leave/settings", headers=s["hr"], json={"year_start_month": 4})
    assert r.status_code == 200 and r.json()["year_start_month"] == 4
    assert client.get("/api/v1/me/leave", headers=s["emp"]).json()["year_start"].endswith("-04-01")
    # Once someone takes leave, it's fixed.
    ml = next(b for b in client.get("/api/v1/me/leave", headers=s["emp"]).json()["balances"] if b["leave_type"]["code"] == "ML")
    client.post(f"/api/v1/leave/employees/{s['ids']['emp']}/adjust", headers=s["hr"],
                json={"leave_type_id": ml["leave_type"]["id"], "days": 1, "note": "Granted"})
    assert client.put("/api/v1/leave/settings", headers=s["hr"], json={"year_start_month": 1}).json()["code"] == "year_locked"


def test_credits_prorating_and_carry_forward(client):
    s = _setup(client, year_from_month=False)  # January to December
    _type(client, s["hr"], name="Earned Leave", code="EL", annual_days=15, carry_forward="capped", carry_forward_cap=10)
    _type(client, s["hr"], name="Casual Leave", code="CL", annual_days=12)
    _type(client, s["hr"], name="Sick Leave", code="SL", credit_method="monthly", annual_days=15, carry_forward="all")
    with SessionLocal() as db:
        types = {t.code: t for t in db.query(LeaveType).all()}
        emp = db.get(Employee, s["ids"]["emp"])
        late = db.get(Employee, s["ids"]["solo"])
        late.date_of_joining = date(2025, 7, 20)  # after the 15th: credited from August
        db.flush()
        for _ in range(2):  # idempotent
            svc.ensure_credits(db, emp, date(2025, 11, 10))
            svc.ensure_credits(db, late, date(2025, 11, 10))
        db.commit()
        b = lambda e, code, y: svc.balance_for(db, e, types[code], y)  # noqa: E731
        assert b(emp, "EL", 2025).balance == Decimal("15.00")
        assert b(emp, "SL", 2025).balance == Decimal("13.75")  # Jan to Nov at 1.25
        assert b(late, "CL", 2025).balance == Decimal("5.00")  # Aug to Dec: 12 x 5/12
        assert b(late, "SL", 2025).balance == Decimal("5.00")  # Aug to Nov at 1.25

        # New year: Earned carries up to 10, Casual lapses, Sick carries all.
        svc.ensure_credits(db, emp, date(2026, 1, 5))
        svc.ensure_credits(db, emp, date(2026, 1, 5))
        db.commit()
        assert b(emp, "EL", 2026).carried == Decimal("10.00") and b(emp, "EL", 2026).balance == Decimal("25.00")
        assert b(emp, "EL", 2025).balance == Decimal("10.00")  # 5 lapsed; the 10 left is what was carried
        assert b(emp, "CL", 2026).carried == Decimal("0.00") and b(emp, "CL", 2026).balance == Decimal("12.00")
        assert b(emp, "SL", 2026).carried == Decimal("13.75")


# ---------------------------------------------------------------- applying and approving

def test_apply_count_approve_and_attendance(client):
    s = _setup(client)
    cl = _type(client, s["hr"], annual_days=10, allow_half_day=True)
    no_half = _type(client, s["hr"], name="Earned Leave", code="EL", annual_days=15, allow_half_day=False)
    mon = _weekday(TODAY + timedelta(days=6), 0)
    sun = mon + timedelta(days=6)
    client.post("/api/v1/attendance/holidays", headers=s["hr"], json={"date": (mon + timedelta(days=2)).isoformat(), "name": "Festival"})

    # Mon to Sun: Sunday is a weekly off and Wednesday a holiday, Saturday is a working day: 5 days.
    p = client.post("/api/v1/me/leave/preview", headers=s["emp"], json={"leave_type_id": cl["id"], "start_date": mon.isoformat(),
                                                                       "end_date": sun.isoformat(), "reason": "x" * 5}).json()
    assert p["days"] == "5" and p["available"] == "10.00" and p["enough"]
    email_service.OUTBOX.clear()
    r = _apply(client, s["emp"], cl["id"], mon, sun)
    assert r.status_code == 201, r.text
    req = r.json()
    assert req["status"] == "pending" and req["days"] == "5.00" and req["can_cancel"]
    assert sorted(m["To"] for m in email_service.OUTBOX) == ["harsh@example.com", "hema@example.com"]
    mine = client.get("/api/v1/me/leave", headers=s["emp"]).json()["balances"]
    assert next(b for b in mine if b["leave_type"]["code"] == "CL")["available"] == "5.00"

    assert _apply(client, s["emp"], cl["id"], sun + timedelta(days=7)).json()["code"] == "no_working_days"
    assert _apply(client, s["emp"], cl["id"], mon + timedelta(days=1)).json()["code"] == "overlaps"
    assert _apply(client, s["emp"], no_half["id"], mon + timedelta(days=8), half="first").json()["code"] == "no_half_days"
    assert _apply(client, s["emp"], cl["id"], TODAY - timedelta(days=1)).json()["code"] == "too_late"

    # Only HR decides; rejecting needs a reason.
    assert client.post(f"/api/v1/leave/requests/{req['id']}/approve", headers=s["other"], json={}).status_code == 403
    assert client.post(f"/api/v1/leave/requests/{req['id']}/approve", headers=s["emp"], json={}).status_code == 403
    assert client.post(f"/api/v1/leave/requests/{req['id']}/approve", headers=s["admin"], json={}).status_code == 404
    assert client.post(f"/api/v1/leave/requests/{req['id']}/reject", headers=s["hr2"], json={}).json()["code"] == "note_required"
    q = client.get("/api/v1/leave/requests", headers=s["hr2"]).json()
    assert [x["id"] for x in q] == [req["id"]] and q[0]["can_review"]
    email_service.OUTBOX.clear()
    r = client.post(f"/api/v1/leave/requests/{req['id']}/approve", headers=s["hr2"], json={"note": "Enjoy"})
    assert r.json()["status"] == "approved" and r.json()["reviewed_by"] == "Harsh Pal"
    assert [m["To"] for m in email_service.OUTBOX] == ["esha@example.com"] and "approved" in email_service.OUTBOX[0]["Subject"]
    bal = next(b for b in client.get("/api/v1/me/leave", headers=s["emp"]).json()["balances"] if b["leave_type"]["code"] == "CL")
    assert bal["used"] == "5.00" and bal["balance"] == "5.00" and bal["booked"] == "0.00"

    # Attendance shows the approved days as leave; the holiday and Sunday stay as they are.
    month = client.get(f"/api/v1/attendance/employees/{s['ids']['emp']}?month={mon.strftime('%Y-%m')}", headers=s["hr"]).json()
    days = {x["date"]: x for x in month["days"]}
    if mon.isoformat() in days:
        assert days[mon.isoformat()]["status"] == "on_leave" and days[mon.isoformat()]["leave"] == "Casual Leave"
    if sun.isoformat() in days:
        assert days[sun.isoformat()]["status"] != "on_leave"

    # Two different halves of one day are fine; the same half twice isn't.
    day = mon + timedelta(days=8)
    assert _apply(client, s["emp"], cl["id"], day, half="first").status_code == 201
    assert _apply(client, s["emp"], cl["id"], day, half="first").json()["code"] == "overlaps"
    r = _apply(client, s["emp"], cl["id"], day, half="second")
    assert r.status_code == 201 and r.json()["days"] == "0.50"

    # Calendar and summary for HR.
    cal = client.get(f"/api/v1/leave/calendar?month={mon.strftime('%Y-%m')}", headers=s["hr"]).json()
    esha = next(c for c in cal if c["employee"]["full_name"] == "Esha Nair")
    assert any(l["code"] == "CL" and l["status"] == "approved" for l in esha["leaves"])  # noqa: E741
    assert client.get("/api/v1/leave/summary", headers=s["hr"]).json()["pending"] == 2
    assert client.get("/api/v1/leave/calendar", headers=s["admin"]).status_code == 403


def test_approver_sees_balance_colleagues_and_days_off(client):
    s = _setup(client)
    cl = _type(client, s["hr"], annual_days=10)
    mon = _weekday(TODAY + timedelta(days=6), 0)
    sun = mon + timedelta(days=6)
    client.post("/api/v1/attendance/holidays", headers=s["hr"], json={"date": (mon + timedelta(days=2)).isoformat(), "name": "Festival"})
    # Omar is already off on Tuesday (approved); Sam asked for Thursday (waiting); nothing overlaps for the System Admin.
    omar = _apply(client, s["other"], cl["id"], mon + timedelta(days=1)).json()
    client.post(f"/api/v1/leave/requests/{omar['id']}/approve", headers=s["hr"], json={})
    _apply(client, s["solo"], cl["id"], mon + timedelta(days=3))
    _apply(client, s["solo"], cl["id"], sun + timedelta(days=8))  # a later week: not shown
    req = _apply(client, s["emp"], cl["id"], mon, sun).json()
    assert req["review_context"] is None  # the person asking doesn't get it

    q = client.get("/api/v1/leave/requests", headers=s["hr"]).json()
    ctx = next(x for x in q if x["id"] == req["id"])["review_context"]
    assert ctx["available_before"] == "10.00" and ctx["available_after"] == "5.00" and ctx["allow_negative"] is False
    assert [(o["employee"]["full_name"], o["status"]) for o in ctx["others_off"]] == [("Omar Khan", "approved"), ("Sam Iyer", "pending")]
    assert ctx["holidays"] == [{"date": (mon + timedelta(days=2)).isoformat(), "name": "Festival"}]
    assert ctx["not_counted"] == 2  # the holiday and Sunday

    # Once decided, there's nothing to weigh up.
    r = client.post(f"/api/v1/leave/requests/{req['id']}/approve", headers=s["hr"], json={}).json()
    assert r["review_context"] is None


def test_leave_types_need_no_short_code(client):
    s = _setup(client)
    body = {"credit_method": "yearly", "annual_days": 7}
    a = client.post("/api/v1/leave/types", headers=s["hr"], json={"name": "Sick leave", **body}).json()
    b = client.post("/api/v1/leave/types", headers=s["hr"], json={"name": "Special leave", **body}).json()
    assert (a["code"], b["code"]) == ("SL", "SL2")  # made from the name, kept unique; HR never types one
    # Saving again without a code keeps the one it has.
    r = client.put(f"/api/v1/leave/types/{a['id']}", headers=s["hr"], json={"name": "Sick leave", **body, "is_active": True})
    assert r.status_code == 200 and r.json()["code"] == "SL"


def test_hr_requests_go_to_the_named_person(client):
    s = _setup(client)
    cl = _type(client, s["hr"])
    start = _weekday(TODAY + timedelta(days=3), 1)
    email_service.OUTBOX.clear()
    r = _apply(client, s["solo"], cl["id"], start)
    assert sorted(m["To"] for m in email_service.OUTBOX) == ["harsh@example.com", "hema@example.com"]
    req = r.json()
    assert client.get("/api/v1/leave/requests", headers=s["admin"]).json() == []  # not HR's, so not the admin's business
    r = client.post(f"/api/v1/leave/requests/{req['id']}/approve", headers=s["hr"], json={})
    assert r.json()["status"] == "approved"

    # HR's own leave goes to the System Admin until someone else is named. Not to themselves, not to other HR.
    email_service.OUTBOX.clear()
    own = _apply(client, s["hr"], cl["id"], start).json()
    assert [m["To"] for m in email_service.OUTBOX] == ["arun@example.com"]
    assert client.post(f"/api/v1/leave/requests/{own['id']}/approve", headers=s["hr"], json={}).status_code == 403
    assert client.post(f"/api/v1/leave/requests/{own['id']}/approve", headers=s["hr2"], json={}).status_code == 403
    q = client.get("/api/v1/leave/requests", headers=s["admin"]).json()
    assert [x["id"] for x in q] == [own["id"]] and q[0]["can_review"]
    assert client.get(f"/api/v1/leave/employees/{s['ids']['hr']}", headers=s["admin"]).status_code == 200
    assert client.get(f"/api/v1/leave/employees/{s['ids']['emp']}", headers=s["admin"]).status_code == 404
    assert client.post(f"/api/v1/leave/requests/{own['id']}/reject", headers=s["admin"], json={"note": "Audit week"}).json()["status"] == "rejected"

    # The System Admin names someone else (say, the CEO); from then on they decide HR's requests.
    named = client.put("/api/v1/admin/approvals/hr-requests", headers=s["admin"], json={"user_id": s["users"]["other"]})
    assert named.status_code == 200 and named.json()["full_name"] == "Omar Khan"
    assert client.put("/api/v1/admin/approvals/hr-requests", headers=s["hr"], json={"user_id": None}).status_code == 403
    again = _apply(client, s["hr"], cl["id"], start + timedelta(days=7)).json()
    assert client.get("/api/v1/leave/requests", headers=s["admin"]).status_code == 403
    omar = auth(login(client, client.get(f"/api/v1/employees/{s['ids']['other']}", headers=s["hr"]).json()["employee_id"])["access_token"])
    assert client.post(f"/api/v1/leave/requests/{again['id']}/approve", headers=omar, json={}).json()["status"] == "approved"
    # "HR only" narrows any list to requests from HR (for an approver who also has HR access, e.g. a CEO role).
    only = client.get("/api/v1/leave/requests", headers=s["hr2"], params={"status": "approved", "hr_only": "true"}).json()
    assert [x["id"] for x in only] == [again["id"]]
    assert len(client.get("/api/v1/leave/requests", headers=s["hr2"], params={"status": "approved"}).json()) == 2
    # Their own leave goes to HR like anyone else's.
    mine = _apply(client, omar, cl["id"], start + timedelta(days=14)).json()
    assert client.post(f"/api/v1/leave/requests/{mine['id']}/approve", headers=omar, json={}).status_code == 403
    assert client.post(f"/api/v1/leave/requests/{mine['id']}/approve", headers=s["hr"], json={}).json()["status"] == "approved"


def test_cancelling_and_refunds(client):
    s = _setup(client)
    cl = _type(client, s["hr"], backdate_days=10)
    bal = lambda: next(b for b in client.get("/api/v1/me/leave", headers=s["emp"]).json()["balances"])  # noqa: E731

    # Waiting: the employee cancels freely.
    r = _apply(client, s["emp"], cl["id"], _weekday(TODAY + timedelta(days=10), 1)).json()
    assert client.post(f"/api/v1/leave/requests/{r['id']}/cancel", headers=s["emp"], json={}).json()["status"] == "cancelled"
    assert bal()["available"] == "12.00"

    # Approved and not started: the employee can no longer cancel; HR can, with a reason, and the days come back.
    r = _apply(client, s["emp"], cl["id"], _weekday(TODAY + timedelta(days=10), 2)).json()
    client.post(f"/api/v1/leave/requests/{r['id']}/approve", headers=s["hr2"], json={})
    assert bal()["balance"] == "11.00"
    mine = next(x for x in client.get("/api/v1/me/leave/requests", headers=s["emp"]).json() if x["id"] == r["id"])
    assert mine["can_cancel"] is False
    denied = client.post(f"/api/v1/leave/requests/{r['id']}/cancel", headers=s["emp"], json={})
    assert denied.status_code == 403 and denied.json()["code"] == "leave_approved"
    assert bal()["balance"] == "11.00"
    assert client.post(f"/api/v1/leave/requests/{r['id']}/cancel", headers=s["hr2"], json={}).json()["code"] == "note_required"
    assert client.post(f"/api/v1/leave/requests/{r['id']}/cancel", headers=s["hr2"],
                       json={"note": "Plans changed"}).json()["status"] == "cancelled"
    assert bal()["balance"] == "12.00"

    # Started: only HR, and only the remaining days.
    start = TODAY - timedelta(days=3)
    end = TODAY + timedelta(days=3)
    r = _apply(client, s["emp"], cl["id"], start, end).json()
    client.post(f"/api/v1/leave/requests/{r['id']}/approve", headers=s["hr2"], json={})
    used = Decimal(bal()["used"])
    assert client.post(f"/api/v1/leave/requests/{r['id']}/cancel", headers=s["emp"], json={}).json()["code"] == "leave_approved"
    assert client.post(f"/api/v1/leave/requests/{r['id']}/cancel", headers=s["hr2"], json={}).json()["code"] == "note_required"
    email_service.OUTBOX.clear()
    out = client.post(f"/api/v1/leave/requests/{r['id']}/cancel", headers=s["hr2"],
                      json={"note": "Came back early", "from_date": TODAY.isoformat()}).json()
    assert out["status"] == "approved" and out["end_date"] == (TODAY - timedelta(days=1)).isoformat()
    assert out["original_end_date"] == end.isoformat()
    with SessionLocal() as db:
        emp = db.get(Employee, s["ids"]["emp"])
        kept = svc.count_days(db, emp, db.get(LeaveType, cl["id"]), start, TODAY - timedelta(days=1), None)
    assert Decimal(bal()["used"]) == used - Decimal(r["days"]) + kept
    assert email_service.OUTBOX and "cancelled" in email_service.OUTBOX[0]["Subject"]


def test_documents_adjustments_reports(client):
    s = _setup(client)
    sl = _type(client, s["hr"], name="Sick Leave", code="SL", backdate_days=7, document_after_days=1)
    start = _weekday(TODAY + timedelta(days=2), 0)
    r = _apply(client, s["emp"], sl["id"], start, start + timedelta(days=1)).json()
    assert r["document_required"] and r["can_attach"]
    assert client.post(f"/api/v1/leave/requests/{r['id']}/approve", headers=s["hr2"], json={}).json()["code"] == "document_required"
    up = client.post(f"/api/v1/me/leave/requests/{r['id']}/document", headers=s["emp"],
                     files={"file": ("certificate.pdf", PDF, "application/pdf")})
    assert up.status_code == 200 and up.json()["document_name"] == "certificate.pdf" and not up.json()["document_required"]
    assert client.post(f"/api/v1/me/leave/requests/{r['id']}/document", headers=s["solo"],
                       files={"file": ("x.pdf", PDF, "application/pdf")}).status_code == 404
    assert client.get(f"/api/v1/leave/requests/{r['id']}/document", headers=s["hr2"]).content == PDF
    assert client.post(f"/api/v1/leave/requests/{r['id']}/approve", headers=s["hr2"], json={}).json()["status"] == "approved"

    # HR adjusts by hand, with a reason; never their own; the ledger shows who and why.
    url = f"/api/v1/leave/employees/{s['ids']['emp']}"
    assert client.post(f"{url}/adjust", headers=s["hr"], json={"leave_type_id": sl["id"], "days": 2.3, "note": "Hospital stay"}).status_code == 422
    assert client.post(f"{url}/adjust", headers=s["hr"], json={"leave_type_id": sl["id"], "days": 2, "note": "Hospital stay"}).status_code == 204
    assert client.post(f"{url}/adjust", headers=s["other"], json={"leave_type_id": sl["id"], "days": 2, "note": "x" * 5}).status_code == 403
    own = f"/api/v1/leave/employees/{s['ids']['hr']}/adjust"
    assert client.post(own, headers=s["hr"], json={"leave_type_id": sl["id"], "days": 1, "note": "Mine"}).json()["code"] == "self_change_not_allowed"
    view = client.get(url, headers=s["hr2"]).json()
    assert view["can_adjust"] is True and view["balances"][0]["adjusted"] == "2.00" and view["balances"][0]["balance"] == "12.00"
    assert any(x["kind"] == "adjustment" and x["by"] == "Hema Rao" for x in view["ledger"])
    assert client.get(f"/api/v1/leave/employees/{s['ids']['solo']}", headers=s["other"]).status_code == 404

    rows = client.get("/api/v1/leave/report", headers=s["hr"]).json()
    assert len(rows) == 5  # staff only: the System Admin isn't listed
    csv = client.get("/api/v1/leave/report.csv", headers=s["hr"])
    assert csv.text.startswith("Employee ID,Name") and "Sick Leave" in csv.text


def test_half_day_leave_plus_half_day_worked(client):
    s = _setup(client)
    cl = _type(client, s["hr"], backdate_days=10)
    d = TODAY - timedelta(days=1)
    while att.rules_on(_default_shift(), d) is None or d.weekday() == 5:
        d -= timedelta(days=1)
    r = _apply(client, s["emp"], cl["id"], d, half="first").json()
    client.post(f"/api/v1/leave/requests/{r['id']}/approve", headers=s["hr2"], json={})
    with SessionLocal() as db:
        emp = db.get(Employee, s["ids"]["emp"])
        row = AttendanceDay(employee_id=emp.id, work_date=d)
        att._snapshot(row, att.rules_on(att.shift_for(emp, att.default_shift(db)), d))
        row.check_in_at, row.check_out_at = att._at(d, time(14, 30)), att._at(d, time(19, 0))
        db.add(row)
        db.commit()
    month = client.get(f"/api/v1/attendance/employees/{s['ids']['emp']}?month={d.strftime('%Y-%m')}", headers=s["hr"]).json()
    day = next(x for x in month["days"] if x["date"] == d.isoformat())
    assert day["status"] == "present" and not day["late"] and day["leave_half"] == "first"
    assert month["summary"]["on_leave"] == 0.5


def _default_shift():
    with SessionLocal() as db:
        sh = att.default_shift(db)
        db.expunge_all()
        return sh


@pytest.fixture(autouse=True)
def _outbox():
    email_service.OUTBOX.clear()
    yield


# ---------------------------------------------------------------- 25 Nov 2026 rules

def test_monthly_credit_starts_the_month_after_joining(client):
    s = _setup(client)  # January to December
    sick = _type(client, s["hr"], name="Sick Leave", code="SL", credit_method="monthly", annual_days=18)
    with SessionLocal() as db:
        lt = db.get(LeaveType, sick["id"])
        emp = db.get(Employee, s["ids"]["solo"])
        emp.date_of_joining = date(2025, 11, 10)  # even before the 15th: nothing for November
        db.flush()
        svc.ensure_credits(db, emp, date(2025, 11, 30))
        db.commit()
        assert svc.balance_for(db, emp, lt, 2025).balance == Decimal("0.00")
        for _ in range(2):  # 1 December: 1.5, and only once
            svc.ensure_credits(db, emp, date(2025, 12, 1))
        db.commit()
        assert svc.balance_for(db, emp, lt, 2025).balance == Decimal("1.50")
        # Someone who joined on the last day of a month starts the month after, too.
        emp.date_of_joining = date(2025, 10, 31)
        db.flush()
        assert svc._next_month(emp.date_of_joining) == date(2025, 11, 1)


def test_switching_to_monthly_does_not_stack_on_a_full_yearly_credit(client):
    s = _setup(client, year_from_month=False)
    t = _type(client, s["hr"], name="Sick Leave", code="SL", credit_method="yearly", annual_days=18)
    with SessionLocal() as db:
        lt = db.get(LeaveType, t["id"])
        emp = db.get(Employee, s["ids"]["emp"])
        svc.ensure_credits(db, emp, date(2025, 3, 5))
        db.commit()
        assert svc.balance_for(db, emp, lt, 2025).balance == Decimal("18.00")
        lt.credit_method = svc.CreditMethod.monthly
        db.flush()
        svc.ensure_credits(db, emp, date(2025, 11, 10))
        db.commit()
        assert svc.balance_for(db, emp, lt, 2025).balance == Decimal("18.00")


def test_ledger_shows_monthly_credit_without_yearly_or_prorated_wording(client):
    s = _setup(client, year_from_month=False)
    sick = _type(client, s["hr"], name="Sick Leave", code="SL", credit_method="yearly", annual_days=18)
    with SessionLocal() as db:
        lt = db.get(LeaveType, sick["id"])
        emp = db.get(Employee, s["ids"]["solo"])
        emp.date_of_joining = date(2025, 11, 23)
        db.flush()
        svc.ensure_credits(db, emp, date(2025, 11, 23))  # yearly, pro-rated: the old wording in the stored note
        db.commit()
        stored = db.query(svc.LeaveLedger).filter_by(employee_id=emp.id, kind=svc.LedgerKind.credit, leave_year=2025).one()
        assert "pro-rated" in stored.note  # the stored note keeps the detail; people don't see it
        lt.credit_method = svc.CreditMethod.monthly
        db.commit()
        credit = next(x for x in svc.ledger(db, emp, 2025) if x.kind == svc.LedgerKind.credit)
        assert credit.note == "Monthly credit · " + stored.created_at.strftime("%b %Y")
        # An ordinary monthly credit reads the same way.
        svc.ensure_credits(db, db.get(Employee, s["ids"]["emp"]), date(2025, 3, 2))
        db.commit()
        notes = [x.note for x in svc.ledger(db, db.get(Employee, s["ids"]["emp"]), 2025) if x.kind == svc.LedgerKind.credit]
        assert "Monthly credit · Mar 2025" in notes
    assert not any(w in n.lower() for n in notes + [credit.note] for w in ("yearly", "pro-rated"))


def test_hr_counter_includes_requests_the_manager_has_approved(client):
    s = _setup(client)
    cl = _type(client, s["hr"], backdate_days=10)
    r = _apply(client, s["emp"], cl["id"], _weekday(TODAY + timedelta(days=5), 1)).json()
    with SessionLocal() as db:
        db.get(svc.LeaveRequest, r["id"]).status = svc.LeaveStatus.manager_approved
        db.commit()
    listed = client.get("/api/v1/leave/requests?status=pending", headers=s["hr"]).json()
    assert len(listed) == 1
    assert client.get("/api/v1/leave/summary", headers=s["hr"]).json()["pending"] == 1


def test_hr_can_cancel_an_approved_leave_after_it_ended(client):
    s = _setup(client)
    cl = _type(client, s["hr"], backdate_days=10)
    d = TODAY - timedelta(days=5)
    while att.rules_on(_default_shift(), d) is None:
        d -= timedelta(days=1)
    r = _apply(client, s["emp"], cl["id"], d).json()
    client.post(f"/api/v1/leave/requests/{r['id']}/approve", headers=s["hr2"], json={})
    bal = lambda: next(b for b in client.get("/api/v1/me/leave", headers=s["emp"]).json()["balances"])  # noqa: E731
    assert bal()["balance"] == "11.00"
    out = client.post(f"/api/v1/leave/requests/{r['id']}/cancel", headers=s["hr2"], json={"note": "Was at work"}).json()
    assert out["status"] == "cancelled" and bal()["balance"] == "12.00"


def _on_a_weekday(monkeypatch):
    """Pretend today is the latest working day, so the check-in tests don't depend on the day they run."""
    d = TODAY
    while att.rules_on(_default_shift(), d) is None:
        d -= timedelta(days=1)
    monkeypatch.setattr(att, "org_today", lambda: d)
    return d


def test_checking_in_on_a_leave_day_gives_the_day_back(client, monkeypatch):
    from tests.test_attendance import OFFICE, at  # noqa: F401  (the fixture comes from test_attendance)
    s = _setup(client)
    day = _on_a_weekday(monkeypatch)
    cl = _type(client, s["hr"], backdate_days=10)
    r = _apply(client, s["emp"], cl["id"], day).json()
    client.post(f"/api/v1/leave/requests/{r['id']}/approve", headers=s["hr2"], json={})
    bal = lambda: next(b for b in client.get("/api/v1/me/leave", headers=s["emp"]).json()["balances"])  # noqa: E731
    assert bal()["balance"] == "11.00"

    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app, base_url="http://testserver", client=(OFFICE, 50000)) as office:
        assert office.post("/api/v1/me/attendance/check-in", headers=s["emp"]).status_code == 200
        assert bal()["balance"] == "12.00"
        mine = next(x for x in client.get("/api/v1/me/leave/requests", headers=s["emp"]).json() if x["id"] == r["id"])
        assert mine["status"] == "cancelled" and mine["days"] == "0.00"
        ledger = client.get("/api/v1/me/leave/ledger", headers=s["emp"]).json()
        assert any(x["kind"] == "refund" and x["days"] == "1.00" for x in ledger)
        # The day is no longer shown as leave, and checking in twice can't refund twice.
        assert office.post("/api/v1/me/attendance/check-in", headers=s["emp"]).json()["code"] == "already_checked_in"
        assert bal()["balance"] == "12.00"


def test_check_in_gives_back_one_day_of_a_longer_leave_and_attendance_follows(client, monkeypatch):
    from tests.test_attendance import OFFICE
    s = _setup(client)
    day = _on_a_weekday(monkeypatch)
    cl = _type(client, s["hr"], backdate_days=10)
    r = _apply(client, s["emp"], cl["id"], day, day + timedelta(days=2)).json()  # a few days from today
    days = Decimal(r["days"])
    client.post(f"/api/v1/leave/requests/{r['id']}/approve", headers=s["hr2"], json={})
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app, base_url="http://testserver", client=(OFFICE, 50000)) as office:
        assert office.post("/api/v1/me/attendance/check-in", headers=s["emp"]).status_code == 200
    after = next(x for x in client.get("/api/v1/me/leave/requests", headers=s["emp"]).json() if x["id"] == r["id"])
    assert after["status"] == "approved" and Decimal(after["days"]) == days - 1
    month = client.get(f"/api/v1/attendance/employees/{s['ids']['emp']}?month={day.strftime('%Y-%m')}", headers=s["hr"]).json()
    assert next(x for x in month["days"] if x["date"] == day.isoformat())["leave"] is None


def test_half_day_leave_is_not_refunded_by_checking_in(client, monkeypatch):
    from tests.test_attendance import OFFICE
    s = _setup(client)
    day = _on_a_weekday(monkeypatch)
    cl = _type(client, s["hr"], backdate_days=10)
    r = _apply(client, s["emp"], cl["id"], day, half="first").json()
    client.post(f"/api/v1/leave/requests/{r['id']}/approve", headers=s["hr2"], json={})
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app, base_url="http://testserver", client=(OFFICE, 50000)) as office:
        assert office.post("/api/v1/me/attendance/check-in", headers=s["emp"]).status_code == 200
    bal = next(b for b in client.get("/api/v1/me/leave", headers=s["emp"]).json()["balances"])
    assert bal["balance"] == "11.50"


def test_quarterly_credit_and_new_joiners(client):
    """B1: Quarterly credit posts 1/4 on quarter starts, pro-rates new joiners by 15th, and is idempotent."""
    s = _setup(client, year_from_month=False)
    q_lt = _type(client, s["hr"], name="Quarterly Sick", credit_method="quarterly", annual_days=12, carry_forward="none")
    next_y = att.org_today().year + 1

    with SessionLocal() as db:
        from app.models import Employee, LeaveType

        emp = db.get(Employee, s["ids"]["emp"])
        lt = db.get(LeaveType, q_lt["id"])

        # 1. On 1 Jan of next_y, existing employee gets 3; second run adds nothing.
        svc.ensure_credits(db, emp, today=date(next_y, 1, 1), types=[lt])
        svc.ensure_credits(db, emp, today=date(next_y, 1, 1), types=[lt])
        db.commit()
        assert svc.balance_for(db, emp, lt, next_y).balance == Decimal("3.00")
        notes = [x.note for x in svc.ledger(db, emp, next_y)]
        assert f"Quarterly credit · Q1 {next_y}" in notes

        # 2. New joiners: 10 Feb -> 2, 20 Feb -> 1, 1 Mar -> 1, 20 Mar -> 0, then 3 on 1 Apr.
        for j_date, expected_q1, expected_apr in [
            (date(next_y, 2, 10), Decimal("2.00"), Decimal("5.00")),
            (date(next_y, 2, 20), Decimal("1.00"), Decimal("4.00")),
            (date(next_y, 3, 1), Decimal("1.00"), Decimal("4.00")),
            (date(next_y, 3, 20), Decimal("0.00"), Decimal("3.00")),
        ]:
            code, _, uid = make_user(["employee"], f"Joiner {j_date}", f"j{j_date.month}{j_date.day}@example.com")
            j_emp = db.get(User, uid).employee
            j_emp.date_of_joining = j_date
            db.commit()
            svc.ensure_credits(db, j_emp, today=date(next_y, 3, 31), types=[lt])
            db.commit()
            assert svc.balance_for(db, j_emp, lt, next_y).balance == expected_q1
            svc.ensure_credits(db, j_emp, today=date(next_y, 4, 1), types=[lt])
            db.commit()
            assert svc.balance_for(db, j_emp, lt, next_y).balance == expected_apr


def test_switch_credit_method_from_next_year(client):
    """B2: Switching credit method from next leave year keeps current year credits, lapses, and starts quarterly in new year."""
    s = _setup(client, year_from_month=False)
    cur_y = att.org_today().year
    next_y = cur_y + 1
    sl = _type(client, s["hr"], name="Sick Leave", code="SL", credit_method="monthly", annual_days=12, carry_forward="none")

    # Switch to quarterly from next leave year.
    r = client.put(f"/api/v1/leave/types/{sl['id']}", headers=s["hr"], json={
        "name": "Sick Leave", "code": "SL", "credit_method": "quarterly", "annual_days": 12,
        "carry_forward": "none", "is_active": True, "credit_method_from_next_year": True,
    })
    assert r.status_code == 200
    body = r.json()
    assert body["credit_method"] == "monthly"
    assert body["next_credit_method"] == "quarterly"
    assert body["next_credit_from_year"] == next_y

    with SessionLocal() as db:
        from app.models import Employee, LeaveType

        emp = db.get(Employee, s["ids"]["emp"])
        lt = db.get(LeaveType, sl["id"])
        # Current year still gets monthly credits (e.g., Dec).
        svc.ensure_credits(db, emp, today=date(cur_y, 12, 15), types=[lt])
        db.commit()
        assert svc.balance_for(db, emp, lt, cur_y).balance == Decimal("12.00")

        # On 1 Jan of next year: current year balance lapses, 3 days credited for Q1, no monthly credit on 1 Feb.
        svc.ensure_credits(db, emp, today=date(next_y, 1, 1), types=[lt])
        db.commit()
        assert svc.balance_for(db, emp, lt, cur_y).balance == Decimal("0.00")
        assert svc.balance_for(db, emp, lt, next_y).balance == Decimal("3.00")

        svc.ensure_credits(db, emp, today=date(next_y, 2, 1), types=[lt])
        db.commit()
        assert svc.balance_for(db, emp, lt, next_y).balance == Decimal("3.00")


def test_manager_approves_ordinary_leave_alone(client):
    """B3: Manager's approval of ordinary leave is final and deducts days immediately."""
    s = _setup(client)
    rm_code, _, rm_uid = make_user(["manager"], "Ravi Menon", "ravi@example.com")
    with SessionLocal() as db:
        rm_user = db.get(User, rm_uid)
        rm_user.employee.date_of_joining = date(2024, 1, 1)
        db.get(Employee, s["ids"]["emp"]).reporting_manager_id = rm_user.employee_id
        db.commit()
    rm_hdr = auth(login(client, rm_code)["access_token"])

    cl = _type(client, s["hr"], annual_days=12)
    day = _weekday(TODAY + timedelta(days=3), 1)
    req = _apply(client, s["emp"], cl["id"], day).json()

    res = client.post(f"/api/v1/leave/requests/{req['id']}/approve", headers=rm_hdr, json={})
    assert res.status_code == 200
    assert res.json()["status"] == "approved"
    bal = next(b for b in client.get("/api/v1/me/leave", headers=s["emp"]).json()["balances"] if b["leave_type"]["id"] == cl["id"])
    assert bal["balance"] == "11.00"


def test_leave_exception_beyond_balance_and_lwp_in_payroll(client):
    """B4: Exceptions go to manager then HR; extra days become Leave Without Pay and count as unpaid in payroll."""
    s = _setup(client, year_from_month=False)
    rm_code, _, rm_uid = make_user(["manager"], "Ravi Menon", "ravi@example.com")
    with SessionLocal() as db:
        rm_user = db.get(User, rm_uid)
        rm_user.employee.date_of_joining = date(2024, 1, 1)
        db.get(Employee, s["ids"]["emp"]).reporting_manager_id = rm_user.employee_id
        db.commit()
    rm_hdr = auth(login(client, rm_code)["access_token"])

    sl = _type(client, s["hr"], name="Sick Leave", code="SL", credit_method="yearly", annual_days=1, backdate_days=5)
    # 3 working days in last month (Mon-Wed) so payroll for last month can be tested cleanly.
    last_end = TODAY.replace(day=1) - timedelta(days=1)
    last_start = last_end.replace(day=1)
    mon = _weekday(last_start, 0)
    wed = mon + timedelta(days=2)

    # Backdated beyond limit (backdate_days=5) is still refused.
    too_old = TODAY - timedelta(days=10)
    assert _apply(client, s["emp"], sl["id"], too_old).status_code == 400

    # Ask for 3 days in future week with only 1 day available -> Needs HR approval: beyond balance.
    fut_mon = _weekday(TODAY + timedelta(days=3), 0)
    fut_wed = fut_mon + timedelta(days=2)
    req = _apply(client, s["emp"], sl["id"], fut_mon, fut_wed).json()
    assert req["exception_reason"] == "Needs HR approval: beyond balance"

    # Manager approves -> waits for HR (manager_approved).
    m_res = client.post(f"/api/v1/leave/requests/{req['id']}/approve", headers=rm_hdr, json={}).json()
    assert m_res["status"] == "manager_approved"

    # HR approves -> 1 day Sick Leave deducted (balance 0), 2 days Leave Without Pay recorded.
    h_res = client.post(f"/api/v1/leave/requests/{req['id']}/approve", headers=s["hr"], json={}).json()
    assert h_res["status"] == "approved" and Decimal(h_res["unpaid_days"]) == Decimal("2.00")
    bal = next(b for b in client.get("/api/v1/me/leave", headers=s["emp"]).json()["balances"] if b["leave_type"]["id"] == sl["id"])
    assert bal["balance"] == "0.00"

    # Verify payroll counts unpaid_days from an approved exception leave in last month.
    with SessionLocal() as db:
        from app.models import LeaveRequest, LeaveStatus
        from app.services import payroll as pay_svc

        emp = db.get(Employee, s["ids"]["emp"])
        db.add(LeaveRequest(
            employee_id=emp.id, leave_type_id=sl["id"], leave_year=last_start.year,
            start_date=mon, end_date=wed, days=Decimal("3.00"), unpaid_days=Decimal("2.00"),
            reason="Test LWP", status=LeaveStatus.approved,
        ))
        db.commit()
        inputs = pay_svc._inputs(db, emp, last_start, last_end, {"lop_basis": "calendar", "absent_as_unpaid": False}, Decimal("0"))
        assert inputs["unpaid"] == Decimal("2.00")


def test_minimum_notice_per_leave_type(client, monkeypatch):
    """B5: min_notice_days enforces advance notice per leave type."""
    s = _setup(client)
    day = _on_a_weekday(monkeypatch)  # sets att.org_today() to a Monday
    cl = _type(client, s["hr"], name="Casual Leave", code="CL", min_notice_days=1)
    sl = _type(client, s["hr"], name="Sick Leave", code="SL", min_notice_days=0)

    r_today_cl = _apply(client, s["emp"], cl["id"], day)
    assert r_today_cl.status_code == 400
    assert r_today_cl.json()["message"] == "Casual Leave must be applied at least 1 day before."

    next_wd = day + timedelta(days=1)
    if next_wd.weekday() == 6:
        next_wd += timedelta(days=1)
    assert _apply(client, s["emp"], cl["id"], next_wd).status_code == 201
    assert _apply(client, s["emp"], sl["id"], day).status_code == 201


def test_manager_can_cancel_approved_leave(client):
    """B6: Direct reporting manager can cancel approved leave with a reason; another team's manager gets 403."""
    s = _setup(client)
    rm1_code, _, rm1_uid = make_user(["manager"], "Ravi Menon", "ravi@example.com")
    rm2_code, _, rm2_uid = make_user(["manager"], "Meera Nair", "meera@example.com")
    with SessionLocal() as db:
        for uid in (rm1_uid, rm2_uid):
            db.get(User, uid).employee.date_of_joining = date(2024, 1, 1)
        db.get(Employee, s["ids"]["emp"]).reporting_manager_id = db.get(User, rm1_uid).employee_id
        db.commit()
    rm1_hdr = auth(login(client, rm1_code)["access_token"])
    rm2_hdr = auth(login(client, rm2_code)["access_token"])

    cl = _type(client, s["hr"], annual_days=12)
    day = _weekday(TODAY + timedelta(days=3), 1)
    req = _apply(client, s["emp"], cl["id"], day).json()
    assert client.post(f"/api/v1/leave/requests/{req['id']}/approve", headers=rm1_hdr, json={}).json()["status"] == "approved"

    # Another team's manager gets 403.
    assert client.post(f"/api/v1/leave/requests/{req['id']}/cancel", headers=rm2_hdr, json={"note": "Wrong team"}).status_code == 403

    # Reason is required.
    assert client.post(f"/api/v1/leave/requests/{req['id']}/cancel", headers=rm1_hdr, json={}).json()["code"] == "note_required"

    # Direct manager cancels with reason -> days refunded and employee notified.
    email_service.OUTBOX.clear()
    c_res = client.post(f"/api/v1/leave/requests/{req['id']}/cancel", headers=rm1_hdr, json={"note": "Project postponed"})
    assert c_res.status_code == 200 and c_res.json()["status"] == "cancelled"
    bal = next(b for b in client.get("/api/v1/me/leave", headers=s["emp"]).json()["balances"] if b["leave_type"]["id"] == cl["id"])
    assert bal["balance"] == "12.00"
    assert [m["To"] for m in email_service.OUTBOX] == ["esha@example.com"]


def test_cross_month_lwp_and_partial_cancel(client, monkeypatch):
    """B4 fix: LWP counts only in months containing the last unpaid days; partial cancel removes unpaid first."""
    s = _setup(client, year_from_month=False)
    next_y = TODAY.year + 1
    sl = _type(client, s["hr"], name="Sick Leave", code="SL", credit_method="yearly", annual_days=5)

    # Mon 25 Jan to Fri 5 Feb (Sat 30 Jan is working day -> 11 working days; mark Sat 30 Jan as holiday so 10 working days: 5 in Jan, 5 in Feb).
    jan_25 = date(next_y, 1, 25)
    while jan_25.weekday() != 0:
        jan_25 += timedelta(days=1)
    sat_in_between = jan_25 + timedelta(days=5)
    feb_end = jan_25 + timedelta(days=11)
    client.post("/api/v1/attendance/holidays", headers=s["hr"], json={"date": sat_in_between.isoformat(), "name": "Holiday"})

    with SessionLocal() as db:
        from app.models import LeaveRequest, LeaveStatus
        from app.services import payroll as pay_svc

        emp = db.get(Employee, s["ids"]["emp"])
        svc.ensure_credits(db, emp, today=date(next_y, 1, 1))
        db.commit()

        # 10 working days (5 in Jan, 5 in Feb), 5 paid + 5 unpaid (the last 5 days, all in Feb).
        lr = LeaveRequest(
            employee_id=emp.id, leave_type_id=sl["id"], leave_year=next_y,
            start_date=jan_25, end_date=feb_end, days=Decimal("10.00"), unpaid_days=Decimal("5.00"),
            reason="Cross-month", status=LeaveStatus.approved,
        )
        db.add(lr)
        db.commit()

        jan_start = jan_25.replace(day=1)
        jan_last = (jan_start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        feb_start = jan_last + timedelta(days=1)
        feb_last = (feb_start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)

        jan_in = pay_svc._inputs(db, emp, jan_start, jan_last, {"lop_basis": "calendar", "absent_as_unpaid": False}, Decimal("0"))
        feb_in = pay_svc._inputs(db, emp, feb_start, feb_last, {"lop_basis": "calendar", "absent_as_unpaid": False}, Decimal("0"))
        assert jan_in["unpaid"] == Decimal("0.00")
        assert feb_in["unpaid"] == Decimal("5.00")

    # Partial cancel test: 3 days total (1 paid + 2 unpaid) -> cancel last 2 days -> 2 unpaid removed, 0 paid refunded.
    day = _on_a_weekday(monkeypatch)
    # Find 3 consecutive working days starting on a Monday.
    mon = day
    while mon.weekday() != 0:
        mon += timedelta(days=1)
    sl_small = _type(client, s["hr"], name="Small Leave", code="SM", credit_method="yearly", annual_days=1)
    monkeypatch.setattr(att, "org_today", lambda: mon)
    req = _apply(client, s["emp"], sl_small["id"], mon, mon + timedelta(days=2)).json()
    client.post(f"/api/v1/leave/requests/{req['id']}/approve", headers=s["hr"], json={})
    bal_before = next(b for b in client.get("/api/v1/me/leave", headers=s["emp"]).json()["balances"] if b["leave_type"]["id"] == sl_small["id"])
    assert bal_before["balance"] == "0.00"

    # Cancel remaining 2 days (from mon + 1): removes 2 unpaid days first, balance stays 0.00.
    c_res = client.post(
        f"/api/v1/leave/requests/{req['id']}/cancel",
        headers=s["hr"],
        json={"from_date": (mon + timedelta(days=1)).isoformat(), "note": "Returned early"},
    ).json()
    assert Decimal(c_res["days"]) == Decimal("1.00")
    assert Decimal(c_res["unpaid_days"]) == Decimal("0.00")
    bal_after = next(b for b in client.get("/api/v1/me/leave", headers=s["emp"]).json()["balances"] if b["leave_type"]["id"] == sl_small["id"])
    assert bal_after["balance"] == "0.00"


def test_hr_leave_summary_excludes_manager_only_ordinary_leave(client):
    """B3 should-fix: /leave/summary for HR excludes ordinary leave waiting on an active manager."""
    s = _setup(client)
    rm_code, _, rm_uid = make_user(["manager"], "Ravi Menon", "ravi@example.com")
    with SessionLocal() as db:
        rm_user = db.get(User, rm_uid)
        rm_user.employee.date_of_joining = date(2024, 1, 1)
        db.get(Employee, s["ids"]["emp"]).reporting_manager_id = rm_user.employee_id
        db.commit()
    rm_hdr = auth(login(client, rm_code)["access_token"])

    cl = _type(client, s["hr"], annual_days=12)
    day = _weekday(TODAY + timedelta(days=3), 1)

    # 1. Ordinary leave from emp (has active manager): NOT counted in HR's summary.
    _apply(client, s["emp"], cl["id"], day)
    assert client.get("/api/v1/leave/summary", headers=s["hr"]).json()["pending"] == 0

    # 2. Ordinary leave from solo (no manager): counted in HR's summary (1).
    _apply(client, s["solo"], cl["id"], day)
    assert client.get("/api/v1/leave/summary", headers=s["hr"]).json()["pending"] == 1

    # 3. Exception leave from emp after manager approves (manager_approved): counted in HR's summary (2).
    sl = _type(client, s["hr"], name="Sick Leave", code="SL", annual_days=1)
    exc = _apply(client, s["emp"], sl["id"], day + timedelta(days=1), day + timedelta(days=3)).json()
    assert client.get("/api/v1/leave/summary", headers=s["hr"]).json()["pending"] == 1
    client.post(f"/api/v1/leave/requests/{exc['id']}/approve", headers=rm_hdr, json={})
    assert client.get("/api/v1/leave/summary", headers=s["hr"]).json()["pending"] == 2
