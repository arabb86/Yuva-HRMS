"""Part C: Monthly timesheets from January 2027 (C1-C8 and plan changes 1-4)."""

from datetime import date, timedelta
from decimal import Decimal

from app.core.db import SessionLocal
from app.models import Employee, User
from app.seed import ensure_attendance_defaults
from app.services import attendance as att_svc
from app.services import dashboard as dash_svc
from app.services import email as email_service
from app.services import monthly_timesheets as mts
from app.services import payroll as pay_svc
from app.services import team as team_svc
from tests.conftest import auth, login, make_user
from tests.test_attendance import _put_day


def _setup(client):
    with SessionLocal() as db:
        ensure_attendance_defaults(db)
    hr_code, _, hr_uid = make_user(["hr_admin"], "Hema Rao", "hema@example.com")
    rm_code, _, rm_uid = make_user(["manager"], "Ravi Menon", "ravi@example.com")
    emp_code, _, emp_uid = make_user(["employee"], "Esha Nair", "esha@example.com")
    other_code, _, other_uid = make_user(["employee"], "Omar Khan", "omar@example.com")
    admin_code, _, admin_uid = make_user(["super_admin"], "Arun Sen", "arun@example.com")
    with SessionLocal() as db:
        for uid in (hr_uid, rm_uid, emp_uid, other_uid, admin_uid):
            db.get(User, uid).employee.date_of_joining = date(2024, 1, 1)
        rm_emp_id = db.get(User, rm_uid).employee_id
        db.get(Employee, db.get(User, emp_uid).employee_id).reporting_manager_id = rm_emp_id
        db.commit()
        ids = {
            "hr": str(db.get(User, hr_uid).employee_id),
            "rm": str(rm_emp_id),
            "emp": str(db.get(User, emp_uid).employee_id),
            "other": str(db.get(User, other_uid).employee_id),
        }
    tok = lambda code: auth(login(client, code)["access_token"])  # noqa: E731
    s = {k: tok(c) for k, c in (("hr", hr_code), ("rm", rm_code), ("emp", emp_code), ("other", other_code), ("admin", admin_code))}
    s["ids"] = ids
    proj = client.post("/api/v1/timesheets/setup/projects", headers=s["hr"], json={"name": "HRMS"}).json()
    cat = client.post("/api/v1/timesheets/setup/categories", headers=s["hr"], json={"name": "Engineering"}).json()
    s["proj"] = proj["id"]
    s["cat"] = cat["id"]
    return s


def test_c1_c2_c3_c4_c6_monthly_flow_snapshot_and_reopen(client, monkeypatch):
    """C1-C4, C6 + snapshot freeze on HR approval + returned status + manager 404 on non-direct-report."""
    s = _setup(client)
    next_y = max(2027, att_svc.org_today().year + 1)
    jan = date(next_y, 1, 1)
    jan_str = jan.strftime("%Y-%m")
    feb_1 = date(next_y, 2, 1)

    # First Monday in Jan, plus a holiday and a missed checkout.
    d = jan
    while d.weekday() != 0:
        d += timedelta(days=1)
    mon, tue, wed = d, d + timedelta(days=1), d + timedelta(days=2)

    client.post("/api/v1/attendance/holidays", headers=s["hr"], json={"date": wed.isoformat(), "name": "Republic Day"})
    _put_day(s["ids"]["emp"], mon, "10:00", "19:00")  # 9h office
    _put_day(s["ids"]["emp"], tue, "10:00", None)     # missed checkout

    # C2: Future dates are refused when logging activities.
    monkeypatch.setattr(att_svc, "org_today", lambda: mon)
    r_fut = client.put(
        f"/api/v1/me/timesheets/{(mon + timedelta(days=10)).isoformat()}",
        headers=s["emp"],
        json={"entries": [{"project_id": s["proj"], "category_id": s["cat"], "minutes": 60, "description": "Future"}]},
    )
    assert r_fut.status_code == 400 and r_fut.json()["code"] == "future_date"

    # C2: 6h of activities on 9h office day -> flagged (discrepancy), still submittable.
    monkeypatch.setattr(att_svc, "org_today", lambda: wed + timedelta(days=1))
    r_act = client.put(
        f"/api/v1/me/timesheets/{mon.isoformat()}",
        headers=s["emp"],
        json={"entries": [{"project_id": s["proj"], "category_id": s["cat"], "minutes": 360, "description": "Built API"}]},
    )
    assert r_act.status_code == 200

    # C1: Live view reflects attendance, holiday, and missed checkout; correction updates it.
    m = client.get(f"/api/v1/me/timesheets/monthly?month={jan_str}", headers=s["emp"]).json()
    by_d = {x["date"]: x for x in m["days"]}
    assert by_d[mon.isoformat()]["office_minutes"] == 540
    assert by_d[mon.isoformat()]["activity_minutes"] == 360
    assert by_d[mon.isoformat()]["flag"] is not None
    assert by_d[tue.isoformat()]["status"] == "missing_checkout"
    assert by_d[wed.isoformat()]["status"] == "holiday"

    # C3: Can submit from 1 Feb; deadline is 3rd working day of Feb.
    monkeypatch.setattr(att_svc, "org_today", lambda: feb_1)
    email_service.OUTBOX.clear()
    sub = client.post(f"/api/v1/me/timesheets/monthly/{jan_str}/submit", headers=s["emp"])
    assert sub.status_code == 200 and sub.json()["status"] == "submitted"
    assert [x["To"] for x in email_service.OUTBOX] == ["ravi@example.com"]
    mt_id = sub.json()["id"]

    # Locked while submitted.
    assert client.put(
        f"/api/v1/me/timesheets/{mon.isoformat()}",
        headers=s["emp"],
        json={"entries": [{"project_id": s["proj"], "category_id": s["cat"], "minutes": 480, "description": "Edit"}]},
    ).status_code == 409

    # Plan change #4: Manager sees direct report's monthly sheet, gets 404 for other employee.
    assert client.get(f"/api/v1/timesheets/monthly/employees/{s['ids']['emp']}?month={jan_str}", headers=s["rm"]).status_code == 200
    assert client.get(f"/api/v1/timesheets/monthly/employees/{s['ids']['other']}?month={jan_str}", headers=s["rm"]).status_code == 404

    # Plan change #2: Manager returns with comment (required) -> employee edits & resubmits.
    assert client.post(f"/api/v1/timesheets/monthly/{mt_id}/return", headers=s["rm"], json={}).json()["code"] == "note_required"
    ret = client.post(f"/api/v1/timesheets/monthly/{mt_id}/return", headers=s["rm"], json={"note": "Fix Tuesday"})
    assert ret.status_code == 200 and ret.json()["status"] == "returned"
    assert client.put(
        f"/api/v1/me/timesheets/{tue.isoformat()}",
        headers=s["emp"],
        json={"entries": [{"project_id": s["proj"], "category_id": s["cat"], "minutes": 480, "description": "Tuesday work"}]},
    ).status_code == 200
    assert client.post(f"/api/v1/me/timesheets/monthly/{jan_str}/submit", headers=s["emp"]).json()["status"] == "submitted"

    # C4: Two-step approval (manager -> HR).
    email_service.OUTBOX.clear()
    mgr_app = client.post(f"/api/v1/timesheets/monthly/{mt_id}/approve", headers=s["rm"], json={"note": "LGTM"})
    assert mgr_app.status_code == 200 and mgr_app.json()["status"] == "manager_approved"
    assert [x["To"] for x in email_service.OUTBOX] == ["hema@example.com"]

    email_service.OUTBOX.clear()
    hr_app = client.post(f"/api/v1/timesheets/monthly/{mt_id}/approve", headers=s["hr"], json={"note": "Final OK"})
    assert hr_app.status_code == 200 and hr_app.json()["status"] == "approved"
    assert [x["To"] for x in email_service.OUTBOX] == ["esha@example.com"]

    # Plan change #1: HR attendance correction after approval does NOT change the approved snapshot!
    with SessionLocal() as db:
        from app.models import AttendanceDay

        ad = db.query(AttendanceDay).filter(AttendanceDay.employee_id == s["ids"]["emp"], AttendanceDay.work_date == mon).one()
        ad.check_out_at = ad.check_in_at + timedelta(hours=4)
        db.commit()
    frozen = client.get(f"/api/v1/me/timesheets/monthly?month={jan_str}", headers=s["emp"]).json()
    frozen_mon = next(x for x in frozen["days"] if x["date"] == mon.isoformat())
    assert frozen_mon["office_minutes"] == 540  # snapshot preserved!

    # C6: HR reopens with reason -> employee can edit and resubmit, history shows reason.
    reopen = client.post(f"/api/v1/timesheets/monthly/{mt_id}/reopen", headers=s["hr"], json={"note": "Recheck hours"})
    assert reopen.status_code == 200 and reopen.json()["status"] == "returned"
    assert any(h["action"] == "reopened" and h["note"] == "Recheck hours" for h in reopen.json()["history"])


def test_c5_c7_c8_reminders_counters_payroll_and_reports(client, monkeypatch):
    """C5 reminders/late list, C7 switch-over + counters + payroll + lock, C8 reports."""
    s = _setup(client)
    next_y = max(2027, att_svc.org_today().year + 1)
    jan = date(next_y, 1, 1)
    jan_str = jan.strftime("%Y-%m")
    feb_1 = date(next_y, 2, 1)
    dl = pay_svc.third_working_day(feb_1, set())

    # C7: Jan 2027 daily submit is refused.
    monkeypatch.setattr(att_svc, "org_today", lambda: jan + timedelta(days=5))
    assert client.put(
        f"/api/v1/me/timesheets/{(jan + timedelta(days=4)).isoformat()}",
        headers=s["emp"],
        json={"entries": [{"project_id": s["proj"], "category_id": s["cat"], "minutes": 480, "description": "Work"}]},
    ).status_code == 200
    assert client.post(f"/api/v1/me/timesheets/{(jan + timedelta(days=4)).isoformat()}/submit", headers=s["emp"]).status_code == 400

    # C5: On deadline, send_deadline_reminders emails unsubmitted employees (idempotent).
    monkeypatch.setattr(att_svc, "org_today", lambda: dl)
    with SessionLocal() as db:
        email_service.OUTBOX.clear()
        sent = mts.send_deadline_reminders(db, dl)
        assert len(sent) >= 1
        assert mts.send_deadline_reminders(db, dl) == []

    # C5 + Plan change #3: After deadline, late_timesheets lists unsubmitted months; counters count months not days.
    monkeypatch.setattr(att_svc, "org_today", lambda: dl + timedelta(days=1))
    assert len(client.get("/api/v1/timesheets/monthly/late", headers=s["rm"]).json()) == 1
    assert len(client.get("/api/v1/timesheets/monthly/late", headers=s["hr"]).json()) >= 1
    with SessionLocal() as db:
        emp = db.get(Employee, s["ids"]["emp"])
        rm_user = db.scalar(db.query(User).filter(User.employee_id == s["ids"]["rm"]).statement)
        assert dash_svc.unsent_timesheets(db, emp).count == 1
        assert team_svc.get_summary(db, rm_user).pending_approvals == 0

    # C8: Report before Jan approval shows 0 approved minutes; after approval, shows 480.
    rep_before = client.get(f"/api/v1/timesheets/report?month={jan_str}", headers=s["hr"]).json()
    emp_rep = next(x for x in rep_before["by_person"] if x["employee"]["id"] == s["ids"]["emp"])
    assert emp_rep["approved_minutes"] == 0

    # C7: Attendance lock & payroll check item + absence deduction after Jan approval.
    client.post("/api/v1/payroll/components/template", headers=s["hr"])
    from tests.test_payroll import _approve_all_salaries, _finance_and_director
    _, dir_h = _finance_and_director(client, s["admin"])
    client.post(f"/api/v1/payroll/salaries/{s['ids']['emp']}", headers=s["hr"],
                json={"annual_ctc": 600000, "effective_from": "2024-01-01"})
    _approve_all_salaries(client, s["ids"]["emp"], dir_h)
    run = client.post(f"/api/v1/payroll/runs/{jan_str}", headers=s["hr"]).json()
    emp_line = next(x for x in run["lines"] if x["employee"]["id"] == s["ids"]["emp"])
    assert Decimal(emp_line["auto_unpaid_days"]) == Decimal("0.00")
    assert any("Monthly timesheet not approved" in e["message"] for e in emp_line["exceptions"])

    # Submit and approve Jan -> attendance locked, payroll deducts absences, report includes Jan activities.
    sub = client.post(f"/api/v1/me/timesheets/monthly/{jan_str}/submit", headers=s["emp"]).json()
    client.post(f"/api/v1/timesheets/monthly/{sub['id']}/approve", headers=s["rm"], json={})
    client.post(f"/api/v1/timesheets/monthly/{sub['id']}/approve", headers=s["hr"], json={})

    with SessionLocal() as db:
        emp = db.get(Employee, s["ids"]["emp"])
        assert att_svc.timesheet_locked(db, emp, jan + timedelta(days=4)) is True

    recalc = client.post(f"/api/v1/payroll/runs/{jan_str}/recalculate", headers=s["hr"]).json()
    emp_after = next(x for x in recalc["lines"] if x["employee"]["id"] == s["ids"]["emp"])
    assert Decimal(emp_after["auto_unpaid_days"]) > Decimal("0.00")
    assert not any("Monthly timesheet not approved" in e["message"] for e in emp_after["exceptions"])

    rep_after = client.get(f"/api/v1/timesheets/report?month={jan_str}", headers=s["hr"]).json()
    emp_rep_after = next(x for x in rep_after["by_person"] if x["employee"]["id"] == s["ids"]["emp"])
    assert emp_rep_after["approved_minutes"] == 480
    csv_res = client.get(f"/api/v1/timesheets/entries.csv?month={jan_str}", headers=s["hr"])
    assert csv_res.status_code == 200 and "Esha Nair" in csv_res.text


def test_leaver_final_month_deadline_and_hr_submit(client, monkeypatch):
    """Leaver final month is due by date_of_exit; if missed, HR can submit with a note."""
    s = _setup(client)
    next_y = max(2027, att_svc.org_today().year + 1)
    jan = date(next_y, 1, 1)
    jan_str = jan.strftime("%Y-%m")
    lwd = date(next_y, 1, 20)

    with SessionLocal() as db:
        db.get(Employee, s["ids"]["emp"]).date_of_exit = lwd
        db.get(Employee, s["ids"]["other"]).date_of_exit = lwd
        db.commit()

    # 1. On last working day: leaver can submit their own final month early; deadline == lwd.
    monkeypatch.setattr(att_svc, "org_today", lambda: lwd)
    m = client.get(f"/api/v1/me/timesheets/monthly?month={jan_str}", headers=s["emp"]).json()
    assert m["deadline"] == lwd.isoformat() and m["can_submit"] is True
    assert client.post(f"/api/v1/me/timesheets/monthly/{jan_str}/submit", headers=s["emp"]).json()["status"] == "submitted"

    # 2. After last working day: other leaver missed it -> HR submits with required note.
    monkeypatch.setattr(att_svc, "org_today", lambda: lwd + timedelta(days=1))
    assert client.post(
        f"/api/v1/timesheets/monthly/employees/{s['ids']['other']}/{jan_str}/submit",
        headers=s["hr"], json={},
    ).json()["code"] == "note_required"
    hr_sub = client.post(
        f"/api/v1/timesheets/monthly/employees/{s['ids']['other']}/{jan_str}/submit",
        headers=s["hr"], json={"note": "Employee left before submitting"},
    )
    assert hr_sub.status_code == 200 and hr_sub.json()["status"] == "submitted"
    assert any("Submitted by HR" in (h["note"] or "") for h in hr_sub.json()["history"])


def test_other_team_manager_gets_404_on_approve_return_reopen(client, monkeypatch):
    """Access fix: a manager from another team gets 404 (not 403) on approve, return, and reopen."""
    s = _setup(client)
    other_rm_code, _, other_rm_uid = make_user(["manager"], "Meera Nair", "meera@example.com")
    with SessionLocal() as db:
        db.get(User, other_rm_uid).employee.date_of_joining = date(2024, 1, 1)
        db.commit()
    other_rm = auth(login(client, other_rm_code)["access_token"])

    next_y = max(2027, att_svc.org_today().year + 1)
    jan_str = f"{next_y}-01"
    monkeypatch.setattr(att_svc, "org_today", lambda: date(next_y, 2, 1))
    mt_id = client.post(f"/api/v1/me/timesheets/monthly/{jan_str}/submit", headers=s["emp"]).json()["id"]

    # Another team's manager gets 404 on approve and return.
    assert client.post(f"/api/v1/timesheets/monthly/{mt_id}/approve", headers=other_rm, json={}).status_code == 404
    assert client.post(f"/api/v1/timesheets/monthly/{mt_id}/return", headers=other_rm, json={"note": "Nope"}).status_code == 404

    # After HR approves, another team's manager gets 404 on reopen too.
    client.post(f"/api/v1/timesheets/monthly/{mt_id}/approve", headers=s["rm"], json={})
    client.post(f"/api/v1/timesheets/monthly/{mt_id}/approve", headers=s["hr"], json={})
    assert client.post(f"/api/v1/timesheets/monthly/{mt_id}/reopen", headers=other_rm, json={"note": "Nope"}).status_code == 404
