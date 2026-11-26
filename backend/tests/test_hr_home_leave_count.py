"""HR's Home counts leave a manager has approved: it still waits for HR (found in SMTP testing, 26 Nov 2026).

Before the fix the count only had new requests, so a request disappeared from HR's Home as soon as the manager
approved it, although HR still had to give the final approval.
"""

from datetime import date, timedelta

from app.core.db import SessionLocal
from app.models import User
from app.services.attendance import org_today
from tests.conftest import auth, login, make_user


def _waiting_leave(client, headers) -> int:
    r = client.get("/api/v1/dashboard/hr", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["waiting"]["leave"]


def test_hr_home_keeps_counting_leave_after_the_manager_approves(client):
    hr_c, _, _ = make_user(["hr_admin"], "Hema Rao", "hema@example.com")
    a_c, _, a_u = make_user(["employee"], "Ann Alpha", "ann@example.com")
    m_c, _, m_u = make_user(["manager", "employee"], "Mira Manager", "mira@example.com")
    with SessionLocal() as db:
        ann, mira = db.get(User, a_u).employee, db.get(User, m_u).employee
        for e in (ann, mira):
            e.date_of_joining = date(2024, 1, 1)
        ann.reporting_manager_id = mira.id
        db.commit()
    H, A, M = (auth(login(client, c)["access_token"]) for c in (hr_c, a_c, m_c))

    lt = client.post("/api/v1/leave/types", headers=H, json={"name": "Casual", "credit_method": "none",
                                                              "allow_negative": True, "count_non_working_days": True}).json()
    day = str(org_today() + timedelta(days=10))
    req = client.post("/api/v1/me/leave/requests", headers=A, json={"leave_type_id": lt["id"], "start_date": day,
                                                                    "end_date": day, "reason": "Family function"})
    assert req.status_code == 201, req.text
    assert _waiting_leave(client, H) == 1  # new request

    r = client.post(f"/api/v1/leave/requests/{req.json()['id']}/approve", headers=M, json={})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "manager_approved"
    assert _waiting_leave(client, H) == 1  # still waiting for HR's final approval

    r = client.post(f"/api/v1/leave/requests/{req.json()['id']}/approve", headers=H, json={})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved"
    assert _waiting_leave(client, H) == 0  # done
