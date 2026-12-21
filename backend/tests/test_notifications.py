"""Tests for in-app notifications: service, API isolation, pruning and domain event hooks."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import (
    Employee,
    LeaveType,
    Notification,
    RequestKind,
    SalaryComponent,
    TaskCategory,
    TrainingProgram,
    TrainingStep,
    User,
)
from app.models.leave import CreditMethod
from app.models.payroll import ComponentKind, ComponentMethod
from app.models.training import ProgramStatus, StepKind
from app.services import notifications as notif_service
from app.services.attendance import org_today
from tests.conftest import auth, login, make_user


def test_service_rules_and_rollback(db):
    _, _, uid = make_user(["employee"], name="Asha Rao", email="asha@example.com")
    _, _, other_uid = make_user(["hr_admin"], name="Priya HR", email="priya@example.com")

    # Skips None user_id (person without login)
    assert notif_service.notify(db, None, "leave_approved", "leave", "No login", link="/me/leave") is None
    # Skips self-action
    assert notif_service.notify(db, uid, "leave_approved", "leave", "Self", link="/me/leave", actor_id=uid) is None

    # Failed transaction rolls back notification too
    notif_service.notify(db, uid, "leave_approved", "leave", "Will roll back", link="/me/leave", actor_id=other_uid)
    db.rollback()
    assert db.scalars(select(Notification).where(Notification.user_id == uid)).all() == []

    # notify_many deduplicates, skips None and actor_id
    count = notif_service.notify_many(
        db,
        [uid, uid, None, other_uid],
        "payslip_ready",
        "payroll",
        "Your payslip for November 2026 is ready",
        link="/me/payslips",
        actor_id=other_uid,
    )
    db.commit()
    assert count == 1
    rows = db.scalars(select(Notification)).all()
    assert len(rows) == 1
    assert rows[0].user_id == uid


def test_prune_old_notifications(db):
    _, _, uid = make_user(["employee"], name="Prune User", email="prune@example.com")
    old_row = Notification(
        user_id=uid,
        kind="leave_approved",
        area="leave",
        text="Old notification",
        created_at=datetime.now(timezone.utc) - timedelta(days=95),
    )
    fresh_row = Notification(
        user_id=uid,
        kind="leave_approved",
        area="leave",
        text="Fresh notification",
        created_at=datetime.now(timezone.utc) - timedelta(days=5),
    )
    db.add_all([old_row, fresh_row])
    db.commit()

    removed = notif_service.prune_old(db, days=90)
    assert removed == 1
    remaining = db.scalars(select(Notification).where(Notification.user_id == uid)).all()
    assert [r.text for r in remaining] == ["Fresh notification"]


def test_api_isolation_pagination_and_read(client, db):
    u1_code, _, u1_id = make_user(["employee"], name="User One", email="u1@example.com")
    u2_code, _, u2_id = make_user(["employee"], name="User Two", email="u2@example.com")

    base = datetime.now(timezone.utc) - timedelta(minutes=10)
    n1 = Notification(user_id=u1_id, kind="leave_approved", area="leave", text="First", link="/me/leave", created_at=base)
    n2 = Notification(
        user_id=u1_id,
        kind="payslip_ready",
        area="payroll",
        text="Second",
        link="/me/payslips",
        created_at=base + timedelta(minutes=1),
    )
    n3 = Notification(
        user_id=u2_id,
        kind="training_assigned",
        area="training",
        text="Other user item",
        link="/me/training",
        created_at=base + timedelta(minutes=2),
    )
    db.add_all([n1, n2, n3])
    db.commit()
    n1_id, n2_id, n3_id = str(n1.id), str(n2.id), str(n3.id)

    # Unauthenticated is rejected
    assert client.get("/api/v1/notifications/unread-count").status_code == 401

    tok1 = login(client, u1_code)["access_token"]
    tok2 = login(client, u2_code)["access_token"]

    # Own unread count only
    assert client.get("/api/v1/notifications/unread-count", headers=auth(tok1)).json() == {"count": 2}
    assert client.get("/api/v1/notifications/unread-count", headers=auth(tok2)).json() == {"count": 1}

    # Newest first + cursor pagination
    page1 = client.get("/api/v1/notifications?limit=1", headers=auth(tok1)).json()
    assert [x["id"] for x in page1] == [n2_id]
    page2 = client.get(f"/api/v1/notifications?limit=1&before={page1[0]['created_at']}", headers=auth(tok1)).json()
    assert [x["id"] for x in page2] == [n1_id]

    # Cannot mark another user's notification read -> 404 (not 403)
    res_other = client.post(f"/api/v1/notifications/{n3_id}/read", headers=auth(tok1))
    assert res_other.status_code == 404

    # Mark one read
    res_read = client.post(f"/api/v1/notifications/{n2_id}/read", headers=auth(tok1))
    assert res_read.status_code == 200
    assert res_read.json()["read_at"] is not None
    assert client.get("/api/v1/notifications/unread-count", headers=auth(tok1)).json() == {"count": 1}

    # Unread filter returns only unread item
    unread_items = client.get("/api/v1/notifications?unread=true", headers=auth(tok1)).json()
    assert [x["id"] for x in unread_items] == [n1_id]

    # Mark all read only affects caller, not user 2
    res_all = client.post("/api/v1/notifications/read-all", headers=auth(tok1))
    assert res_all.status_code == 200
    assert res_all.json() == {"updated": 1}
    assert client.get("/api/v1/notifications/unread-count", headers=auth(tok1)).json() == {"count": 0}
    assert client.get("/api/v1/notifications/unread-count", headers=auth(tok2)).json() == {"count": 1}


def test_domain_events_create_safe_notifications(client, db):
    hr_code, _, hr_uid = make_user(["hr_admin"], name="Meera HR", email="meera@example.com")
    emp_code, _, emp_uid = make_user(["employee"], name="Asha Rao", email="asha.rao@example.com")
    hr_tok = login(client, hr_code)["access_token"]
    emp_tok = login(client, emp_code)["access_token"]

    # Seed leave type, task category, training program, salary component
    with SessionLocal() as s:
        lt = LeaveType(
            name="Casual leave",
            code="CL",
            color="#2a78d6",
            is_paid=True,
            credit_method=CreditMethod.yearly,
            annual_days=Decimal("12"),
            allow_negative=True,
            count_non_working_days=True,
        )
        cat = TaskCategory(name="Engineering")
        prog = TrainingProgram(title="Security basics", status=ProgramStatus.published, created_by_id=hr_uid)
        prog.steps.append(TrainingStep(position=0, kind=StepKind.text, title="Read policy", body="Read carefully."))
        comp = SalaryComponent(
            name="Basic",
            code="BASIC",
            kind=ComponentKind.earning,
            method=ComponentMethod.percent_ctc,
            value=Decimal("100"),
            position=1,
        )
        s.add_all([lt, cat, prog, comp])
        emp = s.scalar(select(Employee).join(User).where(User.id == emp_uid))
        emp.date_of_joining = date(2025, 1, 1)
        s.commit()
        lt_id, cat_id, prog_id, emp_id = str(lt.id), str(cat.id), str(prog.id), str(emp.id)

    # 1. Leave apply -> HR notified (without private leave reason!)
    today = org_today()
    leave_res = client.post(
        "/api/v1/me/leave/requests",
        headers=auth(emp_tok),
        json={
            "leave_type_id": lt_id,
            "start_date": (today + timedelta(days=5)).isoformat(),
            "end_date": (today + timedelta(days=6)).isoformat(),
            "reason": "SECRET_MEDICAL_REASON_123",
        },
    )
    assert leave_res.status_code == 201, leave_res.text
    leave_id = leave_res.json()["id"]

    hr_notifs = client.get("/api/v1/notifications", headers=auth(hr_tok)).json()
    assert any(n["kind"] == "leave_requested" and "Asha Rao" in n["text"] for n in hr_notifs)
    assert all("SECRET_MEDICAL_REASON_123" not in n["text"] for n in hr_notifs)

    # 2. Leave approved -> employee notified (without leave reason!)
    dec_res = client.post(
        f"/api/v1/leave/requests/{leave_id}/approve",
        headers=auth(hr_tok),
        json={"note": "Approved"},
    )
    assert dec_res.status_code == 200, dec_res.text
    emp_notifs = client.get("/api/v1/notifications", headers=auth(emp_tok)).json()
    assert any(n["kind"] == "leave_approved" and n["link"] == f"/me/leave?request={leave_id}" for n in emp_notifs)
    assert all("SECRET_MEDICAL_REASON_123" not in n["text"] for n in emp_notifs)

    # 3. Attendance request created -> HR notified; reviewed -> employee notified
    client.put("/api/v1/attendance/rules", headers=auth(hr_tok), json={"allow_wfh_requests": True})
    att_res = client.post(
        "/api/v1/me/attendance/requests",
        headers=auth(emp_tok),
        json={
            "kind": RequestKind.work_from_home.value,
            "start_date": (today + timedelta(days=1)).isoformat(),
            "end_date": (today + timedelta(days=1)).isoformat(),
            "reason": "Working remotely",
        },
    )
    assert att_res.status_code == 201, att_res.text
    att_id = att_res.json()["id"]
    hr_notifs = client.get("/api/v1/notifications", headers=auth(hr_tok)).json()
    assert any(n["kind"] == "attendance_request_created" and n["area"] == "attendance" for n in hr_notifs)

    rev_res = client.post(
        f"/api/v1/attendance/requests/{att_id}/approve",
        headers=auth(hr_tok),
        json={},
    )
    assert rev_res.status_code == 200, rev_res.text
    emp_notifs = client.get("/api/v1/notifications", headers=auth(emp_tok)).json()
    assert any(n["kind"] == "attendance_request_approved" and n["link"] == "/me/attendance" for n in emp_notifs)

    # 4. Timesheet rejected -> employee notified (Group B)
    work_day = today.isoformat()
    save_res = client.put(
        f"/api/v1/me/timesheets/{work_day}",
        headers=auth(emp_tok),
        json={"entries": [{"category_id": cat_id, "minutes": 120, "description": "Built feature"}]},
    )
    assert save_res.status_code == 200, save_res.text
    sub_res = client.post(f"/api/v1/me/timesheets/{work_day}/submit", headers=auth(emp_tok))
    assert sub_res.status_code == 200, sub_res.text
    ts_id = sub_res.json()["id"]
    ts_dec = client.post(
        f"/api/v1/timesheets/{ts_id}/reject",
        headers=auth(hr_tok),
        json={"note": "add the project"},
    )
    assert ts_dec.status_code == 200, ts_dec.text
    emp_notifs = client.get("/api/v1/notifications", headers=auth(emp_tok)).json()
    assert any(n["kind"] == "timesheet_rejected" and "add the project" in n["text"] for n in emp_notifs)

    # 5. Training assigned -> employee notified
    tr_res = client.post(
        f"/api/v1/training/programs/{prog_id}/assign",
        headers=auth(hr_tok),
        json={"employee_ids": [emp_id]},
    )
    assert tr_res.status_code == 200, tr_res.text
    emp_notifs = client.get("/api/v1/notifications", headers=auth(emp_tok)).json()
    assert any(n["kind"] == "training_assigned" and "Security basics" in n["text"] for n in emp_notifs)

    # 6. Resignation submitted -> HR notified; accepted -> employee notified
    resign_res = client.post(
        "/api/v1/me/resignation",
        headers=auth(emp_tok),
        json={"requested_last_day": (today + timedelta(days=60)).isoformat(), "reason": "Moving on"},
    )
    assert resign_res.status_code == 201, resign_res.text
    case_id = resign_res.json()["id"]
    hr_notifs = client.get("/api/v1/notifications", headers=auth(hr_tok)).json()
    assert any(n["kind"] == "resignation_submitted" and n["link"] == f"/hr/offboarding/{case_id}" for n in hr_notifs)

    acc_res = client.post(
        f"/api/v1/exits/{case_id}/accept",
        headers=auth(hr_tok),
        json={"last_working_day": (today + timedelta(days=60)).isoformat()},
    )
    assert acc_res.status_code == 200, acc_res.text
    emp_notifs = client.get("/api/v1/notifications", headers=auth(emp_tok)).json()
    assert any(n["kind"] == "resignation_accepted" and n["link"] == "/me/profile" for n in emp_notifs)

    # 7. Payroll finalized -> employee notified without pay amount
    sal_res = client.post(
        f"/api/v1/payroll/salaries/{emp_id}",
        headers=auth(hr_tok),
        json={"effective_from": "2026-01-01", "annual_ctc": "1200000"},
    )
    assert sal_res.status_code == 201, sal_res.text
    from tests.test_payroll import _approve_all_salaries, _complete_run, _finance_and_director
    adm_code, _, _ = make_user(["super_admin"], name="Sys Admin", email="sysadmin.notif@example.com")
    adm_tok = login(client, adm_code)["access_token"]
    fin_h, dir_h = _finance_and_director(client, auth(adm_tok))
    _approve_all_salaries(client, emp_id, dir_h)
    run_month = today.strftime("%Y-%m")
    start_res = client.post(f"/api/v1/payroll/runs/{run_month}", headers=auth(hr_tok))
    assert start_res.status_code == 201, start_res.text
    _complete_run(client, run_month, auth(hr_tok), fin_h, dir_h)
    emp_notifs = client.get("/api/v1/notifications", headers=auth(emp_tok)).json()
    payslip_notifs = [n for n in emp_notifs if n["kind"] == "payslip_ready"]
    assert len(payslip_notifs) == 1
    assert "1200000" not in payslip_notifs[0]["text"]
    assert "100000" not in payslip_notifs[0]["text"]
