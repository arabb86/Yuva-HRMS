"""HR's invite reminder and new invite (5 Dec 2026).

A reminder carries no password, so the first temporary password keeps working. When that password has expired or
the invite email failed, HR sends a new invite, which replaces it.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.models import AuditLog, EmailLog, User
from app.services import email as email_service
from tests.conftest import auth, login, make_user
from tests.test_onboarding import _hr, _new_hire, _sign_in_first_time, _temp_password_for


def _existing_staff(client, h, name="Old Timer", email="old.timer@example.com"):
    r = client.post("/api/v1/employees", headers=h, json={
        "full_name": name, "personal_email": email, "date_of_joining": "2019-04-01",
        "employment_type": "full_time", "skip_onboarding": True, "mobile": "9876543210"})
    assert r.status_code == 201, r.text
    return r.json()


def _detail(client, h, emp):
    return client.get(f"/api/v1/employees/{emp['id']}", headers=h).json()


def _set_user(code: str, **values):
    with SessionLocal() as db:
        db.execute(update(User).where(User.username == code).values(**values))
        db.commit()


def _fail_last_invite(code: str):
    with SessionLocal() as db:
        user_id = db.scalar(select(User.id).where(User.username == code))
        last = db.scalar(select(EmailLog).where(EmailLog.related_user_id == user_id, EmailLog.template == "invite")
                         .order_by(EmailLog.created_at.desc()).limit(1))
        last.status = "failed"
        db.commit()


def test_reminder_keeps_the_first_password_and_carries_none(client):
    h = _hr(client)
    emp = _existing_staff(client, h)
    first_temp = _temp_password_for(emp["employee_id"])

    invite = _detail(client, h, emp)["invite"]
    assert invite["signed_in"] is False and invite["can_remind"] is True and invite["expired"] is False
    assert invite["last_invite_status"] == "sent" and invite["expires_at"]

    n = len(email_service.OUTBOX)
    r = client.post(f"/api/v1/onboarding/{emp['id']}/invite-reminder", headers=h)
    assert r.status_code == 200, r.text
    assert len(email_service.OUTBOX) == n + 1
    msg = email_service.OUTBOX[-1]
    body = msg.get_body(("plain",)).get_content()
    assert msg["To"] == "old.timer@example.com" and msg["Subject"].startswith("Reminder")
    assert emp["employee_id"] in body and first_temp not in body and "Temporary password:" not in body

    # The first temporary password still signs in.
    assert login(client, emp["employee_id"], first_temp)["must_change_password"] is True
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == "user.invite_reminder.sent")) is not None


def test_no_reminder_after_expiry_failure_or_first_sign_in(client):
    h = _hr(client)
    expired = _existing_staff(client, h, "Expired Person", "expired@example.com")
    _set_user(expired["employee_id"], temp_password_expires_at=datetime.now(timezone.utc) - timedelta(minutes=1))
    assert _detail(client, h, expired)["invite"]["expired"] is True
    assert _detail(client, h, expired)["invite"]["can_remind"] is False
    r = client.post(f"/api/v1/onboarding/{expired['id']}/invite-reminder", headers=h)
    assert r.status_code == 409 and r.json()["code"] == "invite_expired"

    failed = _existing_staff(client, h, "Failed Person", "failed@example.com")
    _fail_last_invite(failed["employee_id"])
    assert _detail(client, h, failed)["invite"]["can_remind"] is False
    r = client.post(f"/api/v1/onboarding/{failed['id']}/invite-reminder", headers=h)
    assert r.status_code == 409 and r.json()["code"] == "invite_failed"

    signed = _existing_staff(client, h, "Signed Person", "signed@example.com")
    _sign_in_first_time(client, signed)
    assert _detail(client, h, signed)["invite"] == {
        "signed_in": True, "is_active": True, "last_invite_at": None, "last_invite_status": None,
        "expires_at": None, "expired": False, "can_remind": False}
    r = client.post(f"/api/v1/onboarding/{signed['id']}/invite-reminder", headers=h)
    assert r.status_code == 409 and r.json()["code"] == "already_activated"


def test_hr_sends_a_new_invite_to_existing_staff(client):
    h = _hr(client)
    emp = _existing_staff(client, h)
    first_temp = _temp_password_for(emp["employee_id"])
    _set_user(emp["employee_id"], temp_password_expires_at=datetime.now(timezone.utc) - timedelta(minutes=1))

    r = client.post(f"/api/v1/onboarding/{emp['id']}/resend-invite", headers=h)
    assert r.status_code == 200, r.text
    second_temp = _temp_password_for(emp["employee_id"])
    assert second_temp != first_temp
    assert r.json()["invite"]["can_remind"] is True and r.json()["invite"]["expired"] is False
    # The old password no longer works; the new one does.
    assert client.post("/api/v1/auth/login", json={"employee_id": emp["employee_id"], "password": first_temp}).status_code == 401
    assert login(client, emp["employee_id"], second_temp)["must_change_password"] is True


def test_invite_state_is_for_hr_only(client):
    h = _hr(client)
    emp = _existing_staff(client, h)
    et = _sign_in_first_time(client, emp)
    hire = _new_hire(client, h, name="Neha Joshi")

    assert "invite" not in client.get("/api/v1/me/profile", headers=et).json() or \
        client.get("/api/v1/me/profile", headers=et).json()["invite"] is None
    assert client.post(f"/api/v1/onboarding/{hire['id']}/invite-reminder", headers=et).status_code == 403
    assert client.get(f"/api/v1/onboarding/{hire['id']}", headers=h).json()["invite"]["can_remind"] is True

    sysadmin, _, _ = make_user(["super_admin"], "Sam Admin")
    st = auth(login(client, sysadmin)["access_token"])
    assert client.post(f"/api/v1/onboarding/{hire['id']}/invite-reminder", headers=st).status_code == 403


def test_failed_invites_show_on_hr_home(client):
    h = _hr(client)
    ok = _existing_staff(client, h, "Fine Person", "fine@example.com")
    bad = _existing_staff(client, h, "Bounced Person", "bounced@example.com")
    _fail_last_invite(bad["employee_id"])

    listed = client.get("/api/v1/dashboard/hr", headers=h).json()["failed_invites"]
    assert [p["employee_id"] for p in listed] == [bad["employee_id"]]
    assert listed[0]["id"] == bad["id"] and listed[0]["full_name"] == "Bounced Person"
    assert ok["employee_id"] not in [p["employee_id"] for p in listed]

    # A new invite that goes through takes them off the list.
    assert client.post(f"/api/v1/onboarding/{bad['id']}/resend-invite", headers=h).status_code == 200
    assert client.get("/api/v1/dashboard/hr", headers=h).json()["failed_invites"] == []
