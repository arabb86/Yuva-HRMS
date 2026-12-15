"""Letters in SharePoint (3 Dec 2026, phase 1): saving, reading, and stopping cleanly when SharePoint is down.

No real SharePoint is used. A fake Microsoft Graph stands in for it by replacing the one function that makes HTTP calls.
"""

import json
import urllib.parse
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core import sharepoint, storage
from app.core.config import Settings, get_settings
from app.core.db import SessionLocal
from app.models import AuditLog, Employee, EmployeeDocument, User
from app.models.employee import DocumentCategory
from app.services import email as email_service
from app.services import employees as emp_service
from app.services import ms_oauth
from tests.conftest import make_user
from tests.test_onboarding import (
    LETTER,
    PDF,
    _fill_everything,
    _hr,
    _new_hire,
    _set_signatory,
    _sign_in_first_time,
    _types,
    _upload_mandatory_docs,
    _verify_all_pending,
)

SITE = "https://contoso.sharepoint.com/sites/Yuva-HRMS"


class FakeGraph:
    """Just enough of Microsoft Graph: one site, one library called Documents, files kept in a dict."""

    def __init__(self, library="Documents"):
        self.files: dict[str, bytes] = {}
        self.calls: list[tuple[str, str, str | None]] = []  # (method, url, access token header)
        self.library = library
        self.down = False
        self.status_for_save: int | None = None

    @property
    def letters(self) -> dict[str, bytes]:
        """Only the files the HRMS saved for employees (the Templates folder holds the letterhead)."""
        return {p: b for p, b in self.files.items() if p.startswith("Employee-Docs/")}

    def __call__(self, s, method, url, *, token=None, data=None, content_type=None):
        self.calls.append((method, url, token))
        if self.down:
            raise sharepoint.SharePointError("couldn't reach SharePoint: timed out")
        g = sharepoint.GRAPH
        if url.startswith("https://download.example/"):
            name = urllib.parse.unquote(url.split("/", 3)[3])
            return (200, {}, self.files[name]) if name in self.files else (404, {}, b"")
        if url.startswith(f"{g}/sites/contoso.sharepoint.com:"):
            return 200, {}, json.dumps({"id": "contoso.sharepoint.com,site-1,web-1"}).encode()
        if url.startswith(f"{g}/sites/contoso.sharepoint.com,site-1,web-1/drives"):
            return 200, {}, json.dumps({"value": [{"id": "drive-1", "name": self.library}]}).encode()
        assert url.startswith(f"{g}/drives/drive-1/root:/"), url
        path = urllib.parse.unquote(url[len(f"{g}/drives/drive-1/root:/"):].split(":/content")[0])
        if method == "PUT":
            assert "conflictBehavior=fail" in url  # never overwrite
            if self.status_for_save:
                return self.status_for_save, {}, json.dumps({"error": {"code": "accessDenied"}}).encode()
            if path in self.files:
                return 409, {}, json.dumps({"error": {"code": "nameAlreadyExists"}}).encode()
            self.files[path] = data
            return 201, {}, b"{}"
        if method == "DELETE":
            if self.status_for_save:
                return self.status_for_save, {}, json.dumps({"error": {"code": "accessDenied"}}).encode()
            return (204, {}, b"") if self.files.pop(path, None) is not None else (404, {}, b"")
        if path not in self.files:
            return 404, {}, b""
        return 302, {"Location": f"https://download.example/{urllib.parse.quote(path)}"}, b""


@pytest.fixture
def graph(monkeypatch):
    g = FakeGraph()
    g.files["Templates/Yuva_Letter_Head.pdf"] = (Path(__file__).resolve().parents[1] / "app" / "assets" / "Yuva_Letter_Head.pdf").read_bytes()
    s = get_settings()
    monkeypatch.setattr(s, "sharepoint_enabled", True)
    monkeypatch.setattr(s, "sharepoint_site_url", SITE)
    monkeypatch.setattr(s, "ms_tenant_id", "tenant-1")
    monkeypatch.setattr(s, "ms_client_id", "client-1")
    monkeypatch.setattr(s, "ms_client_secret", "secret-never-logged")
    monkeypatch.setattr(sharepoint, "_call", g)
    monkeypatch.setattr(ms_oauth, "get_graph_token", lambda *a, **k: "graph-token")
    sharepoint._ids.clear()
    yield g
    sharepoint._ids.clear()


def _offer_ready(client):
    """A new hire who has submitted, with HR ready to release the offer letter."""
    h = _hr(client)
    _set_signatory(client, h)
    emp = _new_hire(client, h)
    eh = _sign_in_first_time(client, emp)
    _fill_everything(client, eh)
    _types(client, h)
    _upload_mandatory_docs(client, eh)
    assert client.post("/api/v1/onboarding/me/submit", headers=eh).status_code == 200
    _verify_all_pending(client, h, emp["id"])
    return h, eh, emp


# ---------------------------------------------------------------- the offer letter journey

def test_the_whole_onboarding_journey_is_saved_in_sharepoint(client, graph):
    h, eh, emp = _offer_ready(client)
    rel = client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER)
    assert rel.status_code == 200, rel.text
    letter_id = rel.json()["offer"]["letter_id"]
    code = emp["employee_id"]

    with SessionLocal() as db:
        docs = {d.title: d.storage_key for d in db.scalars(select(EmployeeDocument).where(EmployeeDocument.employee_id == uuid.UUID(emp["id"])))}
    offer_key = docs["Offer letter"]
    assert offer_key.startswith(f"sharepoint:Employee-Docs/{code}/Offer letter - {code} - ") and offer_key.endswith(".pdf")
    assert docs["PAN card"].startswith(f"sharepoint:Employee-Docs/{code}/PAN card - {code} - ")  # onboarding uploads too (4 Dec 2026)
    assert len(graph.letters) >= 2 and offer_key.removeprefix("sharepoint:") in graph.letters
    assert all(p.startswith(f"Employee-Docs/{code}/") for p in graph.letters)
    assert graph.letters[f"Employee-Docs/{code}/{offer_key.rsplit('/', 1)[1]}"].startswith(b"%PDF")

    # The email still carries the PDF, and the new hire reads the letter back through the API.
    mail = next(m for m in reversed(email_service.OUTBOX) if m["Subject"].startswith("Your offer letter"))
    assert [p for p in mail.iter_attachments() if p.get_content_type() == "application/pdf"]
    got = client.get(f"/api/v1/onboarding/me/documents/{letter_id}/download", headers=eh)
    assert got.status_code == 200 and got.content == graph.letters[offer_key.removeprefix("sharepoint:")]

    signed = client.post("/api/v1/onboarding/me/signed-offer", headers=eh, files={"file": ("signed.pdf", PDF, "application/pdf")})
    assert signed.status_code == 201, signed.text
    uploaded_titles = {p.split("/", 2)[2].split(" - ")[0] for p in graph.letters}
    assert {"Offer letter", "PAN card", "Signed offer letter"} <= uploaded_titles
    assert all(p.startswith(f"Employee-Docs/{code}/") for p in graph.letters)


def test_an_onboarding_upload_stops_when_sharepoint_is_down_and_can_be_repeated(client, graph):
    h = _hr(client)
    emp = _new_hire(client, h)
    eh = _sign_in_first_time(client, emp)
    _fill_everything(client, eh)
    pan = _types(client, h)["PAN card"]
    graph.down = True
    r = client.post("/api/v1/onboarding/me/documents", headers=eh, data={"document_type_id": pan},
                    files={"file": ("pan.pdf", PDF, "application/pdf")})
    assert r.status_code == 503 and r.json()["code"] == "storage_unavailable"
    with SessionLocal() as db:
        assert db.scalars(select(EmployeeDocument).where(EmployeeDocument.employee_id == uuid.UUID(emp["id"]))).first() is None
    assert graph.letters == {}  # nothing saved anywhere
    graph.down = False
    again = client.post("/api/v1/onboarding/me/documents", headers=eh, data={"document_type_id": pan},
                        files={"file": ("pan.pdf", PDF, "application/pdf")})
    assert again.status_code == 201
    (path,) = graph.letters
    assert path.startswith(f"Employee-Docs/{emp['employee_id']}/PAN card - {emp['employee_id']} - ")


def test_a_replaced_upload_keeps_the_old_file_and_gets_a_new_name(client, graph):
    h = _hr(client)
    emp = _new_hire(client, h)
    eh = _sign_in_first_time(client, emp)
    _fill_everything(client, eh)
    pan = _types(client, h)["PAN card"]
    for _ in range(2):
        assert client.post("/api/v1/onboarding/me/documents", headers=eh, data={"document_type_id": pan},
                           files={"file": ("pan.pdf", PDF, "application/pdf")}).status_code == 201
    names = sorted(p.rsplit("/", 1)[1] for p in graph.letters)
    assert len(names) == 2 and any(n.endswith(" (2).pdf") for n in names)  # nothing overwritten


def test_release_stops_when_sharepoint_is_down_and_can_be_repeated(client, graph):
    h, eh, emp = _offer_ready(client)
    letters_before = len(graph.letters)
    sent_before = len(email_service.OUTBOX)
    graph.down = True
    r = client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER)
    assert r.status_code == 503 and r.json()["code"] == "storage_unavailable"
    assert "nothing was saved or sent" in r.json()["message"]

    with SessionLocal() as db:
        e = db.get(Employee, uuid.UUID(emp["id"]))
        assert e.onboarding_status.value == "submitted" and e.offer_letter_id is None and e.offer_released_at is None
        assert db.scalars(select(EmployeeDocument).where(EmployeeDocument.category == DocumentCategory.offer_letter)).first() is None
        assert db.scalars(select(AuditLog).where(AuditLog.action == "onboarding.offer.released")).first() is None
    assert len(email_service.OUTBOX) == sent_before  # no email went out
    assert client.get("/api/v1/onboarding/me", headers=eh).json()["status"] == "submitted"

    graph.down = False  # SharePoint is back: HR just clicks again
    again = client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER)
    assert again.status_code == 200 and again.json()["status"] == "offer_released"
    assert len(graph.letters) == letters_before + 1 and len(email_service.OUTBOX) == sent_before + 1  # the offer letter was added


def test_reading_a_sharepoint_letter_while_it_is_down_says_try_again_not_missing(client, graph):
    h, eh, emp = _offer_ready(client)
    letter_id = client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER).json()["offer"]["letter_id"]
    graph.down = True
    r = client.get(f"/api/v1/onboarding/me/documents/{letter_id}/download", headers=eh)
    assert r.status_code == 503 and r.json()["code"] == "storage_unavailable"  # not 410 "no longer available"


def test_relieving_letters_also_go_to_sharepoint(client, graph):
    h = _hr(client)
    emp = _new_hire(client, h)
    with SessionLocal() as db:
        e = db.get(Employee, uuid.UUID(emp["id"]))
        actor = make_user(["hr_admin"], "Imran Shaikh")[2]
        doc = emp_service.upload_document(db, e, data=PDF, filename="x.pdf", category=DocumentCategory.exit_letter,
                                          title="Relieving and experience letter", actor=db.get(User, actor), meta=None)
        assert doc.storage_key.startswith(f"sharepoint:Employee-Docs/{e.employee_code}/Relieving and experience letter - ")


# ---------------------------------------------------------------- off, or letters saved before it was on

def test_nothing_changes_while_sharepoint_is_off(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "sharepoint_enabled", False)

    def boom(*a, **k):
        raise AssertionError("SharePoint must not be called while it is off")

    monkeypatch.setattr(sharepoint, "_call", boom)
    h, eh, emp = _offer_ready(client)
    assert client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=LETTER).status_code == 200
    with SessionLocal() as db:
        keys = [d.storage_key for d in db.scalars(select(EmployeeDocument).where(EmployeeDocument.employee_id == uuid.UUID(emp["id"])))]
    assert keys and not any(k.startswith("sharepoint:") for k in keys)  # letters and onboarding uploads alike


def test_letters_saved_on_the_server_still_open_after_sharepoint_is_switched_on(graph):
    key = storage.save(b"old letter", "employees/some-id", ".pdf")
    assert not key.startswith("sharepoint:") and storage.read(key) == b"old letter"
    assert not graph.calls  # reading it never touched SharePoint
    assert (Path(get_settings().file_storage_dir) / key).exists()


def test_hr_delete_removes_the_sharepoint_file_or_changes_nothing(graph):
    """15 Dec 2026: HR's Delete removes the file permanently. If SharePoint is down or refuses, nothing is deleted."""
    key = storage.save_employee_document(b"%PDF-1", local_prefix="employees/x", extension=".pdf", folder="YIS0001",
                                         filename="PAN card - YIS0001.pdf", content_type="application/pdf")
    graph.down = True
    with pytest.raises(storage.StorageUnavailable):
        storage.delete_permanently(key)
    graph.down = False
    graph.status_for_save = 403
    with pytest.raises(storage.StorageUnavailable):
        storage.delete_permanently(key)
    graph.status_for_save = None
    assert storage.read(key) == b"%PDF-1"
    storage.delete_permanently(key)
    assert graph.letters == {}
    storage.delete_permanently(key)  # already gone counts as deleted


def test_nothing_else_deletes_a_sharepoint_file(graph):
    key = storage.save_employee_document(b"%PDF-1", local_prefix="employees/x", extension=".pdf", folder="YIS0001",
                              filename="Offer letter - YIS0001.pdf", content_type="application/pdf")
    storage.delete(key)
    assert storage.read(key) == b"%PDF-1"
    assert [c for c in graph.calls if c[0] == "DELETE"] == []


# ---------------------------------------------------------------- the SharePoint client

def test_a_name_that_is_taken_gets_a_number_and_is_never_overwritten(graph):
    first = sharepoint.upload(b"one", folder="YIS0001", filename="Offer letter.pdf", content_type="application/pdf")
    second = sharepoint.upload(b"two", folder="YIS0001", filename="Offer letter.pdf", content_type="application/pdf")
    third = sharepoint.upload(b"three", folder="YIS0001", filename="Offer letter.pdf", content_type="application/pdf")
    assert (first, second, third) == ("Employee-Docs/YIS0001/Offer letter.pdf", "Employee-Docs/YIS0001/Offer letter (2).pdf",
                                      "Employee-Docs/YIS0001/Offer letter (3).pdf")
    assert sharepoint.download(first) == b"one" and sharepoint.download(second) == b"two"


def test_file_and_folder_names_are_made_safe():
    assert sharepoint.clean_name('A/B\\C:D*E?"F<G>H|I#J%K') == "A_B_C_D_E_F_G_H_I_J_K"
    assert sharepoint.clean_name("  ..name.. ") == "name" and sharepoint.clean_name("///") == "_" and sharepoint.clean_name("") == "file"


def test_the_download_address_never_gets_our_access_token(graph):
    p = sharepoint.upload(b"x", folder="YIS0001", filename="a.pdf", content_type="application/pdf")
    graph.calls.clear()
    assert sharepoint.download(p) == b"x"
    read, follow = graph.calls
    assert read[2] == "graph-token" and follow[1].startswith("https://download.example/") and follow[2] is None


def test_a_missing_file_is_reported_as_missing(graph):
    with pytest.raises(FileNotFoundError):
        sharepoint.download("Employee-Docs/YIS0001/nothing.pdf")


def test_refusals_become_one_clean_error_without_secrets(graph, caplog):
    graph.status_for_save = 403
    with pytest.raises(storage.StorageUnavailable) as e:
        storage.save_employee_document(b"x", local_prefix="employees/x", extension=".pdf", folder="YIS0001", filename="a.pdf",
                                       content_type="application/pdf")
    assert "403" in str(e.value) and "accessDenied" in str(e.value)
    assert "secret-never-logged" not in str(e.value) and "secret-never-logged" not in caplog.text


def test_wrong_library_name_is_a_clear_error(graph):
    graph.library = "Other library"
    with pytest.raises(sharepoint.SharePointError, match="no library called 'Documents'"):
        sharepoint.upload(b"x", folder="YIS0001", filename="a.pdf", content_type="application/pdf")


def test_microsoft_refusing_the_sign_in_stops_the_save(graph, monkeypatch):
    def refused(*a, **k):
        raise ms_oauth.MicrosoftSignInError("AADSTS7000215: Invalid client secret provided.")

    monkeypatch.setattr(ms_oauth, "get_graph_token", refused)
    with pytest.raises(storage.StorageUnavailable, match="refused the sign-in"):
        storage.save_employee_document(b"x", local_prefix="employees/x", extension=".pdf", folder="YIS0001", filename="a.pdf",
                                       content_type="application/pdf")


def test_unplugged_network_during_sign_in_stops_the_save(graph, monkeypatch):
    def offline(*a, **k):
        raise OSError("network unreachable")

    monkeypatch.setattr(ms_oauth, "get_graph_token", offline)
    with pytest.raises(storage.StorageUnavailable, match="couldn't reach Microsoft"):
        storage.save_employee_document(b"x", local_prefix="employees/x", extension=".pdf", folder="YIS0001", filename="a.pdf",
                                       content_type="application/pdf")


def test_the_graph_token_is_requested_for_graph_and_kept_until_shortly_before_it_runs_out(monkeypatch):
    ms_oauth.forget_token()
    seen = []
    monkeypatch.setattr(ms_oauth, "request_token", lambda t, c, sec, scope, timeout: seen.append(scope) or ("tok", 3600))
    assert ms_oauth.get_graph_token("t", "c", "s", 5) == "tok" and ms_oauth.get_graph_token("t", "c", "s", 5) == "tok"
    assert seen == ["https://graph.microsoft.com/.default"]  # asked once, then kept
    ms_oauth.forget_token()


# ---------------------------------------------------------------- settings

def test_turning_sharepoint_on_without_its_details_fails_at_start_up(monkeypatch):
    get_settings.cache_clear()
    try:
        for key, value in (("SHAREPOINT_ENABLED", "true"), ("SHAREPOINT_SITE_URL", ""), ("MS_TENANT_ID", ""), ("MS_CLIENT_ID", ""),
                           ("MS_CLIENT_SECRET", ""), ("SHAREPOINT_CLIENT_ID", ""), ("SHAREPOINT_CLIENT_SECRET", "")):
            monkeypatch.setenv(key, value)
        with pytest.raises(RuntimeError, match="SHAREPOINT_ENABLED needs SHAREPOINT_SITE_URL, MS_TENANT_ID"):
            get_settings()
        monkeypatch.setenv("SHAREPOINT_SITE_URL", SITE)
        monkeypatch.setenv("MS_TENANT_ID", "t")
        monkeypatch.setenv("SHAREPOINT_CLIENT_ID", "own-app")
        monkeypatch.setenv("SHAREPOINT_CLIENT_SECRET", "own-secret")  # a separate app is enough: no mail app needed
        assert get_settings().sharepoint_enabled is True
    finally:
        get_settings.cache_clear()


def test_sharepoint_is_off_by_default():
    s = Settings(_env_file=None)
    assert s.sharepoint_enabled is False and s.sharepoint_library == "Documents" and s.sharepoint_employee_folder == "Employee-Docs"
