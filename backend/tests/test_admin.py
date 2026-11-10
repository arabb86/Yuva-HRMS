from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import AuditLog, EmailLog
from app.schemas.admin import UserCreateIn
from app.services import email as email_service
from app.services import users as user_service
from tests.conftest import auth, login, make_user

NEW_HIRE = {"full_name": "Priya  Sharma", "personal_email": "Priya.Sharma@Example.com", "mobile": "98765 43210",
            "roles": ["hr_admin"]}


def _temp_password_from(msg) -> str:
    body = msg.get_body(("plain",)).get_content()
    return body.split("Temporary password: ")[1].split("\n")[0]


def test_super_admin_creates_hr_admin_end_to_end(client):
    admin, _, _ = make_user(["super_admin"], "Admin One")
    token = login(client, admin)["access_token"]

    r = client.post("/api/v1/users", headers=auth(token), json=NEW_HIRE)
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["employee_id"] == "YIS0002"
    assert created["full_name"] == "Priya Sharma"
    assert created["personal_email"] == "priya.sharma@example.com"
    assert created["roles"] == ["hr_admin"]
    assert created["must_change_password"] is True

    # Invite went to the personal email, with Employee ID, temporary password and link.
    assert len(email_service.OUTBOX) == 1
    msg = email_service.OUTBOX[0]
    body = msg.get_body(("plain",)).get_content()
    assert msg["To"] == "priya.sharma@example.com"
    assert "YIS0002" in body and "/login" in body
    temp = _temp_password_from(msg)

    with SessionLocal() as db:
        assert db.scalar(select(EmailLog.status)) == "sent"
        entries = db.scalars(select(AuditLog).where(AuditLog.action == "user.created",
                                                    AuditLog.details["employee_id"].astext == "YIS0002")).all()
    assert len(entries) == 1 and entries[0].details == {"employee_id": "YIS0002", "roles": ["hr_admin"]}
    assert temp not in str(entries[0].details)

    # The new HR Admin signs in with the temporary password and must change it.
    assert login(client, "YIS0002", temp)["must_change_password"] is True

    # The audit log shows the action to an HR Admin.
    listed = client.get("/api/v1/audit-logs", headers=auth(token), params={"action": "user.", "actor": admin}).json()
    assert listed["total"] == 1
    assert listed["items"][0]["actor_employee_id"] == admin and listed["items"][0]["actor_name"] == "Admin One"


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
    mgr, _, _ = make_user(["manager"], "Team Lead")
    hr_t, emp_t, mgr_t = (login(client, c)["access_token"] for c in (hr, emp, mgr))

    # Only Super Admin manages users.
    for t in (hr_t, emp_t, mgr_t):
        assert client.post("/api/v1/users", headers=auth(t), json=NEW_HIRE).status_code == 403
        assert client.get("/api/v1/users", headers=auth(t)).status_code == 403
    # HR can read the audit log; employees and managers cannot.
    assert client.get("/api/v1/audit-logs", headers=auth(hr_t)).status_code == 200
    assert client.get("/api/v1/audit-logs", headers=auth(emp_t)).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=auth(mgr_t)).status_code == 403
    # Payroll belongs to HR Admin alone (no separate approval); Super Admin can't see pay.
    with SessionLocal() as db:
        from app.models import Role
        for role in db.scalars(select(Role)).all():
            payroll = {p.code for p in role.permissions} & {"payroll.read", "payroll.manage", "payroll.approve"}
            assert payroll == ({"payroll.read", "payroll.manage"} if role.code == "hr_admin" else set())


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


def test_only_super_admin_can_grant_super_admin(db):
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
    admin, _, _ = make_user(["super_admin"], "Admin One")
    t = login(client, admin)["access_token"]
    assert client.post("/api/v1/users", headers=auth(t), json=NEW_HIRE).status_code == 201
    again = client.post("/api/v1/users", headers=auth(t), json={**NEW_HIRE, "personal_email": "PRIYA.sharma@example.com"})
    assert again.status_code == 409 and "personal_email" in again.json()["details"]


def test_validation_errors_have_field_details(client):
    admin, _, _ = make_user(["super_admin"], "Admin One")
    t = login(client, admin)["access_token"]
    r = client.post("/api/v1/users", headers=auth(t),
                    json={"full_name": "A", "personal_email": "not-an-email", "mobile": "12ab", "roles": []})
    assert r.status_code == 422
    details = r.json()["details"]
    assert {"full_name", "personal_email", "mobile", "roles"} <= set(details)


def test_resend_invite_replaces_the_temporary_password(client):
    admin, _, _ = make_user(["super_admin"], "Admin One")
    t = login(client, admin)["access_token"]
    created = client.post("/api/v1/users", headers=auth(t), json=NEW_HIRE).json()
    first_temp = _temp_password_from(email_service.OUTBOX[0])
    r = client.post(f"/api/v1/users/{created['id']}/resend-invite", headers=auth(t))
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
