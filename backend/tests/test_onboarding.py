"""Phase 3: onboarding from HR adding a new hire to the employee being verified and active."""

import io
import re
import struct
import zlib
from datetime import date, datetime, timedelta, timezone

from pypdf import PdfReader
from sqlalchemy import select

from app.core import storage
from app.core.db import SessionLocal
from app.models import AuditLog, Employee, EmployeeDocument
from app.seed import ensure_document_types
from app.services import email as email_service
from app.services import onboarding as onboarding_service
from tests.conftest import auth, login, make_user

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
# The offer letter HR writes (3 Dec 2026): the body of the preview and release requests.
LETTER = {"content": {"blocks": [{"type": "paragraph", "text": "Dear {{name}},"},
                                 {"type": "paragraph", "text": "We are pleased to offer you employment. Date: {{release_date}}."}]}}
NEW_PW = "Fresh-start-2026x"


def _make_png(width: int = 40, height: int = 16) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + b"\x11\x22\x33\xff" * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


SIGNATURE_PNG = _make_png()


def _pdf_streams_text(pdf_bytes: bytes) -> str:
    return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf_bytes)).pages)


def _set_signatory(client, h, name="Dr. Vikram Reddy", designation="Managing Director"):
    r = client.put(
        "/api/v1/onboarding/offer-signatory",
        headers=h,
        data={"director_name": name, "director_designation": designation},
        files={"signature": ("director-sig.png", SIGNATURE_PNG, "image/png")},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _hr(client):
    code, _, _ = make_user(["hr_admin"], "Hema Rao", "hema@example.com")
    return auth(login(client, code)["access_token"])


def _temp_password_for(code: str) -> str:
    for msg in reversed(email_service.OUTBOX):
        body = msg.get_body(("plain",)).get_content()
        if f"(username): {code}" in body:
            return body.split("Temporary password: ")[1].split("\n")[0]
    raise AssertionError(f"no invite for {code}")


def _manager_id(client) -> str:
    code, _, _ = make_user(["employee", "manager"], "Manoj Manager", "manoj.mgr@example.com")
    mt = auth(login(client, code)["access_token"])
    return client.get("/api/v1/me/profile", headers=mt).json()["id"]


def _set_salary(client, h, emp, ctc="600000"):
    """Salary effective from the joining date (HR can set it while the hire is still onboarding)."""
    r = client.post(f"/api/v1/payroll/salaries/{emp['id']}", headers=h,
                    json={"effective_from": emp["date_of_joining"], "annual_ctc": ctc})
    assert r.status_code == 201, r.text


def _new_hire(client, h, name="Neha Joshi", joining=None, reporting_manager_id=None):
    body = {
        "full_name": name, "personal_email": f"{name.split()[0].lower()}@example.com",
        "date_of_joining": (joining or date.today() + timedelta(days=10)).isoformat(),
        "employment_type": "full_time", "mobile": "9876543210",
    }
    if reporting_manager_id is not None:
        body["reporting_manager_id"] = reporting_manager_id
    r = client.post("/api/v1/employees", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _sign_in_first_time(client, emp):
    temp = _temp_password_for(emp["employee_id"])
    t = auth(login(client, emp["employee_id"], temp)["access_token"])
    r = client.post("/api/v1/auth/change-password", headers=t, json={"current_password": temp, "new_password": NEW_PW})
    assert r.status_code == 200, r.text
    return auth(r.json()["access_token"])


def _fill_everything(client, eh):
    r = client.patch("/api/v1/onboarding/me", headers=eh, json={
        "date_of_birth": "1998-07-21", "gender": "female", "pan": "abcde1234f", "mobile": "98765 43210",
        "address_line1": "12 MG Road", "city": "Bengaluru", "state": "Karnataka", "postal_code": "560001",
        "bank_account_number": "1234 5678 9012", "bank_ifsc": "hdfc0001234", "bank_name": "HDFC Bank"})
    assert r.status_code == 200, r.text
    r = client.put("/api/v1/onboarding/me/emergency-contacts", headers=eh,
                   json={"contacts": [{"name": "Ravi Joshi", "relationship": "Father", "phone": "9000000001"}]})
    assert r.status_code == 200, r.text
    return r.json()


def _types(client, h):
    with SessionLocal() as db:
        ensure_document_types(db)
    return {t["name"]: t["id"] for t in client.get("/api/v1/document-types", headers=h).json()}


def _upload_mandatory_docs(client, eh, exclude_names: set[str] | None = None):
    exclude = exclude_names or set()
    v = client.get("/api/v1/onboarding/me", headers=eh).json()
    for r in v["requirements"]:
        if r["type"]["is_mandatory"] and r["type"]["name"] not in exclude and r["status"] in ("missing", "rejected"):
            up = client.post(
                "/api/v1/onboarding/me/documents",
                headers=eh,
                data={"document_type_id": r["type"]["id"]},
                files={"file": (f"{r['type']['name'][:12]}.pdf", PDF, "application/pdf")},
            )
            assert up.status_code == 201, up.text
            v = up.json()
    return v


def _verify_all_pending(client, h, emp_id: str, exclude_doc_ids: set[str] | None = None):
    exclude = exclude_doc_ids or set()
    v = client.get(f"/api/v1/onboarding/{emp_id}", headers=h).json()
    for r in v["requirements"]:
        for d in r["documents"]:
            if d["review_status"] == "pending" and d["id"] not in exclude:
                res = client.post(
                    f"/api/v1/onboarding/{emp_id}/documents/{d['id']}/review",
                    headers=h,
                    json={"status": "verified"},
                )
                assert res.status_code == 200, res.text
                v = res.json()
    return v


# ---------------------------------------------------------------- the whole journey

def test_new_hire_completes_onboarding_and_hr_activates(client):
    h = _hr(client)
    _set_signatory(client, h)
    mgr_id = _manager_id(client)
    types = _types(client, h)
    client.patch(f"/api/v1/document-types/{types['PAN card']}", headers=h, json={"is_mandatory": True})
    emp = _new_hire(client, h, reporting_manager_id=mgr_id)
    assert emp["onboarding_status"] == "invited"

    eh = _sign_in_first_time(client, emp)
    view = client.get("/api/v1/onboarding/me", headers=eh).json()
    assert view["status"] == "in_progress" and view["editable"] is True and view["can_submit"] is False
    # HR already entered the mobile number, so the Contact step starts done.
    assert view["progress_done"] == 1 and view["progress_total"] == 6

    # Everything outside onboarding is closed until HR activates them.
    blocked = client.get("/api/v1/me/profile", headers=eh)
    assert blocked.status_code == 403 and blocked.json()["code"] == "onboarding_incomplete"
    assert client.get("/api/v1/me", headers=eh).json()["onboarding_status"] == "in_progress"

    view = _fill_everything(client, eh)
    assert view["employee"]["bank_account_masked"] == "XXXXXXXX9012" and view["employee"]["bank_ifsc"] == "HDFC0001234"
    early = client.post("/api/v1/onboarding/me/submit", headers=eh)
    assert early.status_code == 400 and "PAN card" in early.json()["details"]["onboarding"]

    # Upload all mandatory documents except PAN card first, then PAN card last.
    _upload_mandatory_docs(client, eh, exclude_names={"PAN card"})
    up = client.post("/api/v1/onboarding/me/documents", headers=eh, data={"document_type_id": types["PAN card"]},
                     files={"file": ("pan.pdf", PDF, "application/pdf")})
    assert up.status_code == 201, up.text
    pan_req = next(r for r in up.json()["requirements"] if r["type"]["name"] == "PAN card")
    assert pan_req["status"] == "pending"
    assert up.json()["can_submit"] is True

    sub = client.post("/api/v1/onboarding/me/submit", headers=eh)
    assert sub.status_code == 200 and sub.json()["status"] == "submitted" and sub.json()["editable"] is False
    assert client.patch("/api/v1/onboarding/me", headers=eh, json={"city": "Mysuru"}).status_code == 409

    # HR sees it waiting, can't activate until the documents are reviewed.
    listed = client.get("/api/v1/onboarding", headers=h, params={"status": "submitted"}).json()
    assert [e["employee_id"] for e in listed] == [emp["employee_id"]] and listed[0]["pending_documents"] >= 1
    assert client.get("/api/v1/onboarding/summary", headers=h).json()["submitted"] == 1
    no = client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER)
    assert no.status_code == 400 and "uploaded document" in no.json()["details"]["onboarding"]

    _verify_all_pending(client, h, emp["id"])
    ok = client.get(f"/api/v1/onboarding/{emp['id']}", headers=h)
    # A new hire isn't activated straight away: HR releases the offer letter first (19 Nov 2026).
    assert ok.json()["can_release_offer"] is True and ok.json()["can_activate"] is False and ok.json()["new_hire"] is True
    assert client.post(f"/api/v1/onboarding/{emp['id']}/activate", headers=h).status_code == 400
    preview = client.post(f"/api/v1/onboarding/{emp['id']}/offer-preview", headers=h, json=LETTER)
    assert preview.status_code == 200 and preview.content.startswith(b"%PDF")

    rel = client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER)
    assert rel.status_code == 200 and rel.json()["status"] == "offer_released" and rel.json()["offer"]["letter_id"]
    mail = next(m for m in reversed(email_service.OUTBOX) if m["Subject"].startswith("Your offer letter"))
    assert mail["To"] == "neha@example.com"
    att = [p for p in mail.iter_attachments() if p.get_content_type() == "application/pdf"]
    assert att and att[0].get_filename() == "Offer letter - Neha Joshi.pdf" and att[0].get_content().startswith(b"%PDF")

    # Still temporary and locked: onboarding page only, no changes.
    v = client.get("/api/v1/onboarding/me", headers=eh).json()
    assert v["status"] == "offer_released" and v["editable"] is False and v["can_upload_signed"] is True
    assert client.patch("/api/v1/onboarding/me", headers=eh, json={"city": "Mysuru"}).status_code == 409
    assert client.get("/api/v1/me/profile", headers=eh).status_code == 403
    letter = client.get(f"/api/v1/onboarding/me/documents/{v['offer']['letter_id']}/download", headers=eh)
    assert letter.status_code == 200 and letter.content.startswith(b"%PDF")

    bad_file = client.post("/api/v1/onboarding/me/signed-offer", headers=eh, files={"file": ("s.txt", b"not-a-valid-scan", "text/plain")})
    assert bad_file.status_code == 400
    up = client.post("/api/v1/onboarding/me/signed-offer", headers=eh, files={"file": ("signed.pdf", PDF, "application/pdf")})
    assert up.status_code == 201 and up.json()["status"] == "offer_signed" and up.json()["can_upload_signed"] is False
    assert client.get("/api/v1/onboarding/summary", headers=h).json()["offer_signed"] == 1
    # The list filters by the new statuses too (bug found 19 Nov 2026: the filter rejected them).
    signed = client.get("/api/v1/onboarding", headers=h, params={"status": "offer_signed"})
    assert signed.status_code == 200 and [i["full_name"] for i in signed.json()] == ["Neha Joshi"]
    assert client.get("/api/v1/onboarding", headers=h, params={"status": "offer_released"}).json() == []

    # HR sends the signed copy back once (say it wasn't signed), the new hire uploads again.
    back = client.post(f"/api/v1/onboarding/{emp['id']}/return-signed-offer", headers=h, json={"note": "The signature is missing."})
    assert back.status_code == 200 and back.json()["status"] == "offer_released" and back.json()["note"] == "The signature is missing."
    assert any(m["Subject"] == "Please upload your signed offer letter again" for m in email_service.OUTBOX)
    up = client.post("/api/v1/onboarding/me/signed-offer", headers=eh, files={"file": ("signed2.pdf", PDF, "application/pdf")})
    assert up.status_code == 201 and up.json()["offer"]["signed_filename"] == "signed2.pdf"

    assert client.get(f"/api/v1/onboarding/{emp['id']}", headers=h).json()["can_activate"] is False  # no salary yet
    _set_salary(client, h, emp)
    assert client.get(f"/api/v1/onboarding/{emp['id']}", headers=h).json()["can_activate"] is True
    done = client.post(f"/api/v1/onboarding/{emp['id']}/activate", headers=h)
    assert done.status_code == 200 and done.json()["status"] == "active"
    assert any(m["Subject"].startswith("Welcome to") and m["To"] == "neha@example.com" for m in email_service.OUTBOX)

    # Now a normal employee: full self-service, but onboarding fields are HR-only again.
    eh = auth(login(client, emp["employee_id"], NEW_PW)["access_token"])
    assert client.get("/api/v1/me/profile", headers=eh).status_code == 200
    assert client.patch("/api/v1/onboarding/me", headers=eh, json={"city": "Mysuru"}).status_code == 409
    hist = client.get(f"/api/v1/employees/{emp['id']}/history", headers=h).json()["items"]
    assert {"onboarding.submitted", "onboarding.document.verified", "onboarding.offer.released", "onboarding.offer.signed",
            "onboarding.offer.returned", "onboarding.completed"} <= {i["action"] for i in hist}


def test_hr_returns_with_note_and_rejected_documents_must_be_replaced(client):
    h = _hr(client)
    types = _types(client, h)
    emp = _new_hire(client, h)
    eh = _sign_in_first_time(client, emp)
    _fill_everything(client, eh)
    v = _upload_mandatory_docs(client, eh)
    doc_id = next(r for r in v["requirements"] if r["type"]["name"] == "Passport-size photograph")["documents"][0]["id"]
    client.post("/api/v1/onboarding/me/submit", headers=eh)

    no_note = client.post(f"/api/v1/onboarding/{emp['id']}/documents/{doc_id}/review", headers=h, json={"status": "rejected"})
    assert no_note.status_code == 400 and "note" in no_note.json()["details"]
    client.post(f"/api/v1/onboarding/{emp['id']}/documents/{doc_id}/review", headers=h,
                json={"status": "rejected", "note": "Photo is blurry"})
    ret = client.post(f"/api/v1/onboarding/{emp['id']}/return", headers=h, json={"note": "Please upload a clearer photo."})
    assert ret.json()["status"] == "returned"
    assert any("clearer photo" in m.get_body(("plain",)).get_content() for m in email_service.OUTBOX)

    mine = client.get("/api/v1/onboarding/me", headers=eh).json()
    assert mine["editable"] and mine["note"] == "Please upload a clearer photo."
    photo = next(r for r in mine["requirements"] if r["type"]["name"] == "Passport-size photograph")
    assert photo["status"] == "rejected" and photo["documents"][0]["review_note"] == "Photo is blurry"
    assert mine["can_submit"] is False  # a rejected mandatory document counts as missing
    client.post("/api/v1/onboarding/me/documents", headers=eh, data={"document_type_id": types["Passport-size photograph"]},
                files={"file": ("clear.pdf", PDF, "application/pdf")})
    assert client.post("/api/v1/onboarding/me/submit", headers=eh).json()["status"] == "submitted"


# ---------------------------------------------------------------- access rules

def test_onboarding_endpoints_are_scoped(client):
    h = _hr(client)
    _types(client, h)
    emp = _new_hire(client, h)
    eh = _sign_in_first_time(client, emp)
    other = _new_hire(client, h, "Vikram Rao")

    staff_code, _, _ = make_user(["employee"], "Plain Staff")
    sh = auth(login(client, staff_code)["access_token"])
    assert client.get("/api/v1/onboarding", headers=sh).status_code == 403
    assert client.get(f"/api/v1/onboarding/{emp['id']}", headers=eh).status_code == 403
    assert client.get(f"/api/v1/onboarding/{other['id']}", headers=sh).status_code == 403
    assert client.post(f"/api/v1/onboarding/{other['id']}/activate", headers=eh).status_code == 403
    assert client.post("/api/v1/document-types", headers=eh, json={"name": "Hacked"}).status_code == 403
    # A new hire can't sign in to onboarding until they set their own password.
    temp_only = auth(login(client, other["employee_id"], _temp_password_for(other["employee_id"]))["access_token"])
    assert client.get("/api/v1/onboarding/me", headers=temp_only).json()["code"] == "password_change_required"


def test_existing_staff_skip_onboarding_and_hr_can_flag_them(client):
    h = _hr(client)
    _types(client, h)
    r = client.post("/api/v1/employees", headers=h, json={
        "full_name": "Old Timer", "personal_email": "old@example.com", "date_of_joining": "2019-04-01",
        "employment_type": "full_time", "skip_onboarding": True, "mobile": "9876543210"})
    emp = r.json()
    assert emp["onboarding_status"] == "active"
    eh = _sign_in_first_time(client, emp)
    assert client.get("/api/v1/me/profile", headers=eh).status_code == 200

    flagged = client.post(f"/api/v1/onboarding/{emp['id']}/flag", headers=h, json={"note": "Please add your bank details."})
    assert flagged.status_code == 200 and flagged.json()["status"] == "in_progress" and flagged.json()["flagged_at"]
    assert any(m["Subject"].startswith("Please complete") for m in email_service.OUTBOX)
    assert client.get("/api/v1/me/profile", headers=eh).json()["code"] == "onboarding_incomplete"
    assert client.get("/api/v1/onboarding/me", headers=eh).json()["note"] == "Please add your bank details."
    again = client.post(f"/api/v1/onboarding/{emp['id']}/flag", headers=h, json={})
    assert again.status_code == 409


def test_hr_cannot_review_their_own_onboarding(client):
    h = _hr(client)
    me = client.get("/api/v1/me", headers=h).json()
    with SessionLocal() as db:
        emp_id = db.scalar(select(Employee.id).where(Employee.employee_code == me["employee_id"]))
    assert client.post(f"/api/v1/onboarding/{emp_id}/flag", headers=h, json={}).status_code == 403


# ---------------------------------------------------------------- the single reminder

def test_one_reminder_at_the_configured_offset(client):
    h = _hr(client)
    _types(client, h)
    assert client.get("/api/v1/onboarding/settings", headers=h).json() == {"reminder_offset_days": -2}
    assert client.put("/api/v1/onboarding/settings", headers=h, json={"reminder_offset_days": 99}).status_code == 422
    client.put("/api/v1/onboarding/settings", headers=h, json={"reminder_offset_days": -3})

    today = onboarding_service.org_today()
    due = _new_hire(client, h, "Due Soon", joining=today + timedelta(days=3))       # joining - 3 == today
    later = _new_hire(client, h, "Much Later", joining=today + timedelta(days=20))  # not yet
    email_service.OUTBOX.clear()

    with SessionLocal() as db:
        sent = onboarding_service.send_due_reminders(db, today)
    assert [e.message["To"] for e in sent] == ["due@example.com"]
    with SessionLocal() as db:
        assert onboarding_service.send_due_reminders(db, today) == []  # only ever one
        assert onboarding_service.send_due_reminders(db, today + timedelta(days=17))[0].message["To"] == "much@example.com"
        assert db.scalar(select(AuditLog.id).where(AuditLog.action == "onboarding.reminder.sent")) is not None

    view = client.get(f"/api/v1/onboarding/{due['id']}", headers=h).json()
    assert view["reminder_sent_at"] and view["reminder_due_on"] == (today).isoformat()
    assert client.get(f"/api/v1/onboarding/{later['id']}", headers=h).json()["reminder_sent_at"]


def test_bank_details_are_validated_and_encrypted(client):
    h = _hr(client)
    _types(client, h)
    emp = _new_hire(client, h)
    eh = _sign_in_first_time(client, emp)
    bad = client.patch("/api/v1/onboarding/me", headers=eh, json={"bank_ifsc": "HDFC1234", "bank_account_number": "12ab"})
    assert bad.status_code == 422 and {"bank_ifsc", "bank_account_number"} <= set(bad.json()["details"])
    _fill_everything(client, eh)
    with SessionLocal() as db:
        raw = db.scalar(select(Employee.bank_account_encrypted).where(Employee.id == emp["id"]))
    assert raw and "123456789012" not in raw
    revealed = client.post(f"/api/v1/employees/{emp['id']}/bank-account/reveal", headers=h).json()
    assert revealed == {"account_number": "123456789012"}


def test_new_hire_requires_at_least_three_days_notice(client):
    h = _hr(client)
    today = onboarding_service.org_today()
    for days_ahead in (0, 1, 2):
        r = client.post("/api/v1/employees", headers=h, json={
            "full_name": "Too Soon",
            "personal_email": f"soon{days_ahead}@example.com",
            "date_of_joining": (today + timedelta(days=days_ahead)).isoformat(),
            "employment_type": "full_time",
            "mobile": "9876543210",
        })
        assert r.status_code == 400, r.text
        body = r.json()
        assert body["code"] == "joining_too_soon"
        assert "3 days" in body["message"]
        assert "date_of_joining" in body["details"]

    ok = client.post("/api/v1/employees", headers=h, json={
        "full_name": "Three Days Away",
        "personal_email": "three@example.com",
        "date_of_joining": (today + timedelta(days=3)).isoformat(),
        "employment_type": "full_time",
        "mobile": "9876543210",
    })
    assert ok.status_code == 201, ok.text
    assert ok.json()["date_of_joining"] == (today + timedelta(days=3)).isoformat()


def test_director_signature_printed_on_offer_letter_pdf(client):
    h = _hr(client)
    _types(client, h)

    # Non-HR cannot view or set the Director's signature.
    emp_code, _, _ = make_user(["employee"], "Plain Staff", "plain@example.com")
    sh = auth(login(client, emp_code)["access_token"])
    assert client.get("/api/v1/onboarding/offer-signatory", headers=sh).status_code == 403
    assert client.put(
        "/api/v1/onboarding/offer-signatory",
        headers=sh,
        data={"director_name": "X", "director_designation": "Y"},
        files={"signature": ("sig.png", SIGNATURE_PNG, "image/png")},
    ).status_code == 403

    # Candidate 1 completes details and submits.
    emp1 = _new_hire(client, h, "Asha Nair")
    eh1 = _sign_in_first_time(client, emp1)
    _fill_everything(client, eh1)
    _upload_mandatory_docs(client, eh1)
    assert client.post("/api/v1/onboarding/me/submit", headers=eh1).status_code == 200
    _verify_all_pending(client, h, emp1["id"])

    # Until HR uploads the Director's signature once, offer release is blocked.
    before = client.get(f"/api/v1/onboarding/{emp1['id']}", headers=h).json()
    assert before["can_release_offer"] is False
    assert any("Director" in b for b in before["release_blockers"])
    assert client.post(f"/api/v1/onboarding/{emp1['id']}/release-offer", headers=h, json=LETTER).status_code == 400

    # HR uploads the Director's scanned signature once.
    sig = _set_signatory(client, h, name="Dr. Vikram Reddy", designation="Managing Director")
    assert sig == {"director_name": "Dr. Vikram Reddy", "director_designation": "Managing Director", "has_signature": True}
    fetched_sig = client.get("/api/v1/onboarding/offer-signatory/signature", headers=h)
    assert fetched_sig.status_code == 200 and fetched_sig.content == SIGNATURE_PNG
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog.id).where(AuditLog.action == "onboarding.offer_signatory.updated")) is not None

    # Release offer to Candidate 1 and check the emailed PDF contains name, designation, and signature image.
    rel1 = client.post(f"/api/v1/onboarding/{emp1['id']}/release-offer", headers=h, json=LETTER)
    assert rel1.status_code == 200, rel1.text
    mail1 = next(m for m in reversed(email_service.OUTBOX) if m["To"] == "asha@example.com" and m["Subject"].startswith("Your offer letter"))
    pdf1 = [p for p in mail1.iter_attachments() if p.get_content_type() == "application/pdf"][0].get_content()
    text1 = _pdf_streams_text(pdf1)
    assert "Dr. Vikram Reddy" in text1
    assert "Managing Director" in text1
    assert len(re.findall(rb"/Subtype\s*/Image", pdf1)) >= 2  # company mark + Director's signature image

    # Candidate 1 uploads a signed scanned PNG copy and HR can review it.
    scan = client.post("/api/v1/onboarding/me/signed-offer", headers=eh1,
                       files={"file": ("signed_scan.png", SIGNATURE_PNG, "image/png")})
    assert scan.status_code == 201 and scan.json()["status"] == "offer_signed"

    # Candidate 2 also receives the Director's signature automatically without HR uploading again.
    emp2 = _new_hire(client, h, "Rohan Verma")
    eh2 = _sign_in_first_time(client, emp2)
    _fill_everything(client, eh2)
    _upload_mandatory_docs(client, eh2)
    assert client.post("/api/v1/onboarding/me/submit", headers=eh2).status_code == 200
    _verify_all_pending(client, h, emp2["id"])
    assert client.post(f"/api/v1/onboarding/{emp2['id']}/release-offer", headers=h, json=LETTER).status_code == 200
    mail2 = next(m for m in reversed(email_service.OUTBOX) if m["To"] == "rohan@example.com" and m["Subject"].startswith("Your offer letter"))
    pdf2 = [p for p in mail2.iter_attachments() if p.get_content_type() == "application/pdf"][0].get_content()
    text2 = _pdf_streams_text(pdf2)
    assert "Dr. Vikram Reddy" in text2 and "Managing Director" in text2
    assert len(re.findall(rb"/Subtype\s*/Image", pdf2)) >= 2


def test_change_joining_date_voids_offer_and_cancel_closes_account(client):
    h = _hr(client)
    _set_signatory(client, h)
    _types(client, h)
    today = onboarding_service.org_today()

    # Non-HR cannot change joining date or cancel onboarding.
    emp_code, _, _ = make_user(["employee"], "Plain Staff", "plain@example.com")
    sh = auth(login(client, emp_code)["access_token"])

    emp = _new_hire(client, h, "Meera Kulkarni", joining=today + timedelta(days=5))
    eh = _sign_in_first_time(client, emp)
    _fill_everything(client, eh)
    _upload_mandatory_docs(client, eh)
    assert client.post("/api/v1/onboarding/me/submit", headers=eh).status_code == 200
    _verify_all_pending(client, h, emp["id"])
    assert client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER).status_code == 200
    assert client.post("/api/v1/onboarding/me/signed-offer", headers=eh,
                       files={"file": ("signed.pdf", PDF, "application/pdf")}).status_code == 201

    assert client.post(f"/api/v1/onboarding/{emp['id']}/change-joining-date", headers=sh,
                       json={"date_of_joining": (today + timedelta(days=12)).isoformat()}).status_code == 403
    assert client.post(f"/api/v1/onboarding/{emp['id']}/cancel", headers=sh,
                       json={"note": "Not authorized"}).status_code == 403

    # HR changes the joining date -> voids the old offer and signed copy; old signed copy can't be approved.
    new_joining = (today + timedelta(days=15)).isoformat()
    changed = client.post(
        f"/api/v1/onboarding/{emp['id']}/change-joining-date",
        headers=h,
        json={"date_of_joining": new_joining, "note": "Notice period extended"},
    )
    assert changed.status_code == 200, changed.text
    v = changed.json()
    assert v["employee"]["date_of_joining"] == new_joining
    assert v["status"] == "submitted"
    assert v["offer"] is None
    assert v["can_activate"] is False
    assert v["can_release_offer"] is True
    assert client.post(f"/api/v1/onboarding/{emp['id']}/activate", headers=h).status_code == 400

    # HR can issue a new offer letter with the new joining date for the candidate to sign again.
    rel2 = client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER)
    assert rel2.status_code == 200 and rel2.json()["status"] == "offer_released"
    assert client.post("/api/v1/onboarding/me/signed-offer", headers=eh,
                       files={"file": ("signed_new.pdf", PDF, "application/pdf")}).status_code == 201

    # Cancel onboarding requires a reason, closes the temporary account, and blocks sign-in and existing tokens.
    assert client.post(f"/api/v1/onboarding/{emp['id']}/cancel", headers=h, json={"note": "x"}).status_code == 422
    cancelled = client.post(
        f"/api/v1/onboarding/{emp['id']}/cancel",
        headers=h,
        json={"note": "Candidate declined offer to pursue higher studies"},
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["cancel_reason"] == "Candidate declined offer to pursue higher studies"

    # Existing session token no longer works, and login with password fails.
    assert client.get("/api/v1/onboarding/me", headers=eh).status_code == 401
    bad_login = client.post("/api/v1/auth/login", json={"employee_id": emp["employee_id"], "password": NEW_PW})
    assert bad_login.status_code == 401

    # Cancelled onboarding shows under status=cancelled and summary, not in active employee directory.
    assert client.get("/api/v1/onboarding/summary", headers=h).json()["cancelled"] == 1
    assert [i["id"] for i in client.get("/api/v1/onboarding", headers=h, params={"status": "cancelled"}).json()] == [emp["id"]]
    assert emp["id"] not in [e["id"] for e in client.get("/api/v1/employees", headers=h).json()["items"]]

    # Both actions are recorded in the audit log.
    with SessionLocal() as db:
        actions = {
            a.action
            for a in db.scalars(select(AuditLog).where(AuditLog.entity_type == "employee", AuditLog.entity_id == emp["id"])).all()
        }
    assert "onboarding.joining_date_changed" in actions
    assert "onboarding.cancelled" in actions


def test_reporting_manager_required_and_emailed_once_on_activation(client):
    h = _hr(client)
    _set_signatory(client, h)
    _types(client, h)
    mgr_id = _manager_id(client)
    dep = client.post("/api/v1/departments", headers=h, json={"name": "AI Engineering"}).json()["id"]
    des = client.post("/api/v1/designations", headers=h, json={"name": "ML Engineer"}).json()["id"]

    joining = onboarding_service.org_today() + timedelta(days=7)
    r = client.post("/api/v1/employees", headers=h, json={
        "full_name": "Kiran Rao",
        "personal_email": "kiran@example.com",
        "date_of_joining": joining.isoformat(),
        "employment_type": "full_time",
        "mobile": "9876543210",
        "department_id": dep,
        "designation_id": des,
    })
    assert r.status_code == 201, r.text
    emp = r.json()

    eh = _sign_in_first_time(client, emp)
    _fill_everything(client, eh)
    _upload_mandatory_docs(client, eh)
    assert client.post("/api/v1/onboarding/me/submit", headers=eh).status_code == 200
    _verify_all_pending(client, h, emp["id"])
    assert client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER).status_code == 200
    assert client.post("/api/v1/onboarding/me/signed-offer", headers=eh,
                       files={"file": ("signed.pdf", PDF, "application/pdf")}).status_code == 201

    # Without a reporting manager, Activate is blocked.
    v_blocked = client.get(f"/api/v1/onboarding/{emp['id']}", headers=h).json()
    assert v_blocked["can_activate"] is False
    assert any("reporting manager" in b.lower() for b in v_blocked["activate_blockers"])
    blocked_res = client.post(f"/api/v1/onboarding/{emp['id']}/activate", headers=h)
    assert blocked_res.status_code == 400
    assert "reporting manager" in blocked_res.json()["details"]["onboarding"].lower()

    # HR sets a reporting manager, then activates.
    assert client.patch(f"/api/v1/employees/{emp['id']}", headers=h, json={"reporting_manager_id": mgr_id}).status_code == 200
    _set_salary(client, h, emp)
    email_service.OUTBOX.clear()
    act = client.post(f"/api/v1/onboarding/{emp['id']}/activate", headers=h)
    assert act.status_code == 200, act.text
    assert act.json()["status"] == "active"

    mgr_emails = [m for m in email_service.OUTBOX if m["To"] == "manoj.mgr@example.com"]
    assert len(mgr_emails) == 1
    body = mgr_emails[0].get_body(("plain",)).get_content()
    assert "Kiran Rao" in body
    assert emp["employee_id"] in body
    assert "ML Engineer" in body
    assert "AI Engineering" in body
    assert joining.strftime("%d %b %Y") in body
    assert "Total experience:" in body


def test_salary_required_before_activation(client):
    h = _hr(client)
    _set_signatory(client, h)
    _types(client, h)
    mgr_id = _manager_id(client)
    emp = _new_hire(client, h, "Salary Check", reporting_manager_id=mgr_id)
    eh = _sign_in_first_time(client, emp)
    _fill_everything(client, eh)
    _upload_mandatory_docs(client, eh)
    assert client.post("/api/v1/onboarding/me/submit", headers=eh).status_code == 200
    _verify_all_pending(client, h, emp["id"])
    assert client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER).status_code == 200
    client.post("/api/v1/onboarding/me/signed-offer", headers=eh, files={"file": ("s.pdf", PDF, "application/pdf")})

    v = client.get(f"/api/v1/onboarding/{emp['id']}", headers=h).json()
    assert v["can_activate"] is False
    assert any("yearly CTC" in b for b in v["activate_blockers"])
    r = client.post(f"/api/v1/onboarding/{emp['id']}/activate", headers=h)
    assert r.status_code == 400 and "yearly CTC" in r.json()["details"]["onboarding"]

    # A salary dated after the joining date doesn't count yet.
    later = (date.fromisoformat(emp["date_of_joining"]) + timedelta(days=30)).isoformat()
    client.post(f"/api/v1/payroll/salaries/{emp['id']}", headers=h, json={"effective_from": later, "annual_ctc": "500000"})
    assert client.post(f"/api/v1/onboarding/{emp['id']}/activate", headers=h).status_code == 400

    # Set from the joining date (still in the future today): the blocker clears and activation works.
    _set_salary(client, h, emp)
    v = client.get(f"/api/v1/onboarding/{emp['id']}", headers=h).json()
    assert v["activate_blockers"] == [] and v["can_activate"] is True
    assert client.post(f"/api/v1/onboarding/{emp['id']}/activate", headers=h).status_code == 200


def test_training_and_bank_details_required_before_activation(client):
    h = _hr(client)
    _set_signatory(client, h)
    _types(client, h)
    mgr_id = _manager_id(client)

    # Create and publish a new-joiner training program.
    prog = client.post("/api/v1/training/programs", headers=h, json={"title": "POSH & Security", "for_new_joiners": True}).json()
    client.post(f"/api/v1/training/programs/{prog['id']}/steps", headers=h, json={"kind": "text", "title": "Read policy", "body": "Read carefully."})
    client.put(
        f"/api/v1/training/programs/{prog['id']}",
        headers=h,
        json={"title": "POSH & Security", "for_new_joiners": True, "status": "published"},
    )

    emp = _new_hire(client, h, "Sita Menon", reporting_manager_id=mgr_id)
    _set_salary(client, h, emp)
    eh = _sign_in_first_time(client, emp)
    _fill_everything(client, eh)
    _upload_mandatory_docs(client, eh)
    assert client.post("/api/v1/onboarding/me/submit", headers=eh).status_code == 200
    _verify_all_pending(client, h, emp["id"])
    assert client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER).status_code == 200

    # Uploading the signed offer assigns the new-joiner training right away.
    up = client.post("/api/v1/onboarding/me/signed-offer", headers=eh, files={"file": ("signed.pdf", PDF, "application/pdf")})
    assert up.status_code == 201, up.text

    # Temporary account can open and read the assigned training while still in offer_signed.
    mine = client.get("/api/v1/me/training", headers=eh)
    assert mine.status_code == 200 and len(mine.json()) == 1
    aid = mine.json()[0]["id"]
    step_id = client.get(f"/api/v1/me/training/{aid}", headers=eh).json()["steps"][0]["id"]

    # Clear bank details via HR edit to verify bank-missing blocker too.
    assert client.patch(f"/api/v1/employees/{emp['id']}", headers=h, json={"bank_ifsc": None, "bank_name": None}).status_code == 200

    # Activate is blocked while training is unfinished and bank details are missing, naming both.
    v_blocked = client.get(f"/api/v1/onboarding/{emp['id']}", headers=h).json()
    assert v_blocked["can_activate"] is False
    blockers_text = " ".join(v_blocked["activate_blockers"])
    assert "POSH & Security" in blockers_text
    assert "IFSC" in blockers_text and "Bank name" in blockers_text
    act_fail = client.post(f"/api/v1/onboarding/{emp['id']}/activate", headers=h)
    assert act_fail.status_code == 400
    assert "POSH & Security" in act_fail.json()["details"]["onboarding"]

    # Restore bank details; still blocked until training is finished.
    assert client.patch(f"/api/v1/employees/{emp['id']}", headers=h, json={"bank_ifsc": "HDFC0001234", "bank_name": "HDFC Bank"}).status_code == 200
    assert client.post(f"/api/v1/onboarding/{emp['id']}/activate", headers=h).status_code == 400

    # Temporary account completes the training step; now activation succeeds.
    tick = client.put(f"/api/v1/me/training/{aid}/steps/{step_id}", headers=eh, json={"done": True})
    assert tick.status_code == 200 and tick.json()["completed_at"] is not None
    act_ok = client.post(f"/api/v1/onboarding/{emp['id']}/activate", headers=h)
    assert act_ok.status_code == 200 and act_ok.json()["status"] == "active"


def test_probation_end_date_and_hr_reminder_seven_days_before(client):
    h = _hr(client)
    # "Already works here" employee gets no probation date and no HR reminder (even after joining-date edit).
    staff = client.post("/api/v1/employees", headers=h, json={
        "full_name": "Old Hand", "personal_email": "oldhand@example.com",
        "date_of_joining": "2027-01-15", "employment_type": "full_time", "skip_onboarding": True, "mobile": "9876543210",
    }).json()
    assert staff["probation_end_date"] is None
    staff_edit = client.patch(f"/api/v1/employees/{staff['id']}", headers=h, json={"date_of_joining": "2027-01-15"}).json()
    assert staff_edit["probation_end_date"] is None

    emp = _new_hire(client, h, "Aarav Mehta", joining=date(2027, 1, 15))
    assert emp["probation_end_date"] == "2027-04-15"

    # Profile also shows probation_end_date = 15 Apr 2027.
    profile = client.get(f"/api/v1/employees/{emp['id']}", headers=h).json()
    assert profile["probation_end_date"] == "2027-04-15"

    # Activate employee directly for probation job check.
    with SessionLocal() as db:
        row = db.get(Employee, emp["id"])
        row.onboarding_status = onboarding_service.OnboardingStatus.active
        row.onboarding_completed_at = onboarding_service._now()
        db.commit()

    # On 7 Apr 2027 (8 days before): no reminder yet.
    email_service.OUTBOX.clear()
    with SessionLocal() as db:
        assert onboarding_service.send_due_probation_reminders(db, date(2027, 4, 7)) == []

    # On 8 Apr 2027 (7 days before 15 Apr 2027): HR gets one email.
    with SessionLocal() as db:
        sent = onboarding_service.send_due_probation_reminders(db, date(2027, 4, 8))
    assert len(sent) == 1
    assert sent[0].message["To"] == "hema@example.com"
    assert "Aarav Mehta" in sent[0].message["Subject"]
    body = sent[0].message.get_body(("plain",)).get_content()
    assert "15 Apr 2027" in body

    # Running again on 8 Apr or 9 Apr does not send a duplicate email.
    with SessionLocal() as db:
        assert onboarding_service.send_due_probation_reminders(db, date(2027, 4, 8)) == []
        assert onboarding_service.send_due_probation_reminders(db, date(2027, 4, 9)) == []
        assert db.scalar(select(AuditLog.id).where(AuditLog.action == "onboarding.probation_reminder.sent")) is not None


def test_fresher_and_experienced_required_documents_and_address_differs(client):
    h = _hr(client)
    _set_signatory(client, h)
    mgr_id = _manager_id(client)
    types = _types(client, h)

    # Confirm the 14 required/optional types are seeded, without medical fitness or police verification.
    assert len(types) == 14
    assert not any("medical" in name.lower() or "police" in name.lower() for name in types)

    # 1. Fresher skips the three Experienced-only documents.
    fresher = client.post("/api/v1/employees", headers=h, json={
        "full_name": "Fresher Priya",
        "personal_email": "fresher.priya@example.com",
        "date_of_joining": (onboarding_service.org_today() + timedelta(days=5)).isoformat(),
        "employment_type": "full_time",
        "mobile": "9876543210",
        "reporting_manager_id": mgr_id,
        "is_fresher": True,
    }).json()
    ef = _sign_in_first_time(client, fresher)
    vf = _fill_everything(client, ef)
    req_names_fresher = {r["type"]["name"] for r in vf["requirements"]}
    exp_only = {
        "Previous company offer / appointment letter",
        "Previous company relieving and experience letter",
        "Last 3 months' payslips",
    }
    assert exp_only.isdisjoint(req_names_fresher)
    # Address proof is optional when address_differs_from_aadhaar is False.
    addr_req = next(r for r in vf["requirements"] if r["type"]["name"] == "Address proof (only if different from Aadhaar)")
    assert addr_req["type"]["is_mandatory"] is False

    _upload_mandatory_docs(client, ef)
    sub_f = client.post("/api/v1/onboarding/me/submit", headers=ef)
    assert sub_f.status_code == 200, sub_f.text

    # 2. Experienced hire must upload the three Experienced-only documents, and address proof when address differs.
    exp_emp = client.post("/api/v1/employees", headers=h, json={
        "full_name": "Experienced Raj",
        "personal_email": "exp.raj@example.com",
        "date_of_joining": (onboarding_service.org_today() + timedelta(days=5)).isoformat(),
        "employment_type": "full_time",
        "mobile": "9876543210",
        "reporting_manager_id": mgr_id,
        "is_fresher": False,
        "experience_years": 3,
        "experience_months": 6,
    }).json()
    _set_salary(client, h, exp_emp)
    ee = _sign_in_first_time(client, exp_emp)
    _fill_everything(client, ee)
    # Mark address as differing from Aadhaar -> Address proof becomes mandatory.
    ve = client.patch("/api/v1/onboarding/me", headers=ee, json={"address_differs_from_aadhaar": True}).json()
    addr_req = next(r for r in ve["requirements"] if r["type"]["name"] == "Address proof (only if different from Aadhaar)")
    assert addr_req["type"]["is_mandatory"] is True
    assert exp_only <= {r["type"]["name"] for r in ve["requirements"] if r["type"]["is_mandatory"]}

    # Uploading without the 3 Experienced-only docs blocks submission.
    _upload_mandatory_docs(client, ee, exclude_names=exp_only)
    bad_sub = client.post("/api/v1/onboarding/me/submit", headers=ee)
    assert bad_sub.status_code == 400
    assert "Last 3 months' payslips" in bad_sub.json()["details"]["onboarding"]

    # Upload the 3 Experienced-only docs -> submission succeeds, and manager activation email includes total experience.
    _upload_mandatory_docs(client, ee)
    assert client.post("/api/v1/onboarding/me/submit", headers=ee).status_code == 200
    _verify_all_pending(client, h, exp_emp["id"])
    assert client.post(f"/api/v1/onboarding/{exp_emp['id']}/release-offer", headers=h, json=LETTER).status_code == 200
    assert client.post("/api/v1/onboarding/me/signed-offer", headers=ee, files={"file": ("signed.pdf", PDF, "application/pdf")}).status_code == 201
    email_service.OUTBOX.clear()
    assert client.post(f"/api/v1/onboarding/{exp_emp['id']}/activate", headers=h).status_code == 200
    mgr_mail = next(m for m in email_service.OUTBOX if m["To"] == "manoj.mgr@example.com")
    assert "3 years, 6 months" in mgr_mail.get_body(("plain",)).get_content()


def test_cancelled_onboarding_warns_hr_at_day_5_and_deletes_docs_at_day_7(client):
    h = _hr(client)
    _types(client, h)
    emp = _new_hire(client, h, "Devika Nair", joining=date(2027, 3, 15))
    eh = _sign_in_first_time(client, emp)
    _fill_everything(client, eh)
    _upload_mandatory_docs(client, eh)
    assert client.post("/api/v1/onboarding/me/submit", headers=eh).status_code == 200

    # Cancel onboarding and pin onboarding_cancelled_at to 1 Mar 2027 (IST noon = 06:30 UTC).
    assert client.post(f"/api/v1/onboarding/{emp['id']}/cancel", headers=h, json={"note": "Joined another firm"}).status_code == 200
    with SessionLocal() as db:
        row = db.get(Employee, emp["id"])
        row.onboarding_cancelled_at = datetime(2027, 3, 1, 6, 30, tzinfo=timezone.utc)
        db.commit()
        keys = [d.storage_key for d in db.scalars(select(EmployeeDocument).where(EmployeeDocument.employee_id == emp["id"])).all()]
    assert len(keys) > 0
    for k in keys:
        assert storage.read(k) == PDF

    # On 5 Mar 2027 (4 days after cancel): no warning and no deletion yet.
    email_service.OUTBOX.clear()
    with SessionLocal() as db:
        warns, purged = onboarding_service.process_cancelled_onboarding_retention(db, date(2027, 3, 5))
    assert warns == [] and purged == 0

    # On 6 Mar 2027 (2 days before 8 Mar deletion): HR gets one warning email.
    with SessionLocal() as db:
        warns, purged = onboarding_service.process_cancelled_onboarding_retention(db, date(2027, 3, 6))
    assert len(warns) == 1 and purged == 0
    assert warns[0].message["To"] == "hema@example.com"
    assert emp["employee_id"] in warns[0].message["Subject"]
    assert "08 Mar 2027" in warns[0].message.get_body(("plain",)).get_content()

    # Running again on 6 Mar or 7 Mar does not re-warn or delete early.
    with SessionLocal() as db:
        assert onboarding_service.process_cancelled_onboarding_retention(db, date(2027, 3, 6)) == ([], 0)
        assert onboarding_service.process_cancelled_onboarding_retention(db, date(2027, 3, 7)) == ([], 0)

    # On 8 Mar 2027 (7 days after 1 Mar cancel): files are gone, record & Employee ID kept, deletion in audit log.
    with SessionLocal() as db:
        warns, purged = onboarding_service.process_cancelled_onboarding_retention(db, date(2027, 3, 8))
    assert warns == [] and purged == 1
    for k in keys:
        try:
            storage.read(k)
            raise AssertionError(f"expected {k} to be deleted")
        except FileNotFoundError:
            pass

    with SessionLocal() as db:
        kept = db.get(Employee, emp["id"])
        assert kept is not None
        assert kept.full_name == "Devika Nair"
        assert kept.employee_code == emp["employee_id"]
        assert kept.onboarding_cancel_reason == "Joined another firm"
        assert kept.onboarding_docs_purged_at is not None
        actions = {a.action for a in db.scalars(select(AuditLog).where(AuditLog.entity_type == "employee", AuditLog.entity_id == emp["id"])).all()}
        assert {"onboarding.documents.purge_warned", "onboarding.documents.purged"} <= actions

    # Next new hire gets the next sequential Employee ID; the cancelled Employee ID is never reused.
    nxt = _new_hire(client, h, "Next Candidate", joining=date(2027, 3, 20))
    assert nxt["employee_id"] != emp["employee_id"]


def test_flagged_existing_staff_cannot_be_cancelled_or_redated(client):
    h = _hr(client)
    orig_joining = date(2025, 4, 1)
    emp = client.post("/api/v1/employees", headers=h, json={
        "full_name": "Kiran Rao", "personal_email": "kiran@example.com", "date_of_joining": orig_joining.isoformat(),
        "employment_type": "full_time", "skip_onboarding": True, "mobile": "9876543210",
    }).json()
    _sign_in_first_time(client, emp)
    assert client.post(f"/api/v1/onboarding/{emp['id']}/flag", headers=h, json={"note": "Update bank"}).status_code == 200

    redate = client.post(f"/api/v1/onboarding/{emp['id']}/change-joining-date", headers=h,
                         json={"date_of_joining": (onboarding_service.org_today() + timedelta(days=5)).isoformat()})
    assert redate.status_code == 409

    cancel = client.post(f"/api/v1/onboarding/{emp['id']}/cancel", headers=h, json={"note": "Should not work"})
    assert cancel.status_code == 409

    after = client.get(f"/api/v1/onboarding/{emp['id']}", headers=h).json()
    assert after["status"] == "in_progress"
    assert after["employee"]["date_of_joining"] == orig_joining.isoformat()
    assert after["employee"]["employment_status"] == "active"


def test_three_day_notice_on_all_routes_and_current_staff_past_date(client):
    h = _hr(client)
    _set_signatory(client, h)
    _types(client, h)
    today = onboarding_service.org_today()

    emp = _new_hire(client, h, "Ritu Verma", joining=today + timedelta(days=5))
    eh = _sign_in_first_time(client, emp)
    _fill_everything(client, eh)
    _upload_mandatory_docs(client, eh)
    assert client.post("/api/v1/onboarding/me/submit", headers=eh).status_code == 200
    _verify_all_pending(client, h, emp["id"])
    assert client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER).status_code == 200

    too_soon = (today + timedelta(days=2)).isoformat()
    min_ok = (today + timedelta(days=3)).isoformat()
    later_ok = (today + timedelta(days=4)).isoformat()

    # Change joining date route refuses today+2 and accepts today+3.
    assert client.post(f"/api/v1/onboarding/{emp['id']}/change-joining-date", headers=h,
                       json={"date_of_joining": too_soon}).status_code == 400
    assert client.post(f"/api/v1/onboarding/{emp['id']}/change-joining-date", headers=h,
                       json={"date_of_joining": min_ok}).status_code == 200

    # Re-release offer, then test profile PATCH route: refuses today+2, accepts today+4, voids offer & notifies candidate.
    assert client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER).status_code == 200
    assert client.patch(f"/api/v1/employees/{emp['id']}", headers=h, json={"date_of_joining": too_soon}).status_code == 400
    patched = client.patch(f"/api/v1/employees/{emp['id']}", headers=h, json={"date_of_joining": later_ok})
    assert patched.status_code == 200 and patched.json()["date_of_joining"] == later_ok
    notes = client.get("/api/v1/notifications", headers=eh).json()
    assert any(n["kind"] == "onboarding_joining_date_changed" for n in notes)

    # Current employee's past joining date can still be edited.
    staff = client.post("/api/v1/employees", headers=h, json={
        "full_name": "Suresh Nair", "personal_email": "suresh@example.com",
        "date_of_joining": "2024-01-10", "employment_type": "full_time", "skip_onboarding": True, "mobile": "9876543210",
    }).json()
    past_edit = client.patch(f"/api/v1/employees/{staff['id']}", headers=h, json={"date_of_joining": "2023-12-01"})
    assert past_edit.status_code == 200 and past_edit.json()["date_of_joining"] == "2023-12-01"


def test_non_new_joiner_training_does_not_block_activation(client):
    h = _hr(client)
    _set_signatory(client, h)
    _types(client, h)
    mgr_id = _manager_id(client)

    # Published non-new-joiner course.
    extra = client.post("/api/v1/training/programs", headers=h, json={"title": "Optional Workshop", "for_new_joiners": False}).json()
    client.post(f"/api/v1/training/programs/{extra['id']}/steps", headers=h, json={"kind": "text", "title": "Read", "body": "Notes."})
    client.put(f"/api/v1/training/programs/{extra['id']}", headers=h,
               json={"title": "Optional Workshop", "for_new_joiners": False, "status": "published"})

    emp = _new_hire(client, h, "Ananya Das", reporting_manager_id=mgr_id)
    _set_salary(client, h, emp)
    eh = _sign_in_first_time(client, emp)
    _fill_everything(client, eh)
    _upload_mandatory_docs(client, eh)
    assert client.post("/api/v1/onboarding/me/submit", headers=eh).status_code == 200
    _verify_all_pending(client, h, emp["id"])
    assert client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER).status_code == 200
    assert client.post("/api/v1/onboarding/me/signed-offer", headers=eh,
                       files={"file": ("signed.pdf", PDF, "application/pdf")}).status_code == 201
    signed_doc_id = client.get(f"/api/v1/onboarding/{emp['id']}", headers=h).json()["offer"]["signed_id"]
    assert client.post(f"/api/v1/onboarding/{emp['id']}/documents/{signed_doc_id}/review",
                       headers=h, json={"status": "verified"}).status_code == 200

    # Assign the non-new-joiner course directly (source=person) and leave it unfinished.
    assert client.post(f"/api/v1/training/programs/{extra['id']}/assign", headers=h,
                       json={"employee_ids": [emp["id"]]}).status_code == 200

    act = client.post(f"/api/v1/onboarding/{emp['id']}/activate", headers=h)
    assert act.status_code == 200 and act.json()["status"] == "active"


def test_offer_signed_candidate_with_no_training_gets_assigned_on_view(client):
    h = _hr(client)
    _set_signatory(client, h)
    _types(client, h)
    mgr_id = _manager_id(client)

    prog = client.post("/api/v1/training/programs", headers=h, json={"title": "Code of Conduct", "for_new_joiners": True}).json()
    client.post(f"/api/v1/training/programs/{prog['id']}/steps", headers=h, json={"kind": "text", "title": "Read", "body": "Rules."})
    client.put(f"/api/v1/training/programs/{prog['id']}", headers=h,
               json={"title": "Code of Conduct", "for_new_joiners": True, "status": "published"})

    # Simulate a candidate already in offer_signed before new-joiner training existed.
    emp = _new_hire(client, h, "Dev Sharma", reporting_manager_id=mgr_id)
    _set_salary(client, h, emp)
    eh = _sign_in_first_time(client, emp)
    _fill_everything(client, eh)
    _upload_mandatory_docs(client, eh)
    with SessionLocal() as db:
        row = db.get(Employee, emp["id"])
        row.onboarding_status = onboarding_service.OnboardingStatus.offer_signed
        db.commit()

    # First view assigns the published new-joiner training and blocks activation until finished.
    v = client.get(f"/api/v1/onboarding/{emp['id']}", headers=h)
    assert v.status_code == 200
    assert v.json()["can_activate"] is False
    assert any("Code of Conduct" in b for b in v.json()["activate_blockers"])
    mine = client.get("/api/v1/me/training", headers=eh).json()
    assert [a["program"]["title"] for a in mine] == ["Code of Conduct"]


def test_cancelled_onboarding_warns_on_day_7_and_deletes_on_day_9_when_earlier_runs_missed(client):
    h = _hr(client)
    _types(client, h)
    emp = _new_hire(client, h, "Kavya Iyer", joining=date(2027, 4, 20))
    eh = _sign_in_first_time(client, emp)
    _fill_everything(client, eh)
    _upload_mandatory_docs(client, eh)

    cancel_ts = datetime(2027, 4, 1, 6, 0, tzinfo=timezone.utc)
    assert client.post(f"/api/v1/onboarding/{emp['id']}/cancel", headers=h, json={"note": "Withdrew"}).status_code == 200
    with SessionLocal() as db:
        row = db.get(Employee, emp["id"])
        row.onboarding_cancelled_at = cancel_ts
        db.commit()

    # Job first runs on day 7 (8 Apr): sends warning instead of deleting, and schedules purge for day 9 (10 Apr).
    with SessionLocal() as db:
        warns, purged = onboarding_service.process_cancelled_onboarding_retention(db, date(2027, 4, 8))
    assert len(warns) == 1 and purged == 0
    assert "10 Apr 2027" in warns[0].message.get_body(("plain",)).get_content()

    # Day 8 (9 Apr): still not deleted.
    with SessionLocal() as db:
        assert onboarding_service.process_cancelled_onboarding_retention(db, date(2027, 4, 9)) == ([], 0)

    # Day 9 (10 Apr): deleted 2 days after warning.
    with SessionLocal() as db:
        warns2, purged2 = onboarding_service.process_cancelled_onboarding_retention(db, date(2027, 4, 10))
    assert warns2 == [] and purged2 == 1
