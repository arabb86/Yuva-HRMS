import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import AuditLog, User
from app.services import auth as auth_service
from app.services import email as email_service
from tests.conftest import PASSWORD, auth, login, make_user

NEW_PASSWORD = "Brand-new-pass42"


def test_login_returns_token_and_refresh_cookie(client):
    code, pw, _ = make_user(["employee"], "Asha Rao")
    r = client.post("/api/v1/auth/login", json={"employee_id": code.lower(), "password": pw})
    assert r.status_code == 200
    body = r.json()
    assert body["must_change_password"] is False
    cookie = r.headers["set-cookie"]
    assert "yuva_refresh=" in cookie and "HttpOnly" in cookie and "SameSite=strict" in cookie
    assert "Path=/api/v1/auth" in cookie

    me = client.get("/api/v1/me", headers=auth(body["access_token"])).json()
    assert me["employee_id"] == code
    assert me["roles"] == ["employee"]
    assert "me.payslips" in me["permissions"]
    assert "users.read" not in me["permissions"]


def test_wrong_password_and_unknown_id_look_the_same(client):
    code, _, _ = make_user(["employee"])
    a = client.post("/api/v1/auth/login", json={"employee_id": code, "password": "nope"})
    b = client.post("/api/v1/auth/login", json={"employee_id": "YIS9999", "password": "nope"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json() == {"code": "invalid_credentials", "message": "The Employee ID or password is incorrect."}


def test_lockout_after_repeated_failures(client):
    code, pw, _ = make_user(["employee"])
    for _ in range(2):
        assert client.post("/api/v1/auth/login", json={"employee_id": code, "password": "x"}).status_code == 401
    third = client.post("/api/v1/auth/login", json={"employee_id": code, "password": "x"})
    assert third.status_code == 423 and third.json()["code"] == "account_locked"
    # Even the right password is refused while locked.
    assert client.post("/api/v1/auth/login", json={"employee_id": code, "password": pw}).status_code == 423
    with SessionLocal() as db:
        actions = db.scalars(select(AuditLog.action)).all()
    assert "auth.account.locked" in actions


def test_temporary_password_forces_change_before_anything_else(client):
    code, temp, _ = make_user(["super_admin"], active_password=False)
    body = login(client, code, temp)
    assert body["must_change_password"] is True
    token = body["access_token"]

    me = client.get("/api/v1/me", headers=auth(token)).json()
    assert me["must_change_password"] is True and me["permissions"] == []
    blocked = client.get("/api/v1/audit-logs", headers=auth(token))
    assert blocked.status_code == 403 and blocked.json()["code"] == "password_change_required"

    r = client.post("/api/v1/auth/change-password", headers=auth(token),
                    json={"current_password": temp, "new_password": NEW_PASSWORD})
    assert r.status_code == 200 and r.json()["must_change_password"] is False
    new_token = r.json()["access_token"]

    # The token issued before the change no longer works; the new one does.
    assert client.get("/api/v1/me", headers=auth(token)).status_code == 401
    assert client.get("/api/v1/audit-logs", headers=auth(new_token)).status_code == 200
    # The temporary password is single-use.
    assert client.post("/api/v1/auth/login", json={"employee_id": code, "password": temp}).status_code == 401


def test_expired_temporary_password_is_refused(client):
    code, temp, user_id = make_user(["employee"], active_password=False)
    with SessionLocal() as db:
        db.get(User, user_id).temp_password_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    r = client.post("/api/v1/auth/login", json={"employee_id": code, "password": temp})
    assert r.status_code == 401 and r.json()["code"] == "temporary_password_expired"


def test_weak_and_reused_passwords_are_rejected_with_field_errors(client):
    code, pw, _ = make_user(["employee"])
    token = login(client, code)["access_token"]
    weak = client.post("/api/v1/auth/change-password", headers=auth(token),
                       json={"current_password": pw, "new_password": "short1"})
    assert weak.status_code == 400 and "new_password" in weak.json()["details"]
    with_id = client.post("/api/v1/auth/change-password", headers=auth(token),
                          json={"current_password": pw, "new_password": f"my{code}pass123"})
    assert with_id.status_code == 400
    same = client.post("/api/v1/auth/change-password", headers=auth(token),
                       json={"current_password": pw, "new_password": pw})
    assert same.status_code == 400 and same.json()["code"] == "same_password"
    wrong = client.post("/api/v1/auth/change-password", headers=auth(token),
                        json={"current_password": "wrong", "new_password": NEW_PASSWORD})
    assert wrong.status_code == 400 and "current_password" in wrong.json()["details"]


def test_refresh_rotates_and_detects_reuse(client, monkeypatch):
    monkeypatch.setattr(auth_service, "REUSE_GRACE", timedelta(0))
    code, _, _ = make_user(["employee"])
    login(client, code)
    first = client.cookies.get("yuva_refresh")

    r = client.post("/api/v1/auth/refresh")
    assert r.status_code == 200
    second = client.cookies.get("yuva_refresh")
    assert second and second != first

    # Replaying the first (already rotated) token ends the whole session chain.
    client.cookies.set("yuva_refresh", first, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    client.cookies.set("yuva_refresh", second, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    with SessionLocal() as db:
        assert "auth.refresh.reuse_detected" in db.scalars(select(AuditLog.action)).all()


def test_logout_revokes_refresh_token(client):
    code, _, _ = make_user(["employee"])
    login(client, code)
    token = client.cookies.get("yuva_refresh")
    assert client.post("/api/v1/auth/logout").status_code == 204
    client.cookies.set("yuva_refresh", token, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_forgot_and_reset_password(client):
    code, _, _ = make_user(["employee"], "Ravi Kumar", email="ravi@example.com")
    unknown = client.post("/api/v1/auth/forgot-password", json={"employee_id": "YIS9999"})
    known = client.post("/api/v1/auth/forgot-password", json={"employee_id": code.lower()})
    assert unknown.status_code == known.status_code == 202
    assert unknown.json() == known.json()
    assert len(email_service.OUTBOX) == 1
    msg = email_service.OUTBOX[0]
    assert msg["To"] == "ravi@example.com"
    token = re.search(r"token=([\w-]+)", msg.get_body(("plain",)).get_content()).group(1)

    assert client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD}).status_code == 204
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "Another-pass99"}).status_code == 400
    login(client, code, NEW_PASSWORD)
    assert client.post("/api/v1/auth/login", json={"employee_id": code, "password": PASSWORD}).status_code == 401
    with SessionLocal() as db:
        log = db.scalars(select(AuditLog.details)).all()
    assert token not in str(log)


def test_deactivated_user_is_cut_off_immediately(client):
    admin, _, _ = make_user(["super_admin"], "Admin One")
    emp, _, emp_id = make_user(["employee"], "Leaving Person")
    emp_token = login(client, emp)["access_token"]
    admin_token = login(client, admin)["access_token"]
    assert client.post(f"/api/v1/users/{emp_id}/deactivate", headers=auth(admin_token)).status_code == 200
    assert client.get("/api/v1/me", headers=auth(emp_token)).status_code == 401
    assert client.post("/api/v1/auth/login", json={"employee_id": emp, "password": PASSWORD}).status_code == 401


def test_unauthenticated_and_bad_tokens(client):
    assert client.get("/api/v1/me").status_code == 401
    r = client.get("/api/v1/me", headers=auth("not-a-jwt"))
    assert r.status_code == 401 and r.json()["code"] == "invalid_token"
