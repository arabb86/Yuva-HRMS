from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import AuditLog, EmailLog, User
from app.schemas.admin import UserCreateIn
from app.services import email as email_service
from app.services import users as user_service
from tests.conftest import auth, login, make_user

NEW_EMPLOYEE = {
    "full_name": "Priya  Sharma",
    "personal_email": "Priya.Sharma@Example.com",
    "mobile": "98765 43210",
    "date_of_joining": (date.today() + timedelta(days=7)).isoformat(),
    "employment_type": "full_time",
    "roles": ["employee", "manager"],
}


def _temp_password_from(msg) -> str:
    body = msg.get_body(("plain",)).get_content()
    return body.split("Temporary password: ")[1].split("\n")[0]


def test_post_users_and_admin_resend_invite_are_refused(client):
    admin, _, _ = make_user(["super_admin"], "Admin One")
    _, _, target_id = make_user(["employee"], "Target User", active_password=False)
    admin_t = auth(login(client, admin)["access_token"])

    # System Admin cannot create users or resend invites from /admin endpoints (route removed).
    assert client.post("/api/v1/users", headers=admin_t, json=NEW_EMPLOYEE).status_code in (404, 405)
    assert client.post(f"/api/v1/users/{target_id}/resend-invite", headers=admin_t).status_code in (404, 405)

    # A custom role holding users.write also cannot create users or resend invites.
    role_res = client.post(
        "/api/v1/roles",
        headers=admin_t,
        json={"name": "Access Officer", "permissions": ["users.read", "users.write"]},
    )
    assert role_res.status_code == 201, role_res.text
    officer_code, _, officer_id = make_user(["employee"], "Officer One")
    assert client.put(f"/api/v1/users/{officer_id}/roles", headers=admin_t,
                      json={"roles": ["employee", "access_officer"]}).status_code == 200
    officer_t = auth(login(client, officer_code)["access_token"])
    assert client.post("/api/v1/users", headers=officer_t, json=NEW_EMPLOYEE).status_code in (404, 405)
    assert client.post(f"/api/v1/users/{target_id}/resend-invite", headers=officer_t).status_code in (404, 405)


def test_hr_creates_employee_with_roles_and_invite_end_to_end(client):
    admin, _, _ = make_user(["super_admin"], "Admin One")
    hr, _, _ = make_user(["hr_admin"], "HR One")
    admin_t = login(client, admin)["access_token"]
    hr_t = login(client, hr)["access_token"]

    r = client.post("/api/v1/employees", headers=auth(hr_t), json=NEW_EMPLOYEE)
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["employee_id"] == "YIS0003"
    assert created["full_name"] == "Priya Sharma"
    assert created["personal_email"] == "priya.sharma@example.com"

    # Invite went to the personal email, with Employee ID, temporary password and link.
    assert len(email_service.OUTBOX) == 1
    msg = email_service.OUTBOX[0]
    body = msg.get_body(("plain",)).get_content()
    assert msg["To"] == "priya.sharma@example.com"
    assert "YIS0003" in body and "/login" in body
    temp = _temp_password_from(msg)
    # The YUVA logo travels inside the email (no outside image to load) and the HTML points at it.
    logo = [p for p in msg.walk() if p.get_content_type() == "image/png"]
    assert len(logo) == 1 and logo[0]["Content-ID"] == "<yuva-logo>"
    assert 'src="cid:yuva-logo"' in msg.get_body(("html",)).get_content()

    with SessionLocal() as db:
        assert db.scalar(select(EmailLog.status)) == "sent"
        entries = db.scalars(select(AuditLog).where(AuditLog.action == "user.created",
                                                    AuditLog.details["employee_id"].astext == "YIS0003")).all()
    assert len(entries) == 1 and set(entries[0].details["roles"]) == {"employee", "manager"}
    assert temp not in str(entries[0].details)

    # The new hire signs in with the temporary password and must change it.
    assert login(client, "YIS0003", temp)["must_change_password"] is True

    # The audit log still shows user.created entries to the System Admin.
    listed = client.get("/api/v1/audit-logs", headers=auth(admin_t), params={"action": "user.", "actor": hr}).json()
    assert listed["total"] >= 1
    assert any(i["action"] == "user.created" and i["actor_employee_id"] == hr for i in listed["items"])


def test_employee_ids_are_sequential_and_unique_under_concurrency():
    def create(i: int) -> str:
        with SessionLocal() as db:
            user, _, _ = user_service.create_user(
                db, UserCreateIn(full_name=f"Person {i}", personal_email=f"p{i}@example.com", roles=["employee"]),
                actor=None, meta=None, send_invite=False)
            return user.username

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(create, range(20)))
    assert len(set(codes)) == 20
    assert sorted(codes) == [f"YIS{n:04d}" for n in range(1, 21)]


def test_permission_denials(client):
    hr, _, _ = make_user(["hr_admin"], "Hr Person")
    emp, _, _ = make_user(["employee"], "Plain Employee")
    admin, _, _ = make_user(["super_admin"], "Admin One")
    hr_t, emp_t, admin_t = (login(client, c)["access_token"] for c in (hr, emp, admin))

    # Only the System Admin manages user access and roles.
    for t in (hr_t, emp_t):
        assert client.get("/api/v1/users", headers=auth(t)).status_code == 403
        assert client.post("/api/v1/roles", headers=auth(t), json={"name": "CEO", "permissions": ["employees.read"]}).status_code == 403
        assert client.get("/api/v1/audit-logs", headers=auth(t)).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=auth(admin_t)).status_code == 200
    # The System Admin has nothing to do with employees or pay.
    for path in ("/api/v1/employees", "/api/v1/onboarding", "/api/v1/exits", "/api/v1/leave/calendar", "/api/v1/leave/report",
                 "/api/v1/attendance/register", "/api/v1/payroll/runs", "/api/v1/training/programs", "/api/v1/departments"):
        assert client.get(path, headers=auth(admin_t)).status_code == 403, path
    # Until someone else is named, the System Admin decides HR's own requests, and sees only those.
    for path in ("/api/v1/leave/requests", "/api/v1/timesheets", "/api/v1/attendance/requests"):
        assert client.get(path, headers=auth(admin_t)).json() == [], path
    # Payroll belongs to HR Admin alone among the built-in roles.
    with SessionLocal() as db:
        from app.models import Role
        for role in db.scalars(select(Role)).all():
            payroll = {p.code for p in role.permissions} & {"payroll.read", "payroll.manage"}
            assert payroll == ({"payroll.read", "payroll.manage"} if role.code == "hr_admin" else set())
        # Manager is a built-in role again (20 Nov 2026): team work only, no pay and no admin powers.
        manager = db.scalar(select(Role).where(Role.code == "manager"))
        assert manager is not None
        assert {p.code for p in manager.permissions} >= {"team.read", "team.approve", "team.manage"}


def test_custom_roles(client):
    admin, _, _ = make_user(["super_admin"], "Admin One")
    _, _, ceo_id = make_user(["employee"], "Chitra Rao")
    t = auth(login(client, admin)["access_token"])
    assert client.post("/api/v1/roles", headers=t, json={"name": "CEO", "permissions": []}).json()["code"] == "no_permissions"
    assert client.post("/api/v1/roles", headers=t, json={"name": "CEO", "permissions": ["nope"]}).json()["code"] == "unknown_permission"
    r = client.post("/api/v1/roles", headers=t, json={"name": " CEO ", "description": "Chief executive",
                                                      "permissions": ["employees.read", "payroll.read", "dashboard.hr"]})
    assert r.status_code == 201, r.text
    ceo = r.json()
    assert ceo["code"] == "ceo" and ceo["name"] == "CEO" and not ceo["built_in"] and ceo["user_count"] == 0
    assert client.post("/api/v1/roles", headers=t, json={"name": "ceo", "permissions": ["employees.read"]}).json()["code"] == "duplicate"
    # Built-in roles are fixed.
    assert client.put("/api/v1/roles/hr_admin", headers=t, json={"name": "HR", "permissions": ["employees.read"]}).json()["code"] == "built_in"
    assert client.delete("/api/v1/roles/employee", headers=t).json()["code"] == "built_in"
    # Give it to someone; they get exactly those permissions.
    assert client.put(f"/api/v1/users/{ceo_id}/roles", headers=t, json={"roles": ["employee", "ceo"]}).status_code == 200
    with SessionLocal() as db:
        code = db.get(User, ceo_id).username
    ct = auth(login(client, code)["access_token"])
    perms = set(client.get("/api/v1/me", headers=ct).json()["permissions"])
    assert {"employees.read", "payroll.read", "dashboard.hr", "me.leave"} <= perms and "payroll.manage" not in perms
    assert client.get("/api/v1/employees", headers=ct).status_code == 200
    # Changing the role changes what they can do.
    r = client.put("/api/v1/roles/ceo", headers=t, json={"name": "CEO", "permissions": ["employees.read"]})
    assert r.status_code == 200 and r.json()["user_count"] == 1
    ct = auth(login(client, code)["access_token"])
    assert "payroll.read" not in client.get("/api/v1/me", headers=ct).json()["permissions"]
    assert client.delete("/api/v1/roles/ceo", headers=t).json()["code"] == "in_use"
    client.put(f"/api/v1/users/{ceo_id}/roles", headers=t, json={"roles": ["employee"]})
    assert client.delete("/api/v1/roles/ceo", headers=t).status_code == 204
    # Nobody gives themselves a role.
    with SessionLocal() as db:
        admin_id = db.scalar(select(User.id).where(User.username == admin))
    assert client.put(f"/api/v1/users/{admin_id}/roles", headers=t, json={"roles": ["super_admin", "hr_admin"]}).status_code == 403


def test_audit_log_hides_pay_from_the_system_admin(client):
    from app.services import audit

    admin, _, _ = make_user(["super_admin"], "Admin One")
    with SessionLocal() as db:
        audit.record(db, "payroll.salary.set", actor_id=None, details={"employee_id": "YIS0009", "annual_ctc": "600000"})
        db.commit()
    t = auth(login(client, admin)["access_token"])
    items = client.get("/api/v1/audit-logs", headers=t, params={"action": "payroll."}).json()["items"]
    assert items[0]["details"] == {"employee_id": "YIS0009", "amounts": "hidden"}


def test_admin_cannot_change_own_account(client):
    admin, _, admin_id = make_user(["super_admin"], "Admin One")
    t = login(client, admin)["access_token"]
    r = client.put(f"/api/v1/users/{admin_id}/roles", headers=auth(t), json={"roles": ["employee"]})
    assert r.status_code == 403 and r.json()["code"] == "self_change_not_allowed"
    assert client.post(f"/api/v1/users/{admin_id}/deactivate", headers=auth(t)).status_code == 403


def test_role_change_takes_effect_immediately(client):
    admin, _, _ = make_user(["super_admin"], "Admin One")
    hr, _, hr_id = make_user(["hr_admin"], "Hr Person")
    admin_t, hr_t = login(client, admin)["access_token"], login(client, hr)["access_token"]
    r = client.put(f"/api/v1/users/{hr_id}/roles", headers=auth(admin_t), json={"roles": ["employee"]})
    assert r.status_code == 200 and r.json()["roles"] == ["employee"]
    assert client.get("/api/v1/audit-logs", headers=auth(hr_t)).status_code == 401  # old token is void
    new_t = login(client, hr)["access_token"]
    assert client.get("/api/v1/audit-logs", headers=auth(new_t)).status_code == 403
    with SessionLocal() as db:
        entry = db.scalar(select(AuditLog).where(AuditLog.action == "user.roles.changed"))
    assert entry.details["before"] == ["hr_admin"] and entry.details["after"] == ["employee"]


def test_only_system_admin_can_grant_system_admin(db):
    hr, _, hr_id = make_user(["hr_admin"], "Hr Person")
    _, _, target_id = make_user(["employee"], "Someone Else")
    actor = user_service.get_user(db, hr_id)
    target = user_service.get_user(db, target_id)
    try:
        user_service.set_roles(db, target, ["super_admin"], actor, meta=None)
        raise AssertionError("expected refusal")
    except Exception as exc:  # AppError
        assert getattr(exc, "code", None) == "cannot_grant_role"


def test_duplicate_personal_email_is_refused(client):
    hr, _, _ = make_user(["hr_admin"], "HR One")
    t = login(client, hr)["access_token"]
    assert client.post("/api/v1/employees", headers=auth(t), json=NEW_EMPLOYEE).status_code == 201
    again = client.post("/api/v1/employees", headers=auth(t), json={**NEW_EMPLOYEE, "personal_email": "PRIYA.sharma@example.com"})
    assert again.status_code == 409 and "personal_email" in again.json()["details"]


def test_validation_errors_have_field_details(client):
    hr, _, _ = make_user(["hr_admin"], "HR One")
    t = login(client, hr)["access_token"]
    r = client.post("/api/v1/employees", headers=auth(t),
                    json={"full_name": "A", "personal_email": "not-an-email", "mobile": "12ab"})
    assert r.status_code == 422
    details = r.json()["details"]
    assert {"full_name", "personal_email", "mobile", "date_of_joining", "employment_type"} <= set(details)
    assert r.json()["message"].startswith("Check these: Full name: ")  # the message names the fields


def test_a_missing_field_is_named(client):
    hr, _, _ = make_user(["hr_admin"], "HR One")
    t = login(client, hr)["access_token"]
    body = {k: v for k, v in NEW_EMPLOYEE.items() if k != "personal_email"}
    r = client.post("/api/v1/employees", headers=auth(t), json=body)
    assert r.status_code == 422 and r.json()["message"] == "Personal email: This is required."


def test_resend_invite_replaces_the_temporary_password(client):
    hr, _, _ = make_user(["hr_admin"], "HR One")
    t = login(client, hr)["access_token"]
    created = client.post("/api/v1/employees", headers=auth(t), json=NEW_EMPLOYEE).json()
    first_temp = _temp_password_from(email_service.OUTBOX[0])
    r = client.post(f"/api/v1/onboarding/{created['id']}/resend-invite", headers=auth(t))
    assert r.status_code == 200
    second_temp = _temp_password_from(email_service.OUTBOX[1])
    assert first_temp != second_temp
    bad = client.post("/api/v1/auth/login", json={"employee_id": created["employee_id"], "password": first_temp})
    assert bad.status_code == 401
    assert login(client, created["employee_id"], second_temp)["must_change_password"] is True


def test_user_list_search_and_pagination(client):
    admin, _, _ = make_user(["super_admin"], "Admin One")
    for i in range(5):
        make_user(["employee"], f"Worker {i}")
    t = login(client, admin)["access_token"]
    page = client.get("/api/v1/users", headers=auth(t), params={"page_size": 2, "page": 2}).json()
    assert page["total"] == 6 and len(page["items"]) == 2 and page["items"][0]["employee_id"] == "YIS0003"
    found = client.get("/api/v1/users", headers=auth(t), params={"q": "worker 3"}).json()
    assert [u["full_name"] for u in found["items"]] == ["Worker 3"]
    by_role = client.get("/api/v1/users", headers=auth(t), params={"role": "super_admin"}).json()
    assert by_role["total"] == 1


def test_admin_summary_counts(client):
    admin, _, _ = make_user(["super_admin"], "Admin One")
    make_user(["employee"], "Active Worker")
    make_user(["employee"], "New Joiner", active_password=False)
    _, _, gone_id = make_user(["employee"], "Gone Person")
    t = login(client, admin)["access_token"]
    client.post(f"/api/v1/users/{gone_id}/deactivate", headers=auth(t))
    client.post("/api/v1/auth/login", json={"employee_id": "YIS0002", "password": "wrong"})
    s = client.get("/api/v1/admin/summary", headers=auth(t)).json()
    assert s["total_users"] == 4
    assert s["active_users"] == 2  # admin + active worker
    assert s["pending_invites"] == 1
    assert s["deactivated_users"] == 1
    assert s["sign_ins_24h"] == 1 and s["failed_sign_ins_24h"] == 1
    hr, _, _ = make_user(["hr_admin"], "Hr Person")
    assert client.get("/api/v1/admin/summary", headers=auth(login(client, hr)["access_token"])).status_code == 403


def test_naming_who_approves_hr_requests(client):
    admin, _, _ = make_user(["super_admin"], "Admin One")
    _, _, hr_id = make_user(["hr_admin"], "Hema Rao")
    _, _, ceo_id = make_user(["employee"], "Chitra Rao")
    t = auth(login(client, admin)["access_token"])
    now = client.get("/api/v1/admin/approvals/hr-requests", headers=t).json()
    assert now["is_default"] and now["user_id"] is None
    # The only HR can't be named: nobody could then approve their own requests.
    r = client.put("/api/v1/admin/approvals/hr-requests", headers=t, json={"user_id": str(hr_id)})
    assert r.json()["code"] == "no_one_left"
    r = client.put("/api/v1/admin/approvals/hr-requests", headers=t, json={"user_id": str(ceo_id)})
    assert r.json()["full_name"] == "Chitra Rao" and not r.json()["is_default"]
    # If they can no longer sign in, it falls back to the System Admins and says so.
    client.post(f"/api/v1/users/{ceo_id}/deactivate", headers=t)
    now = client.get("/api/v1/admin/approvals/hr-requests", headers=t).json()
    assert now["is_default"] and now["problem"]
    assert client.put("/api/v1/admin/approvals/hr-requests", headers=t, json={"user_id": None}).json()["problem"] is None


def test_access_review(client):
    from datetime import date, datetime, timedelta, timezone

    from app.models.employee import EmploymentStatus

    admin, _, admin_id = make_user(["super_admin"], "Admin One")
    _, _, hr_id = make_user(["hr_admin"], "Hema Rao")
    _, _, new_id = make_user(["employee"], "Nita New", active_password=False)
    _, _, old_id = make_user(["employee"], "Omar Old")
    gone, _, gone_id = make_user(["employee"], "Gita Gone")
    with SessionLocal() as db:
        db.get(User, old_id).last_login_at = datetime.now(timezone.utc) - timedelta(days=45)
        db.get(User, hr_id).last_login_at = datetime.now(timezone.utc)
        emp = db.get(User, gone_id).employee
        emp.employment_status = EmploymentStatus.exited
        emp.date_of_exit = date.today() - timedelta(days=3)
        db.commit()
    for _ in range(2):
        client.post("/api/v1/auth/login", json={"employee_id": "YIS0002", "password": "wrong"})
    client.post("/api/v1/auth/login", json={"employee_id": "NOPE999", "password": "x"})
    t = auth(login(client, admin)["access_token"])
    r = client.get("/api/v1/admin/access-review", headers=t).json()
    names = lambda key: [p["name"] for p in r[key]]  # noqa: E731
    assert names("leavers_active") == ["Gita Gone"]
    assert "Omar Old" in names("dormant") and "Hema Rao" not in names("dormant")
    assert "Nita New" in names("never_signed_in")
    powers = {p["name"]: p["note"] for p in r["powers"]}
    assert powers["Admin One"] == "Manages users and roles"
    assert "Sees pay" in powers["Hema Rao"] and "Omar Old" not in powers
    assert {x["code"]: x["count"] for x in r["roles"]}["employee"] == 3
    assert r["failed_by_account"][0]["count"] == 2 and r["failed_unknown_ids"] == 1
    # Switching the leaver off clears them from the list.
    client.post(f"/api/v1/users/{gone_id}/deactivate", headers=t)
    assert client.get("/api/v1/admin/access-review", headers=t).json()["leavers_active"] == []
    hr = auth(login(client, "YIS0002")["access_token"])
    assert client.get("/api/v1/admin/access-review", headers=hr).status_code == 403


def test_payroll_verify_and_approve_permissions(client):
    """D1: payroll.verify and payroll.approve are assignable to custom roles and not in any built-in role."""
    from app.core.permissions import ROLES

    for role_data in ROLES.values():
        assert "payroll.verify" not in role_data["permissions"]
        assert "payroll.approve" not in role_data["permissions"]

    make_user(["super_admin"], "Admin One", "admin@example.com")
    t = auth(login(client, "YIS0001")["access_token"])
    perms = {p["code"] for p in client.get("/api/v1/permissions", headers=t).json()}
    assert {"payroll.verify", "payroll.approve"} <= perms

    r = client.post("/api/v1/roles", headers=t, json={
        "name": "Finance", "description": "Verifies and pays payroll",
        "permissions": ["payroll.read", "payroll.verify"],
    })
    assert r.status_code == 201 and set(r.json()["permissions"]) == {"payroll.read", "payroll.verify"}
