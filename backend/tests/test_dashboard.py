"""Phase 10: the HR dashboard, and the employee's unsent timesheets."""

from datetime import date, timedelta

from app.core.db import SessionLocal
from app.models import AttendanceDay, Employee, EmploymentStatus, User
from app.seed import ensure_attendance_defaults
from app.services import attendance as att
from tests.conftest import auth, login, make_user

TODAY = att.org_today()
LAST = (TODAY.replace(day=1) - timedelta(days=1)).replace(day=1)
MONTH = LAST.strftime("%Y-%m")


def _setup(client):
    with SessionLocal() as db:
        ensure_attendance_defaults(db)
    people = {}
    for key, roles, name, email in (("hr", ["hr_admin"], "Hema Rao", "hema@example.com"),
                                    ("admin", ["super_admin"], "Arun Sen", "arun@example.com"),
                                    ("emp", ["employee"], "Esha Nair", "esha@example.com"),
                                    ("new", ["employee"], "Sam Iyer", "sam@example.com"),
                                    ("gone", ["employee"], "Omar Khan", "omar@example.com")):
        people[key] = make_user(roles, name, email)
    s = {k: auth(login(client, v[0])["access_token"]) for k, v in people.items()}
    eng = client.post("/api/v1/departments", headers=s["hr"], json={"name": "Engineering"}).json()["id"]
    with SessionLocal() as db:
        ids = {k: db.get(User, v[2]).employee_id for k, v in people.items()}
        for k in ids:
            db.get(Employee, ids[k]).date_of_joining = date(2024, 1, 1)
        db.get(Employee, ids["emp"]).department_id = eng
        db.get(Employee, ids["new"]).date_of_joining = TODAY - timedelta(days=3)
        gone = db.get(Employee, ids["gone"])
        gone.employment_status, gone.date_of_exit = EmploymentStatus.exited, LAST.replace(day=20)
        db.commit()
    s["ids"] = {k: str(v) for k, v in ids.items()}
    s["eng"] = eng
    return s


def test_who_sees_the_dashboard(client):
    s = _setup(client)
    assert client.get("/api/v1/dashboard/hr", headers=s["admin"]).status_code == 403
    assert client.get("/api/v1/dashboard/hr", headers=s["emp"]).status_code == 403
    d = client.get("/api/v1/dashboard/hr", headers=s["hr"]).json()

    p = d["people"]
    assert p["active"] == 3 and p["left"] == 1  # staff only: Arun (System Admin) isn't counted and p["joined_last_30_days"] == 1
    assert {c["label"]: c["count"] for c in p["by_department"]} == {"Engineering": 1, "No department": 2}
    assert len(p["trend"]) == 6 and p["trend"][-1]["month"] == TODAY.replace(day=1).isoformat()
    last = next(m for m in p["trend"] if m["month"] == LAST.isoformat())
    sam_in_last = TODAY - timedelta(days=3) < TODAY.replace(day=1)
    assert last["left"] == 1 and last["headcount"] == (3 if sam_in_last else 2)  # Omar has gone
    assert p["trend"][-1]["headcount"] == 3

    assert d["attendance"]["date"] == TODAY.isoformat()
    assert d["waiting"] == {"leave": 0, "timesheets": 0, "attendance": 0, "onboarding": 0, "resignations": 0}
    assert d["onboarding"]["submitted"] == 0 and d["exits"]["requested"] == 0
    assert d["training"] == {"open": 0, "overdue": 0, "completed_last_30_days": 0}
    pay = d["payroll"]
    assert pay["last_finalized"] is None and pay["trend"] == []
    assert pay["current"] == {"month": LAST.isoformat(), "status": "not_started", "people": 0, "blocking": 0, "warnings": 0}


def test_custom_role_sees_only_its_parts(client):
    s = _setup(client)
    t = s["admin"]
    client.post("/api/v1/roles", headers=t, json={"name": "CEO", "permissions": ["dashboard.hr", "employees.read"]})
    client.put(f"/api/v1/users/{_user_id(s['ids']['emp'])}/roles", headers=t, json={"roles": ["employee", "ceo"]})
    ceo = auth(login(client, _code(s["ids"]["emp"]))["access_token"])
    d = client.get("/api/v1/dashboard/hr", headers=ceo).json()
    assert d["people"]["active"] == 3
    assert d["payroll"] is None and d["attendance"] is None and d["training"] is None and d["onboarding"] is None
    assert d["waiting"] == {"leave": None, "timesheets": None, "attendance": None, "onboarding": None, "resignations": None}


def test_payroll_overview(client):
    s = _setup(client)
    h = s["hr"]
    client.post("/api/v1/payroll/components/template", headers=h)
    from tests.test_payroll import _approve_all_salaries, _complete_run, _finance_and_director
    fin_h, dir_h = _finance_and_director(client, s["admin"])
    client.post(f"/api/v1/payroll/salaries/{s['ids']['emp']}", headers=h, json={"annual_ctc": 600000, "effective_from": "2024-01-01"})
    _approve_all_salaries(client, s["ids"]["emp"], dir_h)
    client.put("/api/v1/payroll/settings", headers=h, json={"lop_basis": "working", "absent_as_unpaid": False})
    client.post(f"/api/v1/payroll/runs/{MONTH}", headers=h)
    now = client.get("/api/v1/dashboard/hr", headers=h).json()["payroll"]["current"]
    assert now["status"] == "draft" and now["people"] == 1
    _complete_run(client, MONTH, h, fin_h, dir_h)
    pay = client.get("/api/v1/dashboard/hr", headers=h).json()["payroll"]
    assert pay["current"]["status"] == "paid"
    lf = pay["last_finalized"]
    assert lf["month"] == LAST.isoformat() and lf["people"] == 1 and float(lf["gross"]) > 0
    assert float(lf["gross"]) - float(lf["deductions"]) == float(lf["net"])
    assert [m["month"] for m in pay["trend"]] == [LAST.isoformat()]


def test_unsent_timesheets(client):
    s = _setup(client)
    days = []
    d = TODAY - timedelta(days=1)
    while len(days) < 2:
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    with SessionLocal() as db:
        emp = db.get(Employee, s["ids"]["emp"])
        for day in days:
            row = AttendanceDay(employee_id=emp.id, work_date=day)
            att._snapshot(row, att.rules_on(att.shift_for(emp, att.default_shift(db)), day))
            row.check_in_at = att._at(day, att.time(10, 0))
            db.add(row)
        db.commit()
    r = client.get("/api/v1/me/timesheets-unsent", headers=s["emp"]).json()
    assert r == {"count": 2, "oldest": min(days).isoformat()}
    assert client.get("/api/v1/me/timesheets-unsent", headers=s["admin"]).status_code == 403


def _code(emp_id):
    with SessionLocal() as db:
        return db.get(Employee, emp_id).employee_code


def _user_id(emp_id):
    with SessionLocal() as db:
        return str(db.get(Employee, emp_id).user.id)


def test_system_admin_is_not_staff_unless_also_employee(client):
    """HR's lists show staff only; a System Admin given the Employee role appears like anyone else."""
    s = _setup(client)
    names = lambda: {e["full_name"] for e in client.get("/api/v1/employees", headers=s["hr"]).json()["items"]}  # noqa: E731
    assert "Arun Sen" not in names() and "Esha Nair" in names()
    assert "Arun Sen" not in {r["employee"]["full_name"] for r in client.get(f"/api/v1/attendance/report?month={MONTH}", headers=s["hr"]).json()}
    other = auth(login(client, make_user(["super_admin"], "Bina Das", "bina@example.com")[0])["access_token"])
    r = client.put(f"/api/v1/users/{_user_id(s['ids']['admin'])}/roles", headers=other, json={"roles": ["super_admin", "employee"]})
    assert r.status_code == 200
    assert "Arun Sen" in names()
    assert client.get("/api/v1/dashboard/hr", headers=s["hr"]).json()["people"]["active"] == 4
