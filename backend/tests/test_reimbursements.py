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
