"""Phase 8: HR-defined salary components, CTC salaries, monthly runs and payslips."""

from datetime import date, timedelta
from decimal import Decimal as D

from app.core.db import SessionLocal
from app.models import Employee, HalfDay, LeaveRequest, LeaveStatus, LeaveType, User
from app.seed import ensure_attendance_defaults
from app.services import attendance as att
from app.services import email as email_service
from app.services.payroll_calc import Comp, calculate
from tests.conftest import auth, login, make_user

TODAY = att.org_today()
LAST = (TODAY.replace(day=1) - timedelta(days=1)).replace(day=1)  # last month
LAST_END = TODAY.replace(day=1) - timedelta(days=1)
MONTH = LAST.strftime("%Y-%m")

PT = [{"up_to": 15000, "amount": 0}, {"up_to": 20000, "amount": 150}, {"up_to": None, "amount": 200}]
COMPS = [
    Comp("1", "Basic", "BASIC", "earning", "percent_ctc", D(50), position=1),
    Comp("2", "HRA", "HRA", "earning", "percent_of", D(40), base_code="BASIC", position=2),
    Comp("3", "Special", "SPECIAL", "earning", "remainder", position=3),
    Comp("4", "Employer PF", "PF_ER", "employer", "percent_of", D(12), base_code="BASIC", base_cap=D(15000), position=4),
    Comp("5", "Employer ESI", "ESI_ER", "employer", "percent_gross", D("3.25"), gross_limit=D(21000), position=5),
    Comp("6", "PF", "PF", "deduction", "percent_of", D(12), base_code="BASIC", base_cap=D(15000), position=6),
    Comp("7", "ESI", "ESI", "deduction", "percent_gross", D("0.75"), gross_limit=D(21000), position=7),
    Comp("8", "PT", "PT", "deduction", "slab", slabs=PT, prorate=False, position=8),
    Comp("9", "TDS", "TDS", "deduction", "manual", prorate=False, position=9),
]


# ---------------------------------------------------------------- the maths

def _finance_and_director(client, admin_h):
    """Create one Finance user (payroll.read + payroll.verify) and one Director user (payroll.read + payroll.approve)."""
    fin_role = client.post("/api/v1/roles", headers=admin_h,
                           json={"name": "Finance Reviewer", "permissions": ["payroll.read", "payroll.verify"]}).json()
    dir_role = client.post("/api/v1/roles", headers=admin_h,
                           json={"name": "Director Approver", "permissions": ["payroll.read", "payroll.approve"]}).json()
    fin_code, fin_pw, _ = make_user([fin_role["code"]], name="Firoz Finance", email="finance@example.com")
    dir_code, dir_pw, _ = make_user([dir_role["code"]], name="Divya Director", email="director@example.com")
    return auth(login(client, fin_code, fin_pw)["access_token"]), auth(login(client, dir_code, dir_pw)["access_token"])


def _approve_all_salaries(client, emp_id, dir_h):
    det = client.get(f"/api/v1/payroll/salaries/{emp_id}", headers=dir_h).json()
    for sal in det["history"]:
        if sal["approval_status"] == "waiting":
            r = client.post(f"/api/v1/payroll/salaries/{emp_id}/{sal['id']}/approve", headers=dir_h)
            assert r.status_code == 200, r.text


def _complete_run(client, month: str, hr_h, fin_h, dir_h, *, transfer_date: str | None = None, ref: str = "UTR-001"):
    td = transfer_date or att.org_today().isoformat()
    r = client.post(f"/api/v1/payroll/runs/{month}/submit", headers=hr_h)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/payroll/runs/{month}/verify", headers=fin_h)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/payroll/runs/{month}/approve", headers=dir_h)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/payroll/runs/{month}/pay", headers=fin_h, json={"transfer_date": td, "bank_reference": ref})
    assert r.status_code == 200, r.text
    return r


def test_ctc_to_gross_to_net():
    r = calculate(COMPS, D(600000))  # 50,000 a month
    amounts = {x["code"]: D(x["amount"]) for x in r.lines}
    assert amounts["BASIC"] == 25000 and amounts["HRA"] == 10000 and amounts["PF_ER"] == 1800  # PF on the 15,000 ceiling
    assert r.gross == 48200 and amounts["SPECIAL"] == 13200 and r.gross + r.employer_costs == 50000
    assert amounts["ESI_ER"] == 0 and amounts["ESI"] == 0  # gross above the ESI limit
    assert amounts["PT"] == 200 and r.deductions == 2000 and r.net == 46200 and r.exceptions == []

    # Low salary: employer ESI is part of CTC, solved so that gross + employer costs = CTC exactly.
    r = calculate(COMPS, D(240000))
    assert r.gross + r.employer_costs == 20000
    amounts = {x["code"]: D(x["amount"]) for x in r.lines}
    assert amounts["ESI_ER"] == 592 and amounts["ESI"] == 137 and amounts["PT"] == 150

    # Unpaid days: prorated earnings, deductions on the actual amounts; ESI eligibility stays on the full month.
    r = calculate(COMPS, D(240000), D(28) / D(30), {"9": D(500)})
    amounts = {x["code"]: D(x["amount"]) for x in r.lines}
    assert amounts["BASIC"] == 9333 and amounts["TDS"] == 500 and amounts["ESI"] > 0
    assert r.net == r.gross - r.deductions


def test_problems_are_reported():
    over = [Comp("1", "Basic", "BASIC", "earning", "percent_ctc", D(90)), Comp("2", "HRA", "HRA", "earning", "percent_of", D(50),
            base_code="BASIC"), Comp("3", "Special", "SPECIAL", "earning", "remainder")]
    assert calculate(over, D(120000)).exceptions[0]["level"] == "block"
    missing = [Comp("1", "HRA", "HRA", "earning", "percent_of", D(40), base_code="BASIC")]
    assert "BASIC" in calculate(missing, D(120000)).exceptions[0]["message"]
    no_rest = [Comp("1", "Basic", "BASIC", "earning", "percent_ctc", D(50))]
    assert calculate(no_rest, D(120000)).exceptions[0]["level"] == "warn"
    tax = [Comp("1", "Basic", "BASIC", "earning", "percent_ctc", D(100)), Comp("2", "TDS", "TDS", "deduction", "manual")]
    assert any(e["level"] == "block" for e in calculate(tax, D(120000), D(1), {"2": D(20000)}).exceptions)


# ---------------------------------------------------------------- through the API

def _setup(client):
    with SessionLocal() as db:
        ensure_attendance_defaults(db)
    people = {}
    for key, roles, name, email in (("hr", ["hr_admin"], "Hema Rao", "hema@example.com"),
                                    ("hr2", ["hr_admin"], "Harsh Pal", "harsh@example.com"),
                                    ("admin", ["super_admin"], "Arun Sen", "arun@example.com"),
                                    ("emp", ["employee"], "Esha Nair", "esha@example.com"),
                                    ("new", ["employee"], "Sam Iyer", "sam@example.com"),
                                    ("nosal", ["employee"], "Mohan Das", "mohan@example.com")):
        people[key] = make_user(roles, name, email)
    with SessionLocal() as db:
        ids = {k: db.get(User, v[2]).employee_id for k, v in people.items()}
        for k in ids:
            db.get(Employee, ids[k]).date_of_joining = date(2024, 1, 1)
        db.get(Employee, ids["new"]).date_of_joining = LAST.replace(day=11)  # joined part-way through last month
        db.commit()
    s = {k: auth(login(client, v[0])["access_token"]) for k, v in people.items()}
    s["ids"] = {k: str(v) for k, v in ids.items()}
    return s


def _comp_ids(client, hr):
    return {c["code"]: c["id"] for c in client.get("/api/v1/payroll/components", headers=hr).json()}


def test_access_and_components(client):
    s = _setup(client)
    assert client.get("/api/v1/payroll/salaries", headers=s["admin"]).status_code == 403  # Super Admin can't see pay
    assert client.get("/api/v1/payroll/salaries", headers=s["emp"]).status_code == 403
    assert client.post(f"/api/v1/payroll/runs/{MONTH}", headers=s["hr"]).json()["code"] == "no_components"

    r = client.post("/api/v1/payroll/components/template", headers=s["hr"])
    assert r.status_code == 201 and len(r.json()) == 10
    by = {c["code"]: c for c in r.json()}
    assert by["PF"]["applies_by_default"] is False and by["HRA"]["basis"] == "40% of BASIC"
    assert client.post("/api/v1/payroll/components/template", headers=s["hr"]).json()["code"] == "not_empty"

    bad = {"name": "Conveyance", "code": "CONV", "kind": "earning", "method": "percent_of", "value": 10, "base_code": "NOPE"}
    assert client.post("/api/v1/payroll/components", headers=s["hr"], json=bad).json()["code"] == "invalid_base"
    two = {"name": "Other rest", "code": "REST2", "kind": "earning", "method": "remainder"}
    assert client.post("/api/v1/payroll/components", headers=s["hr"], json=two).json()["code"] == "one_remainder"
    assert client.post("/api/v1/payroll/components", headers=s["hr"],
                       json={"name": "X", "code": "XX", "kind": "deduction", "method": "percent_gross", "value": 150}).status_code == 422
    basic = by["BASIC"]
    rename = {k: basic[k] for k in ("name", "kind", "method", "value", "prorate", "applies_by_default")} | {"code": "BASE"}
    assert client.put(f"/api/v1/payroll/components/{basic['id']}", headers=s["hr"], json=rename).json()["code"] == "in_use"


def test_salaries_and_preview(client):
    s = _setup(client)
    client.post("/api/v1/payroll/components/template", headers=s["hr"])
    ids = _comp_ids(client, s["hr"])
    p = client.post("/api/v1/payroll/preview", headers=s["hr"], json={"annual_ctc": 600000, "overrides": {ids["PF"]: {"enabled": True},
                                                                                                         ids["PF_ER"]: {"enabled": True}}}).json()
    assert D(p["gross"]) == 48200 and D(p["net"]) == 46400  # PF on, PT still off

    url = f"/api/v1/payroll/salaries/{s['ids']['emp']}"
    body = {"annual_ctc": 600000, "effective_from": "2024-01-01", "overrides": {ids["PF"]: {"enabled": True}, ids["PF_ER"]: {"enabled": True}}}
    assert client.post(url, headers=s["emp"], json=body).status_code == 403
    r = client.post(url, headers=s["hr"], json=body)
    assert r.status_code == 201 and D(r.json()["preview"]["net"]) == 46400
    assert client.post(url, headers=s["hr"], json=body).json()["code"] == "date_taken"
    raise_ = client.post(url, headers=s["hr"], json={**body, "annual_ctc": 720000, "effective_from": (TODAY + timedelta(days=40)).isoformat(),
                                                     "note": "Annual revision"}).json()
    assert len(raise_["history"]) == 2
    _, dir_h = _finance_and_director(client, s["admin"])
    _approve_all_salaries(client, s["ids"]["emp"], dir_h)
    rows = {r["employee"]["full_name"]: r for r in client.get("/api/v1/payroll/salaries", headers=s["hr"]).json()}
    assert D(rows["Esha Nair"]["current"]["annual_ctc"]) == 600000 and D(rows["Esha Nair"]["upcoming"]["annual_ctc"]) == 720000
    assert rows["Mohan Das"]["current"] is None
    upcoming = raise_["history"][0]
    assert client.delete(f"{url}/{upcoming['id']}", headers=s["hr"]).status_code == 200

    own = f"/api/v1/payroll/salaries/{s['ids']['hr']}"
    assert client.post(own, headers=s["hr"], json=body).json()["code"] == "self_change_not_allowed"
    assert client.post(own, headers=s["hr2"], json=body).status_code == 201


def test_monthly_run_finalise_reopen_and_payslips(client):
    s = _setup(client)
    client.post("/api/v1/payroll/components/template", headers=s["hr"])
    ids = _comp_ids(client, s["hr"])
    pf_on = {ids["PF"]: {"enabled": True}, ids["PF_ER"]: {"enabled": True}}
    fin_h, dir_h = _finance_and_director(client, s["admin"])
    for who, ctc in (("emp", 600000), ("new", 360000), ("hr", 480000)):
        hr = s["hr2"] if who == "hr" else s["hr"]
        client.post(f"/api/v1/payroll/salaries/{s['ids'][who]}", headers=hr,
                    json={"annual_ctc": ctc, "effective_from": "2024-01-01" if who != "new" else LAST.replace(day=11).isoformat(),
                          "overrides": pf_on})
        _approve_all_salaries(client, s["ids"][who], dir_h)
    # Two days of unpaid leave for Esha last month.
    with SessionLocal() as db:
        lop = LeaveType(name="Loss of Pay", code="LOP", credit_method="none", is_paid=False)
        db.add(lop)
        db.flush()
        d = LAST.replace(day=4)
        while d.weekday() >= 5:
            d += timedelta(days=1)
        db.add(LeaveRequest(employee_id=s["ids"]["emp"], leave_type_id=lop.id, leave_year=d.year, start_date=d, end_date=d,
                            days=1, reason="Personal", status=LeaveStatus.approved))
        e = d + timedelta(days=7)
        db.add(LeaveRequest(employee_id=s["ids"]["emp"], leave_type_id=lop.id, leave_year=e.year, start_date=e, end_date=e,
                            half_day=HalfDay.first, days=D("0.5"), reason="Personal", status=LeaveStatus.approved))
        db.commit()

    future = (TODAY.replace(day=28) + timedelta(days=10)).strftime("%Y-%m")
    assert client.post(f"/api/v1/payroll/runs/{future}", headers=s["hr"]).json()["code"] == "future_month"
    client.put("/api/v1/payroll/settings", headers=s["hr"], json={"lop_basis": "calendar", "absent_as_unpaid": False})
    r = client.post(f"/api/v1/payroll/runs/{MONTH}", headers=s["hr"])
    assert r.status_code == 201, r.text
    run = r.json()
    assert client.post(f"/api/v1/payroll/runs/{MONTH}", headers=s["hr"]).json()["code"] == "run_exists"
    lines = {x["employee"]["full_name"]: x for x in run["lines"]}
    assert set(lines) == {"Esha Nair", "Sam Iyer", "Hema Rao"}
    assert {p["full_name"] for p in run["not_included"]} >= {"Mohan Das"}
    days = (LAST_END - LAST).days + 1
    esha = lines["Esha Nair"]
    assert D(esha["period_days"]) == days and D(esha["leave_unpaid_days"]) == D("1.5") and D(esha["paid_days"]) == days - D("1.5")
    assert D(esha["gross"]) < 48200 and D(esha["monthly_ctc"]) == 50000
    sam = lines["Sam Iyer"]
    assert D(sam["employed_days"]) == days - 10  # from the 11th
    assert lines["Hema Rao"]["can_edit"] is False  # your own line

    # HR adds a bonus for Esha and an unpaid day for Sam; their own line is refused.
    lurl = f"/api/v1/payroll/runs/{MONTH}/lines"
    r = client.put(f"{lurl}/{esha['id']}", headers=s["hr"], json={"manual": {ids["BONUS"]: 5000}, "extra_unpaid_days": 0})
    esha2 = next(x for x in r.json()["lines"] if x["employee"]["full_name"] == "Esha Nair")
    assert D(esha2["gross"]) == D(esha["gross"]) + 5000
    client.put(f"{lurl}/{sam['id']}", headers=s["hr"], json={"extra_unpaid_days": 1})
    assert client.put(f"{lurl}/{lines['Hema Rao']['id']}", headers=s["hr"], json={"extra_unpaid_days": 1}).status_code == 403

    # A blocking problem stops finalising until it's fixed or the person is on hold.
    client.put(f"{lurl}/{sam['id']}", headers=s["hr"], json={"extra_unpaid_days": 1, "manual": {ids["TDS"]: 999999}})
    with SessionLocal() as db:  # TDS only applies when switched on for the person: switch it on for everyone
        from app.models import SalaryComponent
        db.get(SalaryComponent, ids["TDS"]).applies_by_default = True
        db.commit()
    client.post(f"/api/v1/payroll/runs/{MONTH}/recalculate", headers=s["hr"])
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/submit", headers=s["hr"]).json()["code"] == "has_problems"
    client.put(f"{lurl}/{sam['id']}", headers=s["hr"], json={"extra_unpaid_days": 1, "on_hold": True})
    email_service.OUTBOX.clear()
    r = _complete_run(client, MONTH, s["hr"], fin_h, dir_h)
    assert r.status_code == 200 and r.json()["status"] == "paid" and r.json()["totals"]["on_hold"] == 1
    assert sorted(m["To"] for m in email_service.OUTBOX if m["Subject"].startswith("Your payslip")) == ["esha@example.com", "hema@example.com"]

    # Locked: no edits, no salary changes inside the month.
    assert client.put(f"{lurl}/{esha['id']}", headers=s["hr"], json={}).json()["code"] == "locked"
    assert client.post(f"/api/v1/payroll/salaries/{s['ids']['emp']}", headers=s["hr"],
                       json={"annual_ctc": 1, "effective_from": LAST.replace(day=15).isoformat()}).json()["code"] == "month_finalized"
    assert client.delete(f"/api/v1/payroll/runs/{MONTH}", headers=s["hr"]).json()["code"] == "was_finalized"

    # Payslips: only your own, frozen at release.
    slips = client.get("/api/v1/me/payslips", headers=s["emp"]).json()
    assert len(slips) == 1 and slips[0]["version"] == 1
    slip = client.get(f"/api/v1/me/payslips/{MONTH}", headers=s["emp"]).json()
    assert D(slip["monthly_ctc"]) == 50000 and slip["employee"]["full_name"] == "Esha Nair"
    assert [b["kind"] for b in slip["breakdown"]][:3] == ["earning", "earning", "earning"]
    pdf = client.get(f"/api/v1/me/payslips/{MONTH}/pdf", headers=s["emp"])
    assert pdf.content.startswith(b"%PDF") and "payslip-" in pdf.headers["content-disposition"]
    assert client.get(f"/api/v1/me/payslips/{MONTH}", headers=s["new"]).status_code == 404  # on hold: nothing released
    assert client.get(f"/api/v1/payroll/payslips/{s['ids']['emp']}/{MONTH}/pdf", headers=s["admin"]).status_code == 403

    # Reopen needs a reason and Finance/Director approval; the released payslip stays until a corrected one replaces it.
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/reopen-request", headers=s["hr"], json={}).status_code == 422
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/reopen-request", headers=s["hr"], json={"reason": "Bonus was wrong"}).status_code == 200
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/reopen-approve", headers=s["hr"], json={}).status_code == 403
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/reopen-approve", headers=fin_h, json={}).json()["status"] == "returned"
    assert client.get(f"/api/v1/me/payslips/{MONTH}", headers=s["emp"]).json()["version"] == 1
    client.put(f"{lurl}/{esha['id']}", headers=s["hr"], json={"manual": {ids["BONUS"]: 3000}})
    r = _complete_run(client, MONTH, s["hr"], fin_h, dir_h).json()
    assert r["version"] == 2 and [e["action"] for e in r["events"]] == [
        "started", "recalculated", "submitted", "verified", "approved", "paid",
        "reopen_requested", "reopened",
        "submitted", "verified", "approved", "paid",
    ]
    assert len(r["reopen_requests"]) == 1
    adj = r["reopen_requests"][0]
    assert adj["reason"] == "Bonus was wrong" and adj["status"] == "approved"
    assert [c["full_name"] for c in adj["changed_employees"]] == ["Esha Nair"]  # Hema Rao was unchanged
    slip = client.get(f"/api/v1/me/payslips/{MONTH}", headers=s["emp"]).json()
    assert slip["version"] == 2 and any(b["code"] == "BONUS" and b["amount"] == "3000" for b in slip["breakdown"])
    assert len(client.get("/api/v1/me/payslips", headers=s["emp"]).json()) == 1

    # Files for the accountant and the bank.
    reg = client.get(f"/api/v1/payroll/runs/{MONTH}/register.csv", headers=s["hr"]).text
    assert reg.startswith("Employee ID,Name") and "BASIC (earning)" in reg and "Esha Nair" in reg
    bank = client.get(f"/api/v1/payroll/runs/{MONTH}/bank.csv", headers=s["hr"]).text
    assert bank.startswith("Employee ID,Name,Bank,IFSC") and "Sam Iyer" not in bank
    runs = client.get("/api/v1/payroll/runs", headers=s["hr"]).json()
    assert runs[0]["status"] == "paid" and runs[0]["totals"]["people"] == 2


def test_late_mark_penalty_and_finalized_freeze(client):
    s = _setup(client)
    client.post("/api/v1/payroll/components/template", headers=s["hr"])
    ids = _comp_ids(client, s["hr"])
    emp_id = s["ids"]["emp"]
    client.post(f"/api/v1/payroll/salaries/{emp_id}", headers=s["hr"],
                json={"annual_ctc": 600000, "effective_from": "2024-01-01",
                      "overrides": {ids["PF"]: {"enabled": True}, ids["PF_ER"]: {"enabled": True}}})
    fin_h, dir_h = _finance_and_director(client, s["admin"])
    _approve_all_salaries(client, emp_id, dir_h)
    from tests.test_attendance import _put_day

    with SessionLocal() as db:
        ensure_attendance_defaults(db)
    # Pick 10 weekdays in LAST month: 7 counted late marks + 1 covered late mark
    weekdays = [LAST + timedelta(days=i) for i in range((LAST_END - LAST).days + 1) if (LAST + timedelta(days=i)).weekday() < 5]
    for d in weekdays[:7]:
        _put_day(emp_id, d, "10:45", "19:00")  # counted late mark
    _put_day(emp_id, weekdays[7], "10:45", "19:50")  # Late, covered -> not counted

    rep = client.get(f"/api/v1/attendance/report?month={MONTH}", headers=s["hr"]).json()
    emp_rep = next(r for r in rep if r["employee"]["id"] == str(emp_id))["summary"]
    assert emp_rep["late"] == 7 and emp_rep["late_covered"] == 1 and emp_rep["late_penalty_days"] == 1.0

    client.put("/api/v1/payroll/settings", headers=s["hr"], json={"lop_basis": "calendar", "absent_as_unpaid": False})
    run = client.post(f"/api/v1/payroll/runs/{MONTH}", headers=s["hr"]).json()
    line = next(x for x in run["lines"] if x["employee"]["id"] == str(emp_id))
    assert line["late_count"] == 7
    assert D(line["late_penalty_days"]) == D("1.00")
    assert D(line["leave_unpaid_days"]) == D("1.00")
    paid_before = D(line["paid_days"])
    net_before = D(line["net"])

    fin = _complete_run(client, MONTH, s["hr"], fin_h, dir_h).json()
    assert fin["status"] == "paid"
    slip_before = client.get(f"/api/v1/me/payslips/{MONTH}", headers=s["emp"]).json()

    # Adding 2 more counted late marks after finalisation must not change the finalised run or payslip.
    for d in weekdays[8:10]:
        _put_day(emp_id, d, "10:45", "19:00")
    run_after = client.get(f"/api/v1/payroll/runs/{MONTH}", headers=s["hr"]).json()
    line_after = next(x for x in run_after["lines"] if x["employee"]["id"] == str(emp_id))
    assert line_after["late_count"] == 7 and D(line_after["paid_days"]) == paid_before and D(line_after["net"]) == net_before
    slip_after = client.get(f"/api/v1/me/payslips/{MONTH}", headers=s["emp"]).json()
    assert slip_after["net"] == slip_before["net"]


def test_absent_unpaid_by_default_and_hr_removal(client):
    s = _setup(client)
    client.post("/api/v1/payroll/components/template", headers=s["hr"])
    ids = _comp_ids(client, s["hr"])
    pf_on = {ids["PF"]: {"enabled": True}, ids["PF_ER"]: {"enabled": True}}
    emp_id = s["ids"]["emp"]
    hr_id = s["ids"]["hr"]
    fin_h, dir_h = _finance_and_director(client, s["admin"])
    client.post(f"/api/v1/payroll/salaries/{emp_id}", headers=s["hr"],
                json={"annual_ctc": 600000, "effective_from": "2024-01-01", "overrides": pf_on})
    _approve_all_salaries(client, emp_id, dir_h)
    client.post(f"/api/v1/payroll/salaries/{hr_id}", headers=s["hr2"],
                json={"annual_ctc": 480000, "effective_from": "2024-01-01", "overrides": pf_on})
    _approve_all_salaries(client, hr_id, dir_h)

    from app.models import AuditLog
    from tests.test_attendance import _put_day

    with SessionLocal() as db:
        ensure_attendance_defaults(db)
    # Record full attendance for all working days except one weekday for Esha (1 absent day).
    workdays = [LAST + timedelta(days=i) for i in range((LAST_END - LAST).days + 1) if (LAST + timedelta(days=i)).weekday() < 6]
    for d in workdays[1:]:
        _put_day(emp_id, d, "10:00", "19:00")
    # Also ensure HR has at least 1 absent day (no AttendanceDay rows).

    # Default setting must be absent_as_unpaid=True.
    assert client.get("/api/v1/payroll/settings", headers=s["hr"]).json()["absent_as_unpaid"] is True

    run = client.post(f"/api/v1/payroll/runs/{MONTH}", headers=s["hr"]).json()
    emp_line = next(x for x in run["lines"] if x["employee"]["id"] == str(emp_id))
    hr_line = next(x for x in run["lines"] if x["employee"]["id"] == str(hr_id))
    assert D(emp_line["auto_unpaid_days"]) == D("1.00")
    assert D(emp_line["leave_unpaid_days"]) == D("1.00")
    net_reduced = D(emp_line["net"])

    # Employee without pay access is refused (403).
    rm_url = f"/api/v1/payroll/runs/{MONTH}/lines/{emp_line['id']}/remove-auto-unpaid"
    assert client.post(rm_url, headers=s["emp"], json={"reason": "Approved"}).status_code == 403

    # HR cannot remove auto-counted unpaid days on their own pay.
    self_url = f"/api/v1/payroll/runs/{MONTH}/lines/{hr_line['id']}/remove-auto-unpaid"
    assert client.post(self_url, headers=s["hr"], json={"reason": "Self exception"}).json()["code"] == "self_change_not_allowed"

    # HR removes Esha's auto-counted unpaid day with a reason -> pay restored & audit logged.
    updated = client.post(rm_url, headers=s["hr"], json={"reason": "System outage on that day"}).json()
    emp_after = next(x for x in updated["lines"] if x["employee"]["id"] == str(emp_id))
    assert D(emp_after["auto_unpaid_removed_days"]) == D("1.00")
    assert D(emp_after["leave_unpaid_days"]) == D("0.00")
    assert D(emp_after["net"]) > net_reduced
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "payroll.line.auto_unpaid_removed").count() == 1


def test_absent_days_only_after_correction_deadline(client, monkeypatch):
    """A4: Absences are deducted only after the 3rd working day of the next month."""
    from app.services import attendance as att_svc
    from app.services import payroll as pay_svc
    from tests.test_attendance import _put_day

    s = _setup(client)
    client.post("/api/v1/payroll/components/template", headers=s["hr"])
    emp_id = s["ids"]["emp"]
    fin_h, dir_h = _finance_and_director(client, s["admin"])
    client.post(f"/api/v1/payroll/salaries/{emp_id}", headers=s["hr"],
                json={"annual_ctc": 600000, "effective_from": "2024-01-01"})
    _approve_all_salaries(client, emp_id, dir_h)
    with SessionLocal() as db:
        ensure_attendance_defaults(db)
    workdays = [LAST + timedelta(days=i) for i in range((LAST_END - LAST).days + 1) if (LAST + timedelta(days=i)).weekday() < 6]
    for d in workdays[1:]:
        _put_day(emp_id, d, "10:00", "19:00")

    cur_month = (LAST.replace(day=28) + timedelta(days=4)).replace(day=1)
    deadline = pay_svc.third_working_day(cur_month, set())

    # Before the 3rd working day: absence is shown as "Absent, still correctable" and NOT deducted.
    monkeypatch.setattr(att_svc, "org_today", lambda: deadline - timedelta(days=1))
    r = client.post(f"/api/v1/payroll/runs/{MONTH}", headers=s["hr"])
    assert r.status_code == 201, r.text
    run = r.json()
    emp_line = next(x for x in run["lines"] if x["employee"]["id"] == str(emp_id))
    assert D(emp_line["auto_unpaid_days"]) == D("0.00")
    assert D(emp_line["leave_unpaid_days"]) == D("0.00")
    assert any("Absent, still correctable" in e["message"] for e in emp_line["exceptions"])

    # After the 3rd working day: recalculating deducts the absence.
    monkeypatch.setattr(att_svc, "org_today", lambda: deadline + timedelta(days=1))
    recalc = client.post(f"/api/v1/payroll/runs/{MONTH}/recalculate", headers=s["hr"]).json()
    emp_after = next(x for x in recalc["lines"] if x["employee"]["id"] == str(emp_id))
    assert D(emp_after["auto_unpaid_days"]) == D("1.00")
    assert D(emp_after["leave_unpaid_days"]) == D("1.00")
    assert not any("Absent, still correctable" in e["message"] for e in emp_after["exceptions"])


def test_a4_absent_and_b4_lwp_together_in_payroll(client, monkeypatch):
    """A4 + B4: LWP from beyond-balance leave counts immediately; absent day counts only after 3rd working day."""
    from app.services import attendance as att_svc
    from app.services import payroll as pay_svc
    from tests.test_attendance import _put_day

    s = _setup(client)
    client.post("/api/v1/payroll/components/template", headers=s["hr"])
    emp_id = s["ids"]["emp"]
    fin_h, dir_h = _finance_and_director(client, s["admin"])
    client.post(f"/api/v1/payroll/salaries/{emp_id}", headers=s["hr"],
                json={"annual_ctc": 600000, "effective_from": "2024-01-01"})
    _approve_all_salaries(client, emp_id, dir_h)

    with SessionLocal() as db:
        ensure_attendance_defaults(db)
        lt = LeaveType(name="Sick Leave", code="SL", credit_method="yearly", annual_days=1, is_paid=True)
        db.add(lt)
        db.flush()
        # 3-day approved leave in LAST (1 day SL + 2 days LWP), leaving workdays[3] absent.
        workdays = [LAST + timedelta(days=i) for i in range((LAST_END - LAST).days + 1) if (LAST + timedelta(days=i)).weekday() < 6]
        db.add(LeaveRequest(
            employee_id=emp_id, leave_type_id=lt.id, leave_year=LAST.year,
            start_date=workdays[0], end_date=workdays[2], days=D("3.00"), unpaid_days=D("2.00"),
            reason="Sick", status=LeaveStatus.approved,
        ))
        db.commit()

    # Fill attendance for all other working days except workdays[3] (which stays absent).
    for d in workdays[4:]:
        _put_day(emp_id, d, "10:00", "19:00")

    cur_month = (LAST.replace(day=28) + timedelta(days=4)).replace(day=1)
    deadline = pay_svc.third_working_day(cur_month, set())

    # Before deadline: 2 days LWP counted, 1 absent day is "Absent, still correctable" (not deducted).
    monkeypatch.setattr(att_svc, "org_today", lambda: deadline - timedelta(days=1))
    run = client.post(f"/api/v1/payroll/runs/{MONTH}", headers=s["hr"]).json()
    emp_line = next(x for x in run["lines"] if x["employee"]["id"] == str(emp_id))
    assert D(emp_line["auto_unpaid_days"]) == D("0.00")
    assert D(emp_line["leave_unpaid_days"]) == D("2.00")
    assert any("Absent, still correctable" in e["message"] for e in emp_line["exceptions"])

    # After deadline: 2 days LWP + 1 absent day = 3.00 unpaid days.
    monkeypatch.setattr(att_svc, "org_today", lambda: deadline + timedelta(days=1))
    recalc = client.post(f"/api/v1/payroll/runs/{MONTH}/recalculate", headers=s["hr"]).json()
    emp_after = next(x for x in recalc["lines"] if x["employee"]["id"] == str(emp_id))
    assert D(emp_after["auto_unpaid_days"]) == D("1.00")
    assert D(emp_after["leave_unpaid_days"]) == D("3.00")
    assert not any("Absent, still correctable" in e["message"] for e in emp_after["exceptions"])


def test_d2_payroll_workflow_returns_separation_and_emails(client):
    s = _setup(client)
    fin_h, dir_h = _finance_and_director(client, s["admin"])
    client.post("/api/v1/payroll/components/template", headers=s["hr"])
    client.post(f"/api/v1/payroll/salaries/{s['ids']['emp']}", headers=s["hr"],
                json={"annual_ctc": 600000, "effective_from": "2024-01-01"})
    _approve_all_salaries(client, s["ids"]["emp"], dir_h)

    # Also create a super-user with manage+verify+approve to test 3-person separation
    combo_role = client.post("/api/v1/roles", headers=s["admin"],
                             json={"name": "Combo", "permissions": ["payroll.read", "payroll.manage", "payroll.verify", "payroll.approve"]}).json()
    combo_code, combo_pw, _ = make_user([combo_role["code"]], name="Combo User", email="combo@example.com")
    combo_h = auth(login(client, combo_code, combo_pw)["access_token"])

    r = client.post(f"/api/v1/payroll/runs/{MONTH}", headers=s["hr"]).json()
    line_id = r["lines"][0]["id"]
    assert r["due_date"].endswith("-05")

    # Bank file and payslips are unavailable in draft
    assert client.get(f"/api/v1/payroll/runs/{MONTH}/bank.csv", headers=fin_h).status_code == 409
    assert client.get(f"/api/v1/me/payslips/{MONTH}", headers=s["emp"]).status_code == 404

    # 1. Submit (HR) -> submitted; locked; bank file still 409; payslip still 404
    email_service.OUTBOX.clear()
    sub = client.post(f"/api/v1/payroll/runs/{MONTH}/submit", headers=combo_h)
    assert sub.status_code == 200 and sub.json()["status"] == "submitted"
    assert client.put(f"/api/v1/payroll/runs/{MONTH}/lines/{line_id}", headers=s["hr"], json={}).status_code == 409
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/recalculate", headers=s["hr"]).status_code == 409
    assert client.get(f"/api/v1/payroll/runs/{MONTH}/bank.csv", headers=fin_h).status_code == 409
    assert client.get(f"/api/v1/me/payslips/{MONTH}", headers=s["emp"]).status_code == 404

    # Same person who submitted cannot verify (403)
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/verify", headers=combo_h).status_code == 403

    # Return at submitted (by Finance) -> returned; HR can edit again
    ret1 = client.post(f"/api/v1/payroll/runs/{MONTH}/return", headers=fin_h, json={"note": "Check bonus"})
    assert ret1.status_code == 200 and ret1.json()["status"] == "returned"
    assert client.put(f"/api/v1/payroll/runs/{MONTH}/lines/{line_id}", headers=s["hr"], json={"extra_unpaid_days": 0}).status_code == 200

    # Re-submit by HR, verify by Finance -> verified; payslip & bank file still unavailable
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/submit", headers=s["hr"]).status_code == 200
    ver = client.post(f"/api/v1/payroll/runs/{MONTH}/verify", headers=fin_h)
    assert ver.status_code == 200 and ver.json()["status"] == "verified"
    assert client.get(f"/api/v1/payroll/runs/{MONTH}/bank.csv", headers=fin_h).status_code == 409
    assert client.get(f"/api/v1/me/payslips/{MONTH}", headers=s["emp"]).status_code == 404

    # Finance who verified cannot approve (even if they also have payroll.approve via combo? test combo verifying then approving)
    # Return at verified (by Director) -> returned -> resubmit -> verify
    ret2 = client.post(f"/api/v1/payroll/runs/{MONTH}/return", headers=dir_h, json={"note": "Need proof"})
    assert ret2.status_code == 200 and ret2.json()["status"] == "returned"
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/submit", headers=s["hr"]).status_code == 200
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/verify", headers=combo_h).status_code == 200
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/approve", headers=combo_h).status_code == 403

    # Approve by Director -> approved; bank file now available; payslip still 404
    app = client.post(f"/api/v1/payroll/runs/{MONTH}/approve", headers=dir_h)
    assert app.status_code == 200 and app.json()["status"] == "approved"
    assert client.get(f"/api/v1/payroll/runs/{MONTH}/bank.csv", headers=fin_h).status_code == 200
    assert client.get(f"/api/v1/me/payslips/{MONTH}", headers=s["emp"]).status_code == 404

    # Return at approved -> returned -> full pass -> record payment by same Finance user who verified
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/return", headers=fin_h, json={"note": "Bank change"}).status_code == 200
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/submit", headers=s["hr"]).status_code == 200
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/verify", headers=fin_h).status_code == 200
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/approve", headers=dir_h).status_code == 200

    # Future transfer date refused
    future = (att.org_today() + timedelta(days=2)).isoformat()
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/pay", headers=fin_h,
                       json={"transfer_date": future, "bank_reference": "UTR-9"}).status_code == 400

    paid = client.post(f"/api/v1/payroll/runs/{MONTH}/pay", headers=fin_h,
                       json={"transfer_date": att.org_today().isoformat(), "bank_reference": "UTR-2027-1"})
    assert paid.status_code == 200 and paid.json()["status"] == "paid"
    assert paid.json()["bank_reference"] == "UTR-2027-1"
    assert client.get(f"/api/v1/me/payslips/{MONTH}", headers=s["emp"]).status_code == 200

    # Emails carry no pay amounts (600000 / 50000 / etc.)
    for msg in email_service.OUTBOX:
        body = msg.get("Text", "") + msg.get("Html", "") + msg.get("Subject", "")
        assert "600000" not in body and "50000" not in body and "₹" not in body


def test_d3_reopen_approval_refusal_and_adjustment_record(client):
    s = _setup(client)
    fin_h, dir_h = _finance_and_director(client, s["admin"])
    client.post("/api/v1/payroll/components/template", headers=s["hr"])
    client.post(f"/api/v1/payroll/salaries/{s['ids']['emp']}", headers=s["hr"],
                json={"annual_ctc": 600000, "effective_from": "2024-01-01"})
    _approve_all_salaries(client, s["ids"]["emp"], dir_h)

    combo_role = client.post("/api/v1/roles", headers=s["admin"],
                             json={"name": "HR+Fin", "permissions": ["payroll.read", "payroll.manage", "payroll.verify"]}).json()
    combo_code, combo_pw, _ = make_user([combo_role["code"]], name="Combo HR Fin", email="combo.hrfin@example.com")
    combo_h = auth(login(client, combo_code, combo_pw)["access_token"])

    client.post(f"/api/v1/payroll/runs/{MONTH}", headers=s["hr"])
    _complete_run(client, MONTH, s["hr"], fin_h, dir_h)

    # Combo asks to reopen -> cannot approve their own reopen request (403)
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/reopen-request", headers=combo_h,
                       json={"reason": "Wrong deduction"}).status_code == 200
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/reopen-approve", headers=combo_h, json={}).status_code == 403

    # Director refuses with a note -> run stays paid
    ref = client.post(f"/api/v1/payroll/runs/{MONTH}/reopen-refuse", headers=dir_h,
                      json={"note": "Use next month instead"})
    assert ref.status_code == 200 and ref.json()["status"] == "paid"
    assert ref.json()["reopen_requests"][0]["status"] == "refused"

    # HR asks again, Director approves -> returned, old payslip remains v1
    assert client.post(f"/api/v1/payroll/runs/{MONTH}/reopen-request", headers=s["hr"],
                       json={"reason": "Correcting bonus"}).status_code == 200
    app = client.post(f"/api/v1/payroll/runs/{MONTH}/reopen-approve", headers=dir_h, json={})
    assert app.status_code == 200 and app.json()["status"] == "returned"
    assert client.get(f"/api/v1/me/payslips/{MONTH}", headers=s["emp"]).json()["version"] == 1


def test_d4_salary_approval_and_not_paid_through_payroll(client):
    s = _setup(client)
    fin_h, dir_h = _finance_and_director(client, s["admin"])
    client.post("/api/v1/payroll/components/template", headers=s["hr"])
    emp_id = s["ids"]["emp"]

    # HR sets initial salary -> saved as waiting, ignored by run
    email_service.OUTBOX.clear()
    det = client.post(f"/api/v1/payroll/salaries/{emp_id}", headers=s["hr"],
                      json={"annual_ctc": 600000, "effective_from": "2024-01-01"}).json()
    sal_id = det["history"][0]["id"]
    assert det["history"][0]["approval_status"] == "waiting"

    # Emails carry no amounts
    for msg in email_service.OUTBOX:
        body = msg.get("Text", "") + msg.get("Html", "") + msg.get("Subject", "")
        assert "600000" not in body and "50000" not in body and "₹" not in body

    # HR cannot approve (403)
    assert client.post(f"/api/v1/payroll/salaries/{emp_id}/{sal_id}/approve", headers=s["hr"]).status_code == 403

    # Waiting salary is ignored by run
    run = client.post(f"/api/v1/payroll/runs/{MONTH}", headers=s["hr"]).json()
    assert not any(x["employee"]["id"] == str(emp_id) for x in run["lines"])

    # Director approves -> recalculating includes it
    assert client.post(f"/api/v1/payroll/salaries/{emp_id}/{sal_id}/approve", headers=dir_h).status_code == 200
    recalc = client.post(f"/api/v1/payroll/runs/{MONTH}/recalculate", headers=s["hr"]).json()
    line = next(x for x in recalc["lines"] if x["employee"]["id"] == str(emp_id))
    assert D(line["annual_ctc"]) == 600000

    # New revision waiting -> old approved salary used + "check" problem in run
    rev = client.post(f"/api/v1/payroll/salaries/{emp_id}", headers=s["hr"],
                      json={"annual_ctc": 720000, "effective_from": LAST.replace(day=1).isoformat()}).json()
    rev_id = rev["history"][0]["id"]
    recalc2 = client.post(f"/api/v1/payroll/runs/{MONTH}/recalculate", headers=s["hr"]).json()
    line2 = next(x for x in recalc2["lines"] if x["employee"]["id"] == str(emp_id))
    assert D(line2["annual_ctc"]) == 600000
    assert any(e["level"] == "warn" and "waiting for Director approval" in e["message"] for e in line2["exceptions"])

    # Director cannot approve their own salary
    with SessionLocal() as db:
        from sqlalchemy import select
        dir_emp_id = str(db.scalar(select(Employee.id).where(Employee.full_name == "Divya Director")))
    dir_sal = client.post(f"/api/v1/payroll/salaries/{dir_emp_id}", headers=s["hr"],
                          json={"annual_ctc": 1200000, "effective_from": "2024-01-01"}).json()
    assert client.post(f"/api/v1/payroll/salaries/{dir_emp_id}/{dir_sal['history'][0]['id']}/approve", headers=dir_h).status_code == 403

    # Return salary with note
    ret = client.post(f"/api/v1/payroll/salaries/{emp_id}/{rev_id}/return", headers=dir_h, json={"note": "Check effective date"})
    assert ret.status_code == 200 and ret.json()["history"][0]["approval_status"] == "returned"

    # Not paid through payroll: only HR can set it (403 for Finance/Employee), skipped by run & not_included & payslips
    assert client.put(f"/api/v1/payroll/salaries/{dir_emp_id}/not-paid", headers=fin_h, json={"not_paid_through_payroll": True}).status_code == 403
    assert client.put(f"/api/v1/payroll/salaries/{dir_emp_id}/not-paid", headers=s["emp"], json={"not_paid_through_payroll": True}).status_code == 403
    np_res = client.put(f"/api/v1/payroll/salaries/{dir_emp_id}/not-paid", headers=s["hr"], json={"not_paid_through_payroll": True})
    assert np_res.status_code == 200 and np_res.json()["not_paid_through_payroll"] is True
    recalc3 = client.post(f"/api/v1/payroll/runs/{MONTH}/recalculate", headers=s["hr"]).json()
    assert not any(x["employee"]["id"] == dir_emp_id for x in recalc3["lines"])
    assert not any(x["id"] == dir_emp_id for x in recalc3["not_included"])
    _complete_run(client, MONTH, s["hr"], fin_h, dir_h)
    assert client.get(f"/api/v1/payroll/payslips/{dir_emp_id}/{MONTH}/pdf", headers=s["hr"]).status_code == 404


def test_d5_lop_working_days_default_and_holidays(client):
    from app.models import Holiday
    from app.services import payroll as pay_svc
    from tests.test_attendance import _put_day

    s = _setup(client)
    _, dir_h = _finance_and_director(client, s["admin"])
    assert client.get("/api/v1/payroll/settings", headers=s["hr"]).json()["lop_basis"] == "working"

    client.post("/api/v1/payroll/components/template", headers=s["hr"])
    emp_id = s["ids"]["emp"]
    client.post(f"/api/v1/payroll/salaries/{emp_id}", headers=s["hr"],
                json={"annual_ctc": 624000, "effective_from": "2024-01-01"})  # 52,000/month -> 2,000/day on 26 working days
    _approve_all_salaries(client, emp_id, dir_h)

    oct_start, oct_end = date(2026, 10, 1), date(2026, 10, 31)
    with SessionLocal() as db:
        ensure_attendance_defaults(db)
        # Oct 2026 has 27 Mon-Sat days; add 1 holiday -> 26 working days
        workdays = [oct_start + timedelta(days=i) for i in range((oct_end - oct_start).days + 1) if (oct_start + timedelta(days=i)).weekday() < 6]
        while len(workdays) > 26:
            hd = workdays.pop()
            db.add(Holiday(name=f"Holiday {hd}", date=hd))
        db.commit()

    # Mark all 26 working days present (holidays and Sundays are never loss of pay).
    client.put("/api/v1/payroll/settings", headers=s["hr"], json={"lop_basis": "working", "absent_as_unpaid": False})
    for d in workdays:
        _put_day(emp_id, d, "10:00", "19:00")

    run = client.post("/api/v1/payroll/runs/2026-10", headers=s["hr"]).json()
    line = next(x for x in run["lines"] if x["employee"]["id"] == str(emp_id))
    assert D(line["period_days"]) == D(26)
    assert D(line["paid_days"]) == D(26)
    full_gross = D(line["gross"])

    # Add 1 extra unpaid day -> deducts 1/26 of prorated earnings
    upd = client.put(f"/api/v1/payroll/runs/2026-10/lines/{line['id']}", headers=s["hr"], json={"extra_unpaid_days": 1}).json()
    line2 = next(x for x in upd["lines"] if x["employee"]["id"] == str(emp_id))
    assert D(line2["paid_days"]) == D(25)
    assert abs(D(line2["gross"]) - (full_gross * D(25) / D(26))) <= D("1.00")
    assert pay_svc.calculate is not None


def test_d6_late_corrections_adjustments_and_leaver_settle_by_hand(client, monkeypatch):
    from app.models import Holiday
    from app.services import attendance as att_svc
    from tests.test_attendance import _put_day

    s = _setup(client)
    fin_h, dir_h = _finance_and_director(client, s["admin"])
    client.post("/api/v1/payroll/components/template", headers=s["hr"])
    emp_id = s["ids"]["emp"]
    # 52,000/month -> 2,000/day on 26 working days in Oct 2026
    client.post(f"/api/v1/payroll/salaries/{emp_id}", headers=s["hr"],
                json={"annual_ctc": 624000, "effective_from": "2024-01-01"})
    _approve_all_salaries(client, emp_id, dir_h)

    oct_start, oct_end = date(2026, 10, 1), date(2026, 10, 31)
    with SessionLocal() as db:
        ensure_attendance_defaults(db)
        workdays = [oct_start + timedelta(days=i) for i in range((oct_end - oct_start).days + 1) if (oct_start + timedelta(days=i)).weekday() < 6]
        while len(workdays) > 26:
            hd = workdays.pop()
            db.add(Holiday(name=f"Holiday {hd}", date=hd))
        lt = LeaveType(name="Casual Leave", code="CL", credit_method="yearly", annual_days=12, is_paid=True)
        db.add(lt)
        db.flush()
        # 1 day paid leave on workdays[1], workdays[0] left absent, rest present
        lr = LeaveRequest(
            employee_id=emp_id, leave_type_id=lt.id, leave_year=2026,
            start_date=workdays[1], end_date=workdays[1], days=D("1.00"), unpaid_days=D("0.00"),
            reason="Personal", status=LeaveStatus.approved,
        )
        db.add(lr)
        db.commit()
        leave_id = lr.id

    for d in workdays[2:]:
        _put_day(emp_id, d, "10:00", "19:00")

    # Lock & pay Oct 2026 (after 3rd working day so workdays[0] is deducted as 1 absent day)
    monkeypatch.setattr(att_svc, "org_today", lambda: date(2026, 11, 15))
    oct_run = client.post("/api/v1/payroll/runs/2026-10", headers=s["hr"]).json()
    oct_line = next(x for x in oct_run["lines"] if x["employee"]["id"] == str(emp_id))
    assert D(oct_line["paid_days"]) == D(25)
    oct_net_before = D(oct_line["net"])
    _complete_run(client, "2026-10", s["hr"], fin_h, dir_h, transfer_date="2026-11-05")

    # 1. Absent -> present after lock (HR edit on workdays[0]) -> +1 day adjustment (2,000)
    r_edit = client.put(f"/api/v1/attendance/employees/{emp_id}/days/{workdays[0].isoformat()}", headers=s["hr"],
                        json={"check_in_time": "10:00", "check_out_time": "19:00", "note": "Biometric missed"})
    assert r_edit.status_code == 204
    # Locked run unchanged
    oct_after = client.get("/api/v1/payroll/runs/2026-10", headers=s["hr"]).json()
    oct_line_after = next(x for x in oct_after["lines"] if x["employee"]["id"] == str(emp_id))
    assert D(oct_line_after["net"]) == oct_net_before

    # 2. Half-day leave/attendance test? Let's test paid leave cancelled after lock -> -1 day recovery (-2,000)
    # First start Nov 2026 run and verify +2000 adjustment appears as "Adjustment for October 2026: 1 day(s)"
    monkeypatch.setattr(att_svc, "org_today", lambda: date(2026, 12, 15))
    nov_run = client.post("/api/v1/payroll/runs/2026-11", headers=s["hr"]).json()
    assert len(nov_run["waiting_adjustments"]) == 1
    assert D(nov_run["waiting_adjustments"][0]["days"]) == D("1.00")
    assert D(nov_run["waiting_adjustments"][0]["amount"]) == D("2000.00")
    nov_line = next(x for x in nov_run["lines"] if x["employee"]["id"] == str(emp_id))
    assert any("Adjustment for October 2026: 1 day(s)" in b["name"] and b["amount"] == "2000" for b in nov_line["breakdown"])

    # Pay Nov 2026 -> settles once and only once
    _complete_run(client, "2026-11", s["hr"], fin_h, dir_h, transfer_date="2026-12-05")
    slip_nov = client.get("/api/v1/me/payslips/2026-11", headers=s["emp"]).json()
    assert any("Adjustment for October 2026: 1 day(s)" in b["name"] for b in slip_nov["breakdown"])

    # Cancelling paid leave in locked Oct 2026 (with no attendance on workdays[1]) -> -1 day recovery (-2000)
    r_cancel = client.post(f"/api/v1/leave/requests/{leave_id}/cancel", headers=s["hr"], json={"note": "Did not take leave"})
    assert r_cancel.status_code == 200

    # Dec 2026 run picks up the -2000 recovery, NOT the already-settled +2000 adjustment
    monkeypatch.setattr(att_svc, "org_today", lambda: date(2027, 1, 5))
    dec_run = client.post("/api/v1/payroll/runs/2026-12", headers=s["hr"]).json()
    assert len(dec_run["waiting_adjustments"]) == 1
    assert D(dec_run["waiting_adjustments"][0]["days"]) == D("-1.00")
    assert D(dec_run["waiting_adjustments"][0]["amount"]) == D("-2000.00")

    # Half-day correction on a locked month gives half the amount (-1,000)
    assert client.put(f"/api/v1/attendance/employees/{emp_id}/days/{workdays[2].isoformat()}", headers=s["hr"],
                      json={"check_in_time": "10:00", "check_out_time": "15:00", "note": "Left at half day"}).status_code == 204
    dec_run2 = client.post("/api/v1/payroll/runs/2026-12/recalculate", headers=s["hr"]).json()
    half_adj = next(a for a in dec_run2["waiting_adjustments"] if D(a["days"]) == D("-0.50"))
    assert D(half_adj["amount"]) == D("-1000.00")

    # Mark Esha exited and test leaver manual settlement list
    with SessionLocal() as db:
        from app.models import EmploymentStatus
        emp = db.get(Employee, emp_id)
        emp.employment_status = EmploymentStatus.exited
        emp.date_of_exit = date(2026, 11, 30)
        db.commit()
    client.delete("/api/v1/payroll/runs/2026-12", headers=s["hr"])
    hand = client.get("/api/v1/payroll/adjustments/settle-by-hand", headers=s["hr"]).json()
    assert len(hand) == 2 and all(h["employee"]["full_name"] == "Esha Nair" for h in hand)
    for h in hand:
        settled = client.post(f"/api/v1/payroll/adjustments/{h['id']}/settle-by-hand", headers=s["hr"],
                              json={"note": "Settled in F&F"}).json()
        assert settled["settled_by_hand"] is True
    assert client.get("/api/v1/payroll/adjustments/settle-by-hand", headers=s["hr"]).json() == []


def test_d6_adjustment_after_submit_not_lost_on_payment(client, monkeypatch):
    from app.models import Holiday
    from app.services import attendance as att_svc
    from tests.test_attendance import _put_day

    s = _setup(client)
    fin_h, dir_h = _finance_and_director(client, s["admin"])
    client.post("/api/v1/payroll/components/template", headers=s["hr"])
    emp_id = s["ids"]["emp"]
    client.post(f"/api/v1/payroll/salaries/{emp_id}", headers=s["hr"],
                json={"annual_ctc": 624000, "effective_from": "2024-01-01"})
    _approve_all_salaries(client, emp_id, dir_h)

    workdays = [date(2026, 10, d) for d in range(1, 32) if date(2026, 10, d).weekday() != 6]
    with SessionLocal() as db:
        ensure_attendance_defaults(db)
        while len(workdays) > 26:
            hd = workdays.pop()
            db.add(Holiday(name=f"Holiday {hd}", date=hd))
        db.commit()
    for d in workdays[2:]:
        _put_day(emp_id, d, "10:00", "19:00")

    # Pay Oct 2026 (workdays[0] and workdays[1] are absent)
    monkeypatch.setattr(att_svc, "org_today", lambda: date(2026, 11, 15))
    client.post("/api/v1/payroll/runs/2026-10", headers=s["hr"])
    _complete_run(client, "2026-10", s["hr"], fin_h, dir_h, transfer_date="2026-11-05")

    # Start Nov 2026 and send it for verification BEFORE the Oct correction
    monkeypatch.setattr(att_svc, "org_today", lambda: date(2026, 12, 15))
    client.post("/api/v1/payroll/runs/2026-11", headers=s["hr"])
    assert client.post("/api/v1/payroll/runs/2026-11/submit", headers=s["hr"]).status_code == 200

    # Correct Oct absence on workdays[0] -> +1 day adjustment (2,000) while Nov is submitted
    assert client.put(f"/api/v1/attendance/employees/{emp_id}/days/{workdays[0].isoformat()}", headers=s["hr"],
                      json={"check_in_time": "10:00", "check_out_time": "19:00", "note": "Late sync"}).status_code == 204

    # Verify, approve and pay Nov 2026 -> adjustment must NOT be settled or on Nov payslip
    assert client.post("/api/v1/payroll/runs/2026-11/verify", headers=fin_h).status_code == 200
    assert client.post("/api/v1/payroll/runs/2026-11/approve", headers=dir_h).status_code == 200
    assert client.post("/api/v1/payroll/runs/2026-11/pay", headers=fin_h,
                       json={"transfer_date": "2026-12-05", "bank_reference": "UTR-NOV"}).status_code == 200
    slip_nov = client.get("/api/v1/me/payslips/2026-11", headers=s["emp"]).json()
    assert not any("Adjustment for October 2026" in b["name"] for b in slip_nov["breakdown"])

    # Dec 2026 picks up the waiting +2,000 adjustment and pays it once
    monkeypatch.setattr(att_svc, "org_today", lambda: date(2027, 1, 5))
    dec_run = client.post("/api/v1/payroll/runs/2026-12", headers=s["hr"]).json()
    assert len(dec_run["waiting_adjustments"]) == 1
    assert D(dec_run["waiting_adjustments"][0]["amount"]) == D("2000.00")

    # A second Oct correction after Dec was calculated blocks submit until recalculated (409)
    assert client.put(f"/api/v1/attendance/employees/{emp_id}/days/{workdays[1].isoformat()}", headers=s["hr"],
                      json={"check_in_time": "10:00", "check_out_time": "19:00", "note": "Second sync"}).status_code == 204
    stale = client.post("/api/v1/payroll/runs/2026-12/submit", headers=s["hr"])
    assert stale.status_code == 409
    assert "Something changed since this run was calculated. Recalculate first." in stale.text

    # Recalculating Dec includes both adjustments and allows submit + pay once
    assert client.post("/api/v1/payroll/runs/2026-12/recalculate", headers=s["hr"]).status_code == 200
    _complete_run(client, "2026-12", s["hr"], fin_h, dir_h, transfer_date="2027-01-05")
    slip_dec = client.get("/api/v1/me/payslips/2026-12", headers=s["emp"]).json()
    adj_lines = [b for b in slip_dec["breakdown"] if "Adjustment for October 2026" in b["name"]]
    assert len(adj_lines) == 2
    assert sum(D(b["amount"]) for b in adj_lines) == D("4000.00")
