"""Part E: Reimbursements tests (E1-E4)."""

from datetime import timedelta

from app.core.db import SessionLocal
from app.models.reimbursement import ReimbursementClaim, ReimbursementStatus
from app.services import attendance as att
from tests.conftest import auth, login, make_user


def _pdf_bytes() -> bytes:
    return b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def test_e1_submit_edit_withdraw_and_validation(client):
    emp_code, _, _ = make_user(["employee"], name="Esha Emp", email="esha.e1@example.com")
    emp_h = auth(login(client, emp_code)["access_token"])
    today = att.org_today()

    # Missing receipt refused (422)
    r_no_file = client.post(
        "/api/v1/me/reimbursements",
        headers=emp_h,
        data={
            "claim_type": "business_travel",
            "expense_date": today.isoformat(),
            "amount": "1500",
            "business_purpose": "Client visit",
            "project_client": "Acme Corp",
        },
    )
    assert r_no_file.status_code == 422

    # Future date refused (400)
    r_future = client.post(
        "/api/v1/me/reimbursements",
        headers=emp_h,
        data={
            "claim_type": "business_travel",
            "expense_date": (today + timedelta(days=1)).isoformat(),
            "amount": "1500",
            "business_purpose": "Client visit",
            "project_client": "Acme Corp",
        },
        files=[("receipts", ("bill.pdf", _pdf_bytes(), "application/pdf"))],
    )
    assert r_future.status_code == 400 and r_future.json()["code"] == "invalid_date"

    # Renamed .exe refused (400)
    r_exe = client.post(
        "/api/v1/me/reimbursements",
        headers=emp_h,
        data={
            "claim_type": "business_travel",
            "expense_date": today.isoformat(),
            "amount": "1500",
            "business_purpose": "Client visit",
            "project_client": "Acme Corp",
        },
        files=[("receipts", ("bill.pdf", b"MZ\x90\x00fake-exe", "application/pdf"))],
    )
    assert r_exe.status_code == 400 and r_exe.json()["code"] == "unsupported_file"

    # Other pre-approved expense requires pre_approved_by and pre_approved_on
    r_pre = client.post(
        "/api/v1/me/reimbursements",
        headers=emp_h,
        data={
            "claim_type": "other_pre_approved",
            "expense_date": today.isoformat(),
            "amount": "1500",
            "business_purpose": "Team lunch",
            "project_client": "Internal",
        },
        files=[("receipts", ("bill.pdf", _pdf_bytes(), "application/pdf"))],
    )
    assert r_pre.status_code == 400 and r_pre.json()["code"] == "pre_approval_required"

    # Valid submit
    r_ok = client.post(
        "/api/v1/me/reimbursements",
        headers=emp_h,
        data={
            "claim_type": "mobile_internet",
            "expense_date": today.isoformat(),
            "amount": "999",
            "business_purpose": "Broadband bill",
            "project_client": "Remote Ops",
        },
        files=[("receipts", ("broadband.pdf", _pdf_bytes(), "application/pdf"))],
    )
    assert r_ok.status_code == 201, r_ok.text
    claim = r_ok.json()
    cid = claim["id"]
    rid = claim["receipts"][0]["id"]
    assert claim["status"] == "submitted" and claim["amount"] == "999.00"

    # Download receipt works for owner
    dl = client.get(f"/api/v1/reimbursements/{cid}/receipts/{rid}", headers=emp_h)
    assert dl.status_code == 200 and dl.content.startswith(b"%PDF")

    # Edit while submitted
    r_upd = client.put(
        f"/api/v1/me/reimbursements/{cid}",
        headers=emp_h,
        data={
            "claim_type": "mobile_internet",
            "expense_date": today.isoformat(),
            "amount": "1099",
            "business_purpose": "Updated broadband bill",
            "project_client": "Remote Ops",
        },
    )
    assert r_upd.status_code == 200 and r_upd.json()["amount"] == "1099.00"

    # Withdraw after manager approval refused (409)
    with SessionLocal() as db:
        c = db.get(ReimbursementClaim, cid)
        c.status = ReimbursementStatus.manager_approved
        db.commit()
    assert client.post(f"/api/v1/me/reimbursements/{cid}/withdraw", headers=emp_h).status_code == 409

    # Submit a second claim and withdraw while submitted
    r_ok2 = client.post(
        "/api/v1/me/reimbursements",
        headers=emp_h,
        data={
            "claim_type": "client_meeting",
            "expense_date": today.isoformat(),
            "amount": "500",
            "business_purpose": "Coffee",
            "project_client": "Beta",
        },
        files=[("receipts", ("coffee.pdf", _pdf_bytes(), "application/pdf"))],
    )
    cid2 = r_ok2.json()["id"]
    r_wd = client.post(f"/api/v1/me/reimbursements/{cid2}/withdraw", headers=emp_h)
    assert r_wd.status_code == 200 and r_wd.json()["status"] == "withdrawn"


def test_e2_manager_approval_404_no_manager_and_own_claim(client):
    from app.models import Employee

    hr_code, _, _ = make_user(["hr_admin"], name="Hema HR", email="hema.e2@example.com")
    mgr_code, _, mgr_uid = make_user(["manager"], name="Manoj Mgr", email="manoj.e2@example.com")
    other_mgr_code, _, _ = make_user(["manager"], name="Other Mgr", email="other.e2@example.com")
    emp_code, _, emp_uid = make_user(["employee"], name="Esha Emp", email="esha.e2@example.com")
    free_code, _, _ = make_user(["employee"], name="Free Emp", email="free.e2@example.com")

    hr_h = auth(login(client, hr_code)["access_token"])
    mgr_h = auth(login(client, mgr_code)["access_token"])
    other_mgr_h = auth(login(client, other_mgr_code)["access_token"])
    emp_h = auth(login(client, emp_code)["access_token"])
    free_h = auth(login(client, free_code)["access_token"])

    with SessionLocal() as db:
        from sqlalchemy import select
        mgr_emp_id = db.scalar(select(Employee.id).where(Employee.full_name == "Manoj Mgr"))
        emp = db.scalar(select(Employee).where(Employee.full_name == "Esha Emp"))
        emp.reporting_manager_id = mgr_emp_id
        db.commit()

    today = att.org_today().isoformat()
    claim = client.post(
        "/api/v1/me/reimbursements",
        headers=emp_h,
        data={"claim_type": "business_travel", "expense_date": today, "amount": "2000", "business_purpose": "Flight", "project_client": "Acme"},
        files=[("receipts", ("ticket.pdf", _pdf_bytes(), "application/pdf"))],
    ).json()
    cid, rid = claim["id"], claim["receipts"][0]["id"]

    # Own claim refused
    assert client.post(f"/api/v1/reimbursements/{cid}/approve", headers=emp_h, json={}).status_code == 403

    # Other team's manager gets 404 on detail, receipt, and approve
    assert client.get(f"/api/v1/team/reimbursements/{cid}", headers=other_mgr_h).status_code == 404
    assert client.get(f"/api/v1/reimbursements/{cid}/receipts/{rid}", headers=other_mgr_h).status_code == 404
    assert client.post(f"/api/v1/reimbursements/{cid}/approve", headers=other_mgr_h, json={}).status_code == 404

    # Direct manager sees it, returns with note -> employee edits & resends -> manager approves
    assert len(client.get("/api/v1/team/reimbursements", headers=mgr_h).json()) == 1
    ret = client.post(f"/api/v1/reimbursements/{cid}/return", headers=mgr_h, json={"note": "Add boarding pass"})
    assert ret.status_code == 200 and ret.json()["status"] == "returned"
    resub = client.put(
        f"/api/v1/me/reimbursements/{cid}",
        headers=emp_h,
        data={
            "claim_type": "business_travel",
            "expense_date": today,
            "amount": "2000",
            "business_purpose": "Flight + pass",
            "project_client": "Acme",
        },
    )
    assert resub.status_code == 200 and resub.json()["status"] == "submitted"
    app = client.post(f"/api/v1/reimbursements/{cid}/approve", headers=mgr_h, json={})
    assert app.status_code == 200 and app.json()["status"] == "manager_approved"

    # Employee with no manager -> HR decides
    free_claim = client.post(
        "/api/v1/me/reimbursements",
        headers=free_h,
        data={"claim_type": "mobile_internet", "expense_date": today, "amount": "500", "business_purpose": "SIM", "project_client": "Ops"},
        files=[("receipts", ("sim.pdf", _pdf_bytes(), "application/pdf"))],
    ).json()
    assert client.post(f"/api/v1/reimbursements/{free_claim['id']}/approve", headers=hr_h, json={}).json()["status"] == "manager_approved"


def test_e2_hr_blocked_with_active_manager_and_hr_claim_goes_to_named(client):
    from sqlalchemy import select

    from app.models import Employee, User

    adm_code, _, _ = make_user(["super_admin"], name="Admin E2b", email="adm.e2b@example.com")
    hr_code, _, hr_uid = make_user(["hr_admin"], name="Hema HR2", email="hema.e2b@example.com")
    hr2_code, _, _ = make_user(["hr_admin"], name="Hema Two", email="hema2.e2b@example.com")
    named_code, _, named_uid = make_user(["manager"], name="Dir Named", email="dir.e2b@example.com")
    mgr_code, _, mgr_uid = make_user(["manager"], name="Manoj Mgr2", email="manoj.e2b@example.com")
    emp_code, _, _ = make_user(["employee"], name="Esha Emp2", email="esha.e2b@example.com")

    adm_h = auth(login(client, adm_code)["access_token"])
    hr_h = auth(login(client, hr_code)["access_token"])
    hr2_h = auth(login(client, hr2_code)["access_token"])
    named_h = auth(login(client, named_code)["access_token"])
    emp_h = auth(login(client, emp_code)["access_token"])

    with SessionLocal() as db:
        mgr_emp_id = db.scalar(select(Employee.id).where(Employee.full_name == "Manoj Mgr2"))
        emp = db.scalar(select(Employee).where(Employee.full_name == "Esha Emp2"))
        emp.reporting_manager_id = mgr_emp_id
        db.commit()

    today = att.org_today().isoformat()
    claim = client.post(
        "/api/v1/me/reimbursements",
        headers=emp_h,
        data={"claim_type": "business_travel", "expense_date": today, "amount": "1200", "business_purpose": "Train", "project_client": "Acme"},
        files=[("receipts", ("train.pdf", _pdf_bytes(), "application/pdf"))],
    ).json()
    cid = claim["id"]

    # Active manager exists -> HR gets 403 on approve, return, and reject
    assert client.post(f"/api/v1/reimbursements/{cid}/approve", headers=hr_h, json={}).status_code == 403
    assert client.post(f"/api/v1/reimbursements/{cid}/return", headers=hr_h, json={"note": "Missing receipt"}).status_code == 403
    assert client.post(f"/api/v1/reimbursements/{cid}/reject", headers=hr_h, json={"note": "Missing receipt"}).status_code == 403

    # Manager loses Manager role (no longer active manager) -> HR can approve (200)
    with SessionLocal() as db:
        mgr_user = db.get(User, mgr_uid)
        mgr_user.roles = []
        db.commit()
    assert client.post(f"/api/v1/reimbursements/{cid}/approve", headers=hr_h, json={}).status_code == 200

    # HR's own claim goes to the named person
    assert client.put("/api/v1/admin/approvals/hr-requests", headers=adm_h, json={"user_id": str(named_uid)}).status_code == 200
    hr_claim = client.post(
        "/api/v1/me/reimbursements",
        headers=hr_h,
        data={"claim_type": "mobile_internet", "expense_date": today, "amount": "600", "business_purpose": "Net", "project_client": "Ops"},
        files=[("receipts", ("net.pdf", _pdf_bytes(), "application/pdf"))],
    ).json()
    assert client.post(f"/api/v1/reimbursements/{hr_claim['id']}/approve", headers=hr2_h, json={}).status_code == 403
    assert client.post(f"/api/v1/reimbursements/{hr_claim['id']}/approve", headers=named_h, json={}).json()["status"] == "manager_approved"


def test_e3_finance_verify_payroll_and_separate_payment(client):
    from decimal import Decimal as D

    from tests.test_payroll import _approve_all_salaries, _complete_run, _finance_and_director

    adm_code, _, _ = make_user(["super_admin"], name="Admin E3", email="adm.e3@example.com")
    hr_code, _, _ = make_user(["hr_admin"], name="HR E3", email="hr.e3@example.com")
    emp_code, _, emp_uid = make_user(["employee"], name="Esha E3", email="esha.e3@example.com")
    adm_h = auth(login(client, adm_code)["access_token"])
    hr_h = auth(login(client, hr_code)["access_token"])
    emp_h = auth(login(client, emp_code)["access_token"])
    fin_h, dir_h = _finance_and_director(client, adm_h)

    client.post("/api/v1/payroll/components/template", headers=hr_h)
    reimb_comp = client.post(
        "/api/v1/payroll/components",
        headers=hr_h,
        json={"name": "Reimbursement", "code": "REIMB", "kind": "earning", "method": "manual", "prorate": False},
    ).json()

    from sqlalchemy import select

    from app.models import Employee
    with SessionLocal() as db:
        emp_id = str(db.scalar(select(Employee.id).where(Employee.full_name == "Esha E3")))
    client.post(f"/api/v1/payroll/salaries/{emp_id}", headers=hr_h, json={"annual_ctc": 600000, "effective_from": "2024-01-01"})
    _approve_all_salaries(client, emp_id, dir_h)

    today = att.org_today()
    last_month = (today.replace(day=1) - timedelta(days=1)).replace(day=1).strftime("%Y-%m")
    two_months_ago = ((today.replace(day=1) - timedelta(days=1)).replace(day=1) - timedelta(days=1)).replace(day=1).strftime("%Y-%m")

    # Submit two claims and have HR (no-manager) approve them
    c1 = client.post(
        "/api/v1/me/reimbursements",
        headers=emp_h,
        data={"claim_type": "business_travel", "expense_date": today.isoformat(), "amount": "1500", "business_purpose": "Cab", "project_client": "A"},
        files=[("receipts", ("cab.pdf", _pdf_bytes(), "application/pdf"))],
    ).json()
    c2 = client.post(
        "/api/v1/me/reimbursements",
        headers=emp_h,
        data={"claim_type": "mobile_internet", "expense_date": today.isoformat(), "amount": "800", "business_purpose": "Wifi", "project_client": "B"},
        files=[("receipts", ("wifi.pdf", _pdf_bytes(), "application/pdf"))],
    ).json()
    client.post(f"/api/v1/reimbursements/{c1['id']}/approve", headers=hr_h, json={})
    client.post(f"/api/v1/reimbursements/{c2['id']}/approve", headers=hr_h, json={})

    # HR without payroll.verify cannot verify (403)
    assert client.post(
        f"/api/v1/finance/reimbursements/{c1['id']}/verify",
        headers=hr_h,
        json={"payout_mode": "separate", "payment_date": today.isoformat(), "bank_reference": "UTR-1"},
    ).status_code == 403

    # Separate payment requires date and reference
    assert client.post(
        f"/api/v1/finance/reimbursements/{c1['id']}/verify",
        headers=fin_h,
        json={"payout_mode": "separate"},
    ).status_code == 400

    # Lock two_months_ago run -> verifying for locked month refused (409)
    client.post(f"/api/v1/payroll/runs/{two_months_ago}", headers=hr_h)
    _complete_run(client, two_months_ago, hr_h, fin_h, dir_h)
    assert client.post(
        f"/api/v1/finance/reimbursements/{c1['id']}/verify",
        headers=fin_h,
        json={"payout_mode": "payroll", "payroll_month": two_months_ago, "payroll_component_id": reimb_comp["id"]},
    ).status_code == 409

    # Verify c1 through payroll (last_month) -> added to line & payslip, and becomes paid when run is paid
    v1 = client.post(
        f"/api/v1/finance/reimbursements/{c1['id']}/verify",
        headers=fin_h,
        json={"payout_mode": "payroll", "payroll_month": last_month, "payroll_component_id": reimb_comp["id"]},
    )
    assert v1.status_code == 200 and v1.json()["status"] == "verified"

    run = client.post(f"/api/v1/payroll/runs/{last_month}", headers=hr_h).json()
    line = next(x for x in run["lines"] if x["employee"]["id"] == emp_id)
    assert any(b["code"] == "REIMB" and D(b["amount"]) == D("1500") for b in line["breakdown"])
    _complete_run(client, last_month, hr_h, fin_h, dir_h)
    my_claims = {x["id"]: x for x in client.get("/api/v1/me/reimbursements", headers=emp_h).json()}
    assert my_claims[c1["id"]]["status"] == "paid"

    # Verify c2 as separate payment -> immediately paid
    v2 = client.post(
        f"/api/v1/finance/reimbursements/{c2['id']}/verify",
        headers=fin_h,
        json={"payout_mode": "separate", "payment_date": today.isoformat(), "bank_reference": "UTR-SEP-99"},
    )
    assert v2.status_code == 200 and v2.json()["status"] == "paid" and v2.json()["bank_reference"] == "UTR-SEP-99"


def test_e4_all_statuses_csv_no_amounts_in_emails_and_isolation(client):
    from app.services import email as email_service
    from tests.test_payroll import _finance_and_director

    adm_code, _, _ = make_user(["super_admin"], name="Admin E4", email="adm.e4@example.com")
    hr_code, _, _ = make_user(["hr_admin"], name="HR E4", email="hr.e4@example.com")
    e1_code, _, _ = make_user(["employee"], name="Esha E4", email="esha.e4@example.com")
    e2_code, _, _ = make_user(["employee"], name="Other E4", email="other.e4@example.com")
    adm_h = auth(login(client, adm_code)["access_token"])
    hr_h = auth(login(client, hr_code)["access_token"])
    e1_h = auth(login(client, e1_code)["access_token"])
    e2_h = auth(login(client, e2_code)["access_token"])
    fin_h, _ = _finance_and_director(client, adm_h)

    today = att.org_today().isoformat()
    email_service.OUTBOX.clear()

    def _submit(h, amt):
        return client.post(
            "/api/v1/me/reimbursements",
            headers=h,
            data={"claim_type": "client_meeting", "expense_date": today, "amount": amt, "business_purpose": "Lunch", "project_client": "Z"},
            files=[("receipts", ("bill.pdf", _pdf_bytes(), "application/pdf"))],
        ).json()

    # submitted -> withdrawn
    c_wd = _submit(e1_h, "1111")
    assert client.post(f"/api/v1/me/reimbursements/{c_wd['id']}/withdraw", headers=e1_h).json()["status"] == "withdrawn"

    # submitted -> rejected by HR (no manager)
    c_rej = _submit(e1_h, "2222")
    assert client.post(f"/api/v1/reimbursements/{c_rej['id']}/reject", headers=hr_h, json={"note": "Not allowed"}).json()["status"] == "rejected"

    # submitted -> manager_approved -> returned by Finance -> resubmitted -> manager_approved -> paid
    c_flow = _submit(e2_h, "3333")
    assert client.post(f"/api/v1/reimbursements/{c_flow['id']}/approve", headers=hr_h, json={}).json()["status"] == "manager_approved"
    assert client.post(f"/api/v1/finance/reimbursements/{c_flow['id']}/return", headers=fin_h, json={"note": "Blur"}).json()["status"] == "returned"
    assert client.put(
        f"/api/v1/me/reimbursements/{c_flow['id']}",
        headers=e2_h,
        data={"claim_type": "client_meeting", "expense_date": today, "amount": "3333", "business_purpose": "Lunch clear", "project_client": "Z"},
    ).json()["status"] == "submitted"
    assert client.post(f"/api/v1/reimbursements/{c_flow['id']}/approve", headers=hr_h, json={}).json()["status"] == "manager_approved"
    assert client.post(
        f"/api/v1/finance/reimbursements/{c_flow['id']}/verify",
        headers=fin_h,
        json={"payout_mode": "separate", "payment_date": today, "bank_reference": "UTR-44"},
    ).json()["status"] == "paid"

    # Employee sees only their own claims
    e1_list = client.get("/api/v1/me/reimbursements", headers=e1_h).json()
    assert {x["id"] for x in e1_list} == {c_wd["id"], c_rej["id"]}

    # HR sees all claims + CSV export
    assert len(client.get("/api/v1/hr/reimbursements", headers=hr_h).json()) == 3
    csv_res = client.get("/api/v1/hr/reimbursements/export.csv", headers=hr_h)
    assert csv_res.status_code == 200 and "Employee ID,Name,Type" in csv_res.text and "3333.00" in csv_res.text

    # Emails carry no amounts
    for msg in email_service.OUTBOX:
        body = msg.get("Text", "") + msg.get("Html", "") + msg.get("Subject", "")
        assert "1111" not in body and "2222" not in body and "3333" not in body and "₹" not in body


def test_e3_claim_verified_after_calc_blocks_submit_and_not_marked_paid_without_recalc(client):
    from decimal import Decimal as D

    from sqlalchemy import select

    from app.models import Employee
    from tests.test_payroll import _approve_all_salaries, _complete_run, _finance_and_director

    adm_code, _, _ = make_user(["super_admin"], name="Admin E3b", email="adm.e3b@example.com")
    hr_code, _, _ = make_user(["hr_admin"], name="HR E3b", email="hr.e3b@example.com")
    emp_code, _, _ = make_user(["employee"], name="Esha E3b", email="esha.e3b@example.com")
    adm_h = auth(login(client, adm_code)["access_token"])
    hr_h = auth(login(client, hr_code)["access_token"])
    emp_h = auth(login(client, emp_code)["access_token"])
    fin_h, dir_h = _finance_and_director(client, adm_h)

    client.post("/api/v1/payroll/components/template", headers=hr_h)
    reimb_comp = client.post(
        "/api/v1/payroll/components",
        headers=hr_h,
        json={"name": "Reimbursement", "code": "REIMB", "kind": "earning", "method": "manual", "prorate": False},
    ).json()
    with SessionLocal() as db:
        emp_id = str(db.scalar(select(Employee.id).where(Employee.full_name == "Esha E3b")))
    client.post(f"/api/v1/payroll/salaries/{emp_id}", headers=hr_h, json={"annual_ctc": 600000, "effective_from": "2024-01-01"})
    _approve_all_salaries(client, emp_id, dir_h)

    today = att.org_today()
    last_month = (today.replace(day=1) - timedelta(days=1)).replace(day=1).strftime("%Y-%m")

    c1 = client.post(
        "/api/v1/me/reimbursements",
        headers=emp_h,
        data={"claim_type": "business_travel", "expense_date": today.isoformat(), "amount": "1500", "business_purpose": "Cab", "project_client": "A"},
        files=[("receipts", ("cab.pdf", _pdf_bytes(), "application/pdf"))],
    ).json()
    assert client.post(f"/api/v1/reimbursements/{c1['id']}/approve", headers=hr_h, json={}).status_code == 200

    # HR starts & calculates last_month run BEFORE Finance verifies the claim
    assert client.post(f"/api/v1/payroll/runs/{last_month}", headers=hr_h).status_code == 201

    # Finance verifies c1 through payroll for last_month
    assert client.post(
        f"/api/v1/finance/reimbursements/{c1['id']}/verify",
        headers=fin_h,
        json={"payout_mode": "payroll", "payroll_month": last_month, "payroll_component_id": reimb_comp["id"]},
    ).status_code == 200

    # Submitting without recalculating is refused with 409
    stale = client.post(f"/api/v1/payroll/runs/{last_month}/submit", headers=hr_h)
    assert stale.status_code == 409
    assert "Something changed since this run was calculated. Recalculate first." in stale.text

    # Recalculate, then submit and pay -> c1 is paid and on the payslip once
    assert client.post(f"/api/v1/payroll/runs/{last_month}/recalculate", headers=hr_h).status_code == 200
    _complete_run(client, last_month, hr_h, fin_h, dir_h)

    claims = {x["id"]: x for x in client.get("/api/v1/me/reimbursements", headers=emp_h).json()}
    assert claims[c1["id"]]["status"] == "paid"

    slip1 = client.get(f"/api/v1/me/payslips/{last_month}", headers=emp_h).json()
    reimb_lines = [b for b in slip1["breakdown"] if b["code"] == "REIMB"]
    assert len(reimb_lines) == 1 and D(reimb_lines[0]["amount"]) == D("1500")
