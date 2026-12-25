"""Phase 2: employee records, organisation lists, scoped access, documents, history."""

import pytest
from sqlalchemy import select, text

from app.core import storage
from app.core.db import SessionLocal, engine
from app.models import AuditLog, DocumentCategory, DocumentType, Employee, EmployeeDocument, OnboardingStatus, User
from app.schemas.employees import _mobile
from app.services import email as email_service
from app.services import employees as emp_service
from app.services.audit import RequestMeta
from tests.conftest import auth, login, make_user

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _hr(client):
    code, _, user_id = make_user(["hr_admin"], "Hema Rao", "hema@example.com")
    return auth(login(client, code)["access_token"]), user_id


def _org(client, h, kind, name):
    r = client.post(f"/api/v1/{kind}", headers=h, json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _employee(client, h, name, **extra):
    body = {"full_name": name, "personal_email": f"{name.split()[0].lower()}@example.com",
            "date_of_joining": "2026-11-02", "employment_type": "full_time", "skip_onboarding": True, "mobile": "9876543210", **extra}
    r = client.post("/api/v1/employees", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _employee_id_of(user_id):
    with SessionLocal() as db:
        return str(db.scalar(select(Employee.id).join(Employee.user).where(Employee.user.has(id=user_id))))


# ---------------------------------------------------------------- organisation lists

def test_org_lists_are_managed_by_hr_with_unique_names(client):
    h, _ = _hr(client)
    eng = _org(client, h, "departments", "Engineering")
    dup = client.post("/api/v1/departments", headers=h, json={"name": "  engineering "})
    assert dup.status_code == 409 and dup.json()["details"]["name"]
    _org(client, h, "locations", "Hyderabad office")
    r = client.patch(f"/api/v1/departments/{eng}", headers=h, json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert [d["name"] for d in client.get("/api/v1/departments", headers=h, params={"include_inactive": False}).json()] == []

    emp_code, _, _ = make_user(["employee"], "Plain Person")
    eh = auth(login(client, emp_code)["access_token"])
    assert client.get("/api/v1/departments", headers=eh).status_code == 403
    assert client.post("/api/v1/departments", headers=eh, json={"name": "Sales"}).status_code == 403


def test_inactive_department_cannot_be_assigned(client):
    h, _ = _hr(client)
    dep = _org(client, h, "departments", "Old team")
    client.patch(f"/api/v1/departments/{dep}", headers=h, json={"is_active": False})
    r = client.post("/api/v1/employees", headers=h, json={
        "full_name": "New Person", "personal_email": "new@example.com", "date_of_joining": "2026-11-02",
        "employment_type": "intern", "mobile": "9876543210", "department_id": dep})
    assert r.status_code == 400 and "department_id" in r.json()["details"]


def test_mobile_is_required_when_adding_someone(client):
    h, _ = _hr(client)
    base = {"full_name": "No Phone", "personal_email": "nophone@example.com", "date_of_joining": "2026-11-02",
            "employment_type": "full_time"}
    for extra in ({}, {"mobile": ""}, {"mobile": "   "}):
        r = client.post("/api/v1/employees", headers=h, json={**base, **extra})
        assert r.status_code in (400, 422) and "mobile" in r.json()["details"], r.text


def test_mobile_format_rules(client):
    # Accepted: 9876543210, +91 9876543210
    assert _mobile("9876543210") == "9876543210"
    assert _mobile("+91 9876543210") == "9876543210"
    assert _mobile("+919876543210") == "9876543210"
    assert _mobile("09876543210") == "9876543210"

    # Refused: 12345, 5876543210, 98765432101
    for bad in ("12345", "5876543210", "98765432101"):
        with pytest.raises(ValueError):
            _mobile(bad)


# ---------------------------------------------------------------- create and directory

def test_hr_adds_employee_with_employment_details_and_invite(client):
    h, _ = _hr(client)
    dep = _org(client, h, "departments", "Engineering")
    des = _org(client, h, "designations", "Software Engineer")
    loc = _org(client, h, "locations", "Hyderabad")
    _employee(client, h, "Lakshmi Iyer", department_id=dep)
    emp = _employee(client, h, "Arjun Mehta", department_id=dep, designation_id=des, location_id=loc,
                    work_email="arjun@yuva.example")

    assert emp["employee_id"] == "YIS0003"
    assert emp["department"]["name"] == "Engineering" and emp["designation"]["name"] == "Software Engineer"
    assert "manager" not in emp and "direct_reports" not in emp
    assert emp["employment_type"] == "full_time" and emp["has_login"] is True
    assert any(m["To"] == "arjun@example.com" for m in email_service.OUTBOX)

    listed = client.get("/api/v1/employees", headers=h, params={"department_id": dep, "sort": "name"}).json()
    assert [e["full_name"] for e in listed["items"]] == ["Arjun Mehta", "Lakshmi Iyer"]
    found = client.get("/api/v1/employees", headers=h, params={"q": "yuva.example"}).json()
    assert [e["employee_id"] for e in found["items"]] == ["YIS0003"]
    deps = client.get("/api/v1/departments", headers=h).json()
    assert deps[0]["employee_count"] == 2


# ---------------------------------------------------------------- scoped access

def test_each_role_sees_only_what_it_should(client):
    h, _ = _hr(client)
    admin_code, _, _ = make_user(["super_admin"], "Arun Sen", "arun@example.com")
    report = _employee(client, h, "Ritu Das")
    other = _employee(client, h, "Omar Khan")
    client.patch(f"/api/v1/employees/{report['id']}", headers=h,
                 json={"pan": "ABCDE1234F", "city": "Hyderabad", "postal_code": "500081", "date_of_birth": "1995-04-12"})

    # The System Admin doesn't see employee records.
    ah = auth(login(client, admin_code)["access_token"])
    assert client.get(f"/api/v1/employees/{report['id']}", headers=ah).status_code == 404
    assert client.get("/api/v1/employees", headers=ah).status_code == 403
    assert client.get(f"/api/v1/employees/{report['id']}/documents", headers=ah).status_code == 404

    full = client.get(f"/api/v1/employees/{report['id']}", headers=h).json()
    assert full["pan_masked"] == "XXXXX1234X" and full["address"]["city"] == "Hyderabad"
    assert full["viewer"]["can_edit_employment"] is True and full["viewer"]["can_view_history"] is True

    rh = auth(login(client, report["employee_id"], _temp_password_for(report["employee_id"]))["access_token"])
    client.post("/api/v1/auth/change-password", headers=rh,
                json={"current_password": _temp_password_for(report["employee_id"]), "new_password": "Ritu-new-pass42"})
    rh = auth(login(client, report["employee_id"], "Ritu-new-pass42")["access_token"])
    assert client.get("/api/v1/team", headers=rh).status_code == 404
    assert client.get(f"/api/v1/employees/{other['id']}", headers=rh).status_code == 404
    mine = client.get("/api/v1/me/profile", headers=rh).json()
    assert mine["viewer"]["relation"] == "self" and mine["pan_masked"] == "XXXXX1234X"
    assert mine["viewer"]["can_edit_employment"] is False and mine["viewer"]["can_view_history"] is False


def _temp_password_for(code: str) -> str:
    for msg in reversed(email_service.OUTBOX):
        body = msg.get_body(("plain",)).get_content()
        if f"(username): {code}" in body:
            return body.split("Temporary password: ")[1].split("\n")[0]
    raise AssertionError(f"no invite for {code}")


def _employee_session(client, h, name):
    emp = _employee(client, h, name)
    temp = _temp_password_for(emp["employee_id"])
    t = auth(login(client, emp["employee_id"], temp)["access_token"])
    client.post("/api/v1/auth/change-password", headers=t, json={"current_password": temp, "new_password": "Brand-new-pass42"})
    return emp, auth(login(client, emp["employee_id"], "Brand-new-pass42")["access_token"])


def test_employees_edit_only_their_own_contact_details(client):
    h, _ = _hr(client)
    emp, eh = _employee_session(client, h, "Sana Ali")
    r = client.patch("/api/v1/me/profile", headers=eh,
                     json={"mobile": "98765 43210", "city": "Pune", "postal_code": "411001", "full_name": "Hacked Name"})
    assert r.status_code == 200
    body = r.json()
    assert body["mobile"] == "9876543210" and body["address"]["city"] == "Pune"
    assert body["full_name"] == "Sana Ali"  # not a self-editable field: ignored
    assert client.patch(f"/api/v1/employees/{emp['id']}", headers=eh, json={"full_name": "X"}).status_code == 403
    bad_pin = client.patch("/api/v1/me/profile", headers=eh, json={"postal_code": "12345"})
    assert bad_pin.status_code == 400 and "postal_code" in bad_pin.json()["details"]

    ok = client.put(f"/api/v1/employees/{emp['id']}/emergency-contacts", headers=eh, json={"contacts": [
        {"name": "Imran Ali", "relationship": "Father", "phone": "+91 98480 22338"},
        {"name": "Zoya Ali", "relationship": "Sister", "phone": "9000000001"}]})
    assert ok.status_code == 200 and [c["name"] for c in ok.json()["emergency_contacts"]] == ["Imran Ali", "Zoya Ali"]
    too_many = client.put(f"/api/v1/employees/{emp['id']}/emergency-contacts", headers=eh,
                          json={"contacts": [{"name": f"P {i}x", "relationship": "Friend", "phone": "9000000001"} for i in range(4)]})
    assert too_many.status_code == 422


# ---------------------------------------------------------------- HR edits, PAN, history

def test_hr_edits_are_tracked_and_pan_is_encrypted(client):
    h, _ = _hr(client)
    dep = _org(client, h, "departments", "Finance")
    emp = _employee(client, h, "Kavya Reddy")
    r = client.patch(f"/api/v1/employees/{emp['id']}", headers=h,
                     json={"department_id": dep, "pan": "abcde1234f", "employment_type": "contract"})
    assert r.status_code == 200 and r.json()["pan_masked"] == "XXXXX1234X"

    with engine.connect() as conn:
        raw = conn.execute(text("select pan_encrypted from employees where id = :id"), {"id": emp["id"]}).scalar()
    assert raw and "ABCDE1234F" not in raw

    revealed = client.post(f"/api/v1/employees/{emp['id']}/pan/reveal", headers=h)
    assert revealed.json() == {"pan": "ABCDE1234F"} and revealed.headers["cache-control"] == "no-store"

    hist = client.get(f"/api/v1/employees/{emp['id']}/history", headers=h).json()
    actions = [i["action"] for i in hist["items"]]
    assert actions[:2] == ["employee.pan.viewed", "employee.updated"]
    changes = {c["field"]: c for c in hist["items"][1]["changes"]}
    assert changes["Department"]["after"] == "Finance"
    assert changes["Employment type"] == {"field": "Employment type", "before": "full time", "after": "contract"}
    assert changes["PAN"]["after"] == "XXXXX1234X"
    with SessionLocal() as db:
        assert "ABCDE1234F" not in str(db.scalars(select(AuditLog.details)).all())

    required = client.patch(f"/api/v1/employees/{emp['id']}", headers=h, json={"full_name": None})
    assert required.status_code == 400 and "full_name" in required.json()["details"]
    bad_pan = client.patch(f"/api/v1/employees/{emp['id']}", headers=h, json={"pan": "12345"})
    assert bad_pan.status_code == 422 and "pan" in bad_pan.json()["details"]


def test_hr_cannot_change_their_own_employment_details(client):
    h, hr_user = _hr(client)
    me = client.get("/api/v1/me/profile", headers=h).json()
    blocked = client.patch(f"/api/v1/employees/{me['id']}", headers=h, json={"employment_type": "consultant"})
    assert blocked.status_code == 403 and blocked.json()["code"] == "self_change_not_allowed"
    allowed = client.patch(f"/api/v1/employees/{me['id']}", headers=h, json={"mobile": "9123456789"})
    assert allowed.status_code == 200 and allowed.json()["viewer"]["can_edit_employment"] is False


# ---------------------------------------------------------------- documents

def _types():
    from app.seed import ensure_document_types
    with SessionLocal() as db:
        ensure_document_types(db)
        return {t.name: str(t.id) for t in db.scalars(select(DocumentType))}


def _audit(emp_id):
    with SessionLocal() as db:
        return set(db.scalars(select(AuditLog.action).where(AuditLog.entity_id == emp_id)).all())


def test_hr_requests_a_document_employee_uploads_hr_verifies(client):
    """15 Dec 2026: HR no longer uploads for an employee; they ask, the employee uploads, HR verifies."""
    h, _ = _hr(client)
    emp, eh = _employee_session(client, h, "Divya Menon")
    other, oh = _employee_session(client, h, "Farhan Qureshi")
    types = _types()
    url = f"/api/v1/employees/{emp['id']}"

    # HR can't upload on the employee's behalf any more.
    assert client.post(f"{url}/documents", headers=h, data={"category": "id_proof"},
                       files={"file": ("p.pdf", PDF, "application/pdf")}).status_code == 405

    # Only HR asks; the employee is emailed.
    body = {"document_type_id": types["PAN card"], "reason": "We need it for payroll."}
    assert client.post(f"{url}/document-requests", headers=eh, json=body).status_code == 403
    r = client.post(f"{url}/document-requests", headers=h, json=body)
    assert r.status_code == 201, r.text
    req = r.json()[0]
    assert req["status"] == "open" and req["title"] == "PAN card" and req["reason"] == "We need it for payroll."
    assert any(m["Subject"] == "Please upload your PAN card" and m["To"] == "divya@example.com" for m in email_service.OUTBOX)
    assert client.post(f"{url}/document-requests", headers=h, json=body).json()["code"] == "already_requested"
    assert client.post(f"{url}/document-requests", headers=h, json={**body, "reason": ""}).status_code == 422

    # The employee sees it; nobody else can upload against it.
    mine = client.get("/api/v1/me/document-requests", headers=eh).json()
    assert [m["id"] for m in mine] == [req["id"]]
    assert client.get(f"{url}/document-requests", headers=oh).status_code == 404
    assert client.post(f"/api/v1/me/document-requests/{req['id']}/upload", headers=oh,
                       files={"file": ("p.pdf", PDF, "application/pdf")}).status_code == 404
    fake = client.post(f"/api/v1/me/document-requests/{req['id']}/upload", headers=eh,
                       files={"file": ("x.pdf", b"MZ\x90 not a pdf", "application/pdf")})
    assert fake.status_code == 400 and fake.json()["code"] == "unsupported_file"
    up = client.post(f"/api/v1/me/document-requests/{req['id']}/upload", headers=eh,
                     files={"file": ("../../pan card.pdf", PDF, "application/pdf")})
    assert up.status_code == 200 and up.json()[0]["status"] == "uploaded"
    again = client.post(f"/api/v1/me/document-requests/{req['id']}/upload", headers=eh, files={"file": ("p.pdf", PDF, "application/pdf")})
    assert again.status_code == 409

    docs = client.get(f"{url}/documents", headers=h).json()
    doc = docs[0]
    assert doc["review_status"] == "pending" and doc["request_id"] == req["id"] and doc["original_filename"] == "pan card.pdf"
    assert client.get("/api/v1/dashboard/hr", headers=h).json()["document_requests"][0]["status"] == "uploaded"

    # Deleting a pending upload isn't the way: verify or reject it.
    assert client.request("DELETE", f"{url}/documents/{doc['id']}", headers=h, json={"reason": "Not needed"}).json()["code"] == "awaiting_review"

    # HR views (inline); only the employee downloads.
    v = client.get(f"{url}/documents/{doc['id']}/view", headers=h)
    assert v.status_code == 200 and v.content == PDF and v.headers["content-disposition"].startswith("inline")
    assert client.get(f"{url}/documents/{doc['id']}/download", headers=h).json()["code"] == "view_only"
    dl = client.get(f"{url}/documents/{doc['id']}/download", headers=eh)
    assert dl.status_code == 200 and dl.headers["content-disposition"].startswith("attachment")
    assert client.get(f"{url}/documents/{doc['id']}/view", headers=oh).status_code == 404

    # Employees can't review; HR verifies.
    assert client.post(f"{url}/document-requests/{req['id']}/review", headers=eh, json={"status": "verified"}).status_code == 403
    assert client.post(f"{url}/document-requests/{req['id']}/review", headers=h, json={"status": "verified"}).json() == []
    assert client.get(f"{url}/documents", headers=h).json()[0]["review_status"] == "verified"
    assert client.get("/api/v1/dashboard/hr", headers=h).json()["document_requests"] == []
    assert {"employee.document.requested", "employee.document.uploaded", "employee.document.viewed",
            "employee.document.downloaded", "employee.document.verified"} <= _audit(emp["id"])


def test_hr_delete_removes_the_file_and_asks_again_and_reject_sends_it_back(client):
    h, _ = _hr(client)
    emp, eh = _employee_session(client, h, "Gopal Iyer")
    types = _types()
    url = f"/api/v1/employees/{emp['id']}"
    req = client.post(f"{url}/document-requests", headers=h, json={"document_type_id": types["PAN card"], "reason": "Please add it."}).json()[0]
    client.post(f"/api/v1/me/document-requests/{req['id']}/upload", headers=eh, files={"file": ("p.pdf", PDF, "application/pdf")})
    client.post(f"{url}/document-requests/{req['id']}/review", headers=h, json={"status": "verified"})
    doc = client.get(f"{url}/documents", headers=h).json()[0]
    with SessionLocal() as db:
        key = db.get(EmployeeDocument, doc["id"]).storage_key
    assert storage.read(key) == PDF

    # A reason is required; the employee can't delete.
    assert client.request("DELETE", f"{url}/documents/{doc['id']}", headers=h, json={}).status_code == 422
    assert client.request("DELETE", f"{url}/documents/{doc['id']}", headers=eh, json={"reason": "mine"}).status_code == 403
    OUTBOX_BEFORE = len(email_service.OUTBOX)
    assert client.request("DELETE", f"{url}/documents/{doc['id']}", headers=h, json={"reason": "Scan is blurry."}).status_code == 204

    # Gone for good: no row, no file. A new request with HR's reason went out.
    assert client.get(f"{url}/documents", headers=h).json() == []
    with SessionLocal() as db:
        assert db.get(EmployeeDocument, doc["id"]) is None
    with pytest.raises(FileNotFoundError):
        storage.read(key)
    new = client.get("/api/v1/me/document-requests", headers=eh).json()
    assert len(new) == 1 and new[0]["reason"] == "Scan is blurry." and new[0]["status"] == "open"
    assert len(email_service.OUTBOX) == OUTBOX_BEFORE + 1

    # Reject: the upload is deleted and the request goes back with HR's note.
    client.post(f"/api/v1/me/document-requests/{new[0]['id']}/upload", headers=eh, files={"file": ("p.png", PNG, "image/png")})
    rid = new[0]["id"]
    assert client.post(f"{url}/document-requests/{rid}/review", headers=h, json={"status": "rejected"}).json()["code"] == "note_required"
    back = client.post(f"{url}/document-requests/{rid}/review", headers=h, json={"status": "rejected", "note": "Wrong card."}).json()
    assert back[0]["status"] == "open" and back[0]["reason"] == "Wrong card." and back[0]["document_id"] is None
    assert client.get(f"{url}/documents", headers=h).json() == []

    # Cancel only while waiting on the employee.
    assert client.post(f"{url}/document-requests/{rid}/cancel", headers=eh).status_code == 403
    assert client.post(f"{url}/document-requests/{rid}/cancel", headers=h).json() == []
    assert {"employee.document.deleted", "employee.document.rejected", "employee.document.request_cancelled"} <= _audit(emp["id"])


def test_system_letters_and_people_in_onboarding_are_protected(client):
    h, hr_user = _hr(client)
    emp, _ = _employee_session(client, h, "Hari Das")
    types = _types()
    url = f"/api/v1/employees/{emp['id']}"
    with SessionLocal() as db:
        e = db.get(Employee, emp["id"])
        hr = db.get(User, hr_user)
        letter = emp_service.upload_document(db, e, data=PDF, filename="offer.pdf", category=DocumentCategory.offer_letter,
                                             title="Offer letter", actor=hr, meta=RequestMeta(ip=None, user_agent=None))
        letter_id = str(letter.id)
    doc = client.get(f"{url}/documents", headers=h).json()[0]
    assert doc["system_letter"] is True
    assert client.request("DELETE", f"{url}/documents/{letter_id}", headers=h, json={"reason": "Test it"}).json()["code"] == "system_letter"

    # Someone still in onboarding: HR reviews on the onboarding page instead.
    with SessionLocal() as db:
        db.get(Employee, emp["id"]).onboarding_status = OnboardingStatus.in_progress
        db.commit()
    r = client.post(f"{url}/document-requests", headers=h, json={"document_type_id": types["PAN card"], "reason": "Please add it."})
    assert r.json()["code"] == "in_onboarding"


def test_hr_cannot_request_or_delete_their_own_documents(client):
    h, _ = _hr(client)
    types = _types()
    me = client.get("/api/v1/me/profile", headers=h).json()
    r = client.post(f"/api/v1/employees/{me['id']}/document-requests", headers=h,
                    json={"document_type_id": types["PAN card"], "reason": "For myself"})
    assert r.status_code == 403


def test_history_is_hr_only(client):
    h, _ = _hr(client)
    emp, eh = _employee_session(client, h, "Gita Pillai")
    assert client.get(f"/api/v1/employees/{emp['id']}/history", headers=h).status_code == 200
    assert client.get(f"/api/v1/employees/{emp['id']}/history", headers=eh).status_code == 403


def test_list_managers_returns_active_managers(client):
    h, _ = _hr(client)
    mgr_code, _, _ = make_user(["manager"], "Rohini Nair", "rohini@example.com")
    _employee(client, h, "Rizwana Khan")

    r = client.get("/api/v1/employees/managers", headers=h)
    assert r.status_code == 200, r.text
    codes = [m["employee_id"] for m in r.json()]
    assert mgr_code in codes
    assert len(codes) == 1
