"""A manager doesn't see their team's personal email (25 Nov 2026 security review, finding #8).

Only HR and the person themselves see it. A manager sees work email and mobile, on the profile, the Team page and the
requests they approve.
"""

from datetime import date, timedelta

from app.core.db import SessionLocal
from app.models import User
from app.services.attendance import org_today
from tests.conftest import auth, login, make_user


def test_only_hr_and_the_person_see_the_personal_email(client):
    hr_c, _, _ = make_user(["hr_admin"], "Hema Rao", "hema@example.com")
    a_c, _, a_u = make_user(["employee"], "Ann Alpha", "ann.private@example.com")
    m_c, _, m_u = make_user(["manager", "employee"], "Mira Manager", "mira@example.com")
    with SessionLocal() as db:
        ann, mira = db.get(User, a_u).employee, db.get(User, m_u).employee
        for e in (ann, mira):
            e.date_of_joining = date(2024, 1, 1)
        ann.reporting_manager_id = mira.id
        db.commit()
        a = str(ann.id)
    H, A, M = (auth(login(client, c)["access_token"]) for c in (hr_c, a_c, m_c))

    # HR and Ann herself see it.
    assert client.get(f"/api/v1/employees/{a}", headers=H).json()["personal_email"] == "ann.private@example.com"
    assert client.get(f"/api/v1/employees/{a}", headers=A).json()["personal_email"] == "ann.private@example.com"
    assert any(e["personal_email"] == "ann.private@example.com"
               for e in client.get("/api/v1/employees", headers=H).json()["items"])

    # Her manager doesn't: not on the profile, the Team page, or a leave request waiting for him.
    assert client.get(f"/api/v1/employees/{a}", headers=M).json()["personal_email"] is None
    members = client.get("/api/v1/team/members", headers=M).json()
    assert [m.get("personal_email") for m in members if m["full_name"] == "Ann Alpha"] == [None]

    lt = client.post("/api/v1/leave/types", headers=H, json={"name": "Casual", "credit_method": "none",
                                                              "allow_negative": True, "count_non_working_days": True}).json()
    day = str(org_today() + timedelta(days=10))
    r = client.post("/api/v1/me/leave/requests", headers=A, json={"leave_type_id": lt["id"], "start_date": day,
                                                                  "end_date": day, "reason": "Family function"})
    assert r.status_code == 201, r.text
    approvals = client.get("/api/v1/team/approvals", headers=M).text
    assert "Ann Alpha" in approvals  # her request is waiting for Mira
    assert "ann.private@example.com" not in approvals
