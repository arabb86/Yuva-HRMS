"""HR chooses a new hire's roles during onboarding (23 Nov 2026).

HR may give any role except the System Admin's and roles that manage users or roles, and only until
onboarding is complete; after that it's the System Admin's job. Strong powers HR gives show up on the
System Admin's Home until they've been looked at.
"""

from datetime import date, timedelta

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import AuditLog, Employee
from tests.conftest import auth, login, make_user


def _hr(client):
    code, _, _ = make_user(["hr_admin"], "Hema Rao", "hema@example.com")
    return auth(login(client, code)["access_token"])


def _admin(client):
    code, _, _ = make_user(["super_admin"], "Asha Admin", "asha@example.com")
    return auth(login(client, code)["access_token"])


def _custom_role(client, admin, name, permissions):
    r = client.post("/api/v1/roles", headers=admin, json={"name": name, "permissions": permissions})
    assert r.status_code == 201, r.text
    return r.json()["code"]


def _add(client, h, name="Neha Joshi", roles=None, skip=False):
    body = {"full_name": name, "personal_email": f"{name.split()[0].lower()}@example.com",
            "date_of_joining": (date.today() + timedelta(days=10)).isoformat(), "employment_type": "full_time",
            "mobile": "9876543210", "skip_onboarding": skip}
    if roles is not None:
        body["roles"] = roles
    return client.post("/api/v1/employees", headers=h, json=body)


def _roles_of(employee_code: str) -> list[str]:
    with SessionLocal() as db:
        emp = db.scalar(select(Employee).where(Employee.employee_code == employee_code))
        return emp.user.role_codes


def test_hr_sees_every_role_except_admin_ones(client):
    admin, hr = _admin(client), _hr(client)
    ceo = _custom_role(client, admin, "CEO", ["employees.read"])
    helpdesk = _custom_role(client, admin, "Helpdesk", ["users.write"])  # manages users: an admin role
    codes = {r["code"] for r in client.get("/api/v1/onboarding/roles", headers=hr).json()}
    assert {"employee", "manager", "hr_admin", ceo} <= codes
    assert "super_admin" not in codes and helpdesk not in codes


def test_roles_chosen_when_adding_a_new_hire(client):
    hr = _hr(client)
    # Left out: Employee, as before.
    plain = _add(client, hr, "Neha Joshi")
    assert plain.status_code == 201, plain.text
    assert _roles_of(plain.json()["employee_id"]) == ["employee"]

    mgr = _add(client, hr, "Mohan Das", roles=["manager", "employee"])
    assert mgr.status_code == 201, mgr.text
    assert _roles_of(mgr.json()["employee_id"]) == ["employee", "manager"]
    view = client.get(f"/api/v1/onboarding/{mgr.json()['id']}", headers=hr).json()
    assert {r["code"] for r in view["roles"]} == {"employee", "manager"}
    assert view["can_change_roles"] is True
    with SessionLocal() as db:
        row = db.scalar(select(AuditLog).where(AuditLog.action == "user.roles.set_by_hr",
                                               AuditLog.details["employee_id"].astext == mgr.json()["employee_id"]))
        assert row.details["before"] == [] and row.details["after"] == ["employee", "manager"]


def test_hr_cannot_give_admin_roles_or_no_role(client):
    admin, hr = _admin(client), _hr(client)
    helpdesk = _custom_role(client, admin, "Helpdesk", ["users.write"])
    for roles in (["super_admin"], ["employee", helpdesk]):
        r = _add(client, hr, "Ravi Kumar", roles=roles)
        assert r.status_code == 403, r.text
        assert r.json()["code"] == "cannot_grant_role"
    assert _add(client, hr, "Ravi Kumar", roles=[]).json()["code"] == "roles_required"
    assert _add(client, hr, "Ravi Kumar", roles=["nope"]).json()["code"] == "unknown_role"
    with SessionLocal() as db:  # nothing was created by the refused attempts
        assert db.scalar(select(Employee).where(Employee.full_name == "Ravi Kumar")) is None


def test_hr_changes_roles_only_until_onboarding_is_complete(client):
    hr = _hr(client)
    hire = _add(client, hr, "Neha Joshi").json()
    r = client.put(f"/api/v1/onboarding/{hire['id']}/roles", headers=hr, json={"roles": ["employee", "hr_admin"]})
    assert r.status_code == 200, r.text
    assert {x["code"] for x in r.json()["roles"]} == {"employee", "hr_admin"}
    assert _roles_of(hire["employee_id"]) == ["employee", "hr_admin"]
    r = client.put(f"/api/v1/onboarding/{hire['id']}/roles", headers=hr, json={"roles": ["super_admin"]})
    assert r.status_code == 403

    # Someone who already works here is complete from the start: roles are then the System Admin's job.
    staff = _add(client, hr, "Sara Khan", roles=["manager"], skip=True).json()
    assert _roles_of(staff["employee_id"]) == ["manager"]
    r = client.put(f"/api/v1/onboarding/{staff['id']}/roles", headers=hr, json={"roles": ["employee"]})
    assert r.status_code == 409 and r.json()["code"] == "onboarding_complete"
    assert client.get(f"/api/v1/onboarding/{staff['id']}", headers=hr).json()["can_change_roles"] is False


def test_employees_cannot_set_roles(client):
    hr = _hr(client)
    hire = _add(client, hr, "Neha Joshi").json()
    code, _, _ = make_user(["employee"], "Esha Emp", "esha@example.com")
    emp = auth(login(client, code)["access_token"])
    assert client.put(f"/api/v1/onboarding/{hire['id']}/roles", headers=emp, json={"roles": ["hr_admin"]}).status_code == 403
    assert client.get("/api/v1/onboarding/roles", headers=emp).status_code == 403


def test_system_admin_is_alerted_to_strong_powers_given_by_hr(client):
    admin, hr = _admin(client), _hr(client)
    _add(client, hr, "Neha Joshi")  # Employee only: nothing to look at
    _add(client, hr, "Mohan Das", roles=["manager"])  # Manager: no strong powers
    boss = _add(client, hr, "Bina Shah", roles=["employee", "hr_admin"]).json()

    grants = client.get("/api/v1/admin/access-review", headers=admin).json()["hr_grants"]
    assert [g["employee_id"] for g in grants] == [boss["employee_id"]]
    assert "HR Admin given by Hema Rao" in grants[0]["note"] and "Sees pay" in grants[0]["note"]

    r = client.post(f"/api/v1/admin/access-review/hr-grants/{grants[0]['user_id']}/reviewed", headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["hr_grants"] == []
    # HR can't clear the alert themselves.
    assert client.post(f"/api/v1/admin/access-review/hr-grants/{grants[0]['user_id']}/reviewed", headers=hr).status_code == 403

    # A later change by HR that adds a strong power brings it back.
    hire = _add(client, hr, "Ravi Kumar").json()
    client.put(f"/api/v1/onboarding/{hire['id']}/roles", headers=hr, json={"roles": ["hr_admin"]})
    grants = client.get("/api/v1/admin/access-review", headers=admin).json()["hr_grants"]
    assert [g["employee_id"] for g in grants] == [hire["employee_id"]]
    # Taken away again before anyone looked: nothing left to look at.
    client.put(f"/api/v1/onboarding/{hire['id']}/roles", headers=hr, json={"roles": ["employee"]})
    assert client.get("/api/v1/admin/access-review", headers=admin).json()["hr_grants"] == []
