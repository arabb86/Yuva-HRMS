"""Phase 2: the offer letter HR writes on the YUVA letterhead (3 Dec 2026): markers, drafts, saved starting texts,
the PDF, and releasing it. SharePoint is a fake Microsoft Graph, as in test_sharepoint_storage."""

import io
import uuid
from pathlib import Path

import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import AuditLog, Designation, Employee, EmployeeDocument, LetterText, OfferLetterDraft
from app.schemas.letters import LetterContent
from app.services import email as email_service
from app.services import letter_pdf
from tests.conftest import auth, login, make_user
from tests.test_onboarding import LETTER, _hr
from tests.test_sharepoint_storage import _offer_ready, graph  # noqa: F401  (the fixture comes from test_sharepoint_storage)

LETTERHEAD = (Path(__file__).resolve().parents[1] / "app" / "assets" / "Yuva_Letter_Head.pdf").read_bytes()


def _content(*blocks):
    return {"content": {"blocks": list(blocks)}}


def _para(text):
    return {"type": "paragraph", "text": text}


def _text_of(pdf: bytes) -> str:
    return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf)).pages)


def _give_role(emp_id: str, name="Software Engineer"):
    with SessionLocal() as db:
        d = Designation(name=name)
        db.add(d)
        db.flush()
        db.get(Employee, uuid.UUID(emp_id)).designation_id = d.id
        db.commit()


def _two_page_pdf() -> bytes:
    content = LetterContent.model_validate({"blocks": [_para("Annexure")] + [_para("Words go here. " * 40) for _ in range(8)]})
    pdf = letter_pdf.render(content, letterhead=LETTERHEAD)
    assert len(PdfReader(io.BytesIO(pdf)).pages) == 2
    return pdf


def _release(client, h, emp, body=None):
    return client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h, json=body or LETTER)


def _preview(client, h, emp, body):
    return client.post(f"/api/v1/onboarding/{emp['id']}/offer-preview", headers=h, json=body)


# ---------------------------------------------------------------- the PDF on the letterhead

def test_text_sits_on_the_letterhead_inside_its_clear_area_and_runs_to_more_pages():
    content = LetterContent.model_validate({"blocks": [{"type": "heading", "text": "Offer of employment"}]
                                            + [{"type": "paragraph", "text": f"Line number {i}. " + "Words go here. " * 12} for i in range(30)]})
    pdf = letter_pdf.render(content, letterhead=LETTERHEAD, title="t", author="YUVA")
    reader = PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) >= 2
    height = float(reader.pages[0].mediabox.height)
    for page in reader.pages:
        assert (float(page.mediabox.width), float(page.mediabox.height)) == (597.75, 841.5)  # the letterhead's own size
        assert "www.yuva-ai.com" in page.extract_text()  # the letterhead is on every page
        ys = []

        def visit(text, cm, tm, fd, fs, ys=ys):
            if text.strip().startswith(("Line number", "Words", "go here", "Offer")):
                ys.append(tm[4] * cm[1] + tm[5] * cm[3] + cm[5])  # the real height up the page

        page.extract_text(visitor_text=visit)
        assert ys and max(ys) < height - letter_pdf.HEADER_BOTTOM - letter_pdf.GAP + 1  # below the header band
        assert min(ys) > letter_pdf.FOOTER_HEIGHT + letter_pdf.GAP - 1  # above the footer band


def test_tables_bullets_and_bold_are_drawn_and_the_rupee_sign_is_printed_as_rs():
    content = LetterContent.model_validate({"blocks": [
        _para("Your CTC is **₹12,00,000** per annum."),
        {"type": "bullets", "items": ["Six months probation", "Ten to seven"]},
        {"type": "table", "header": True, "rows": [["Component", "Monthly (₹)"], ["Basic", "₹50,000"], ["HRA"]]}]})
    text = _text_of(letter_pdf.render(content, letterhead=LETTERHEAD))
    assert "Rs. 12,00,000" in text and "Monthly (Rs.)" in text and "Rs. 50,000" in text and "₹" not in text
    assert "Six months probation" in text and "HRA" in text  # a short table row is padded, not lost


def test_typed_markup_is_printed_as_text_not_run():
    content = LetterContent.model_validate({"blocks": [_para("A & B <b>not bold</b> <script>x</script>")]})
    assert "A & B <b>not bold</b> <script>x</script>" in _text_of(letter_pdf.render(content, letterhead=LETTERHEAD))


def test_a_letterhead_that_is_not_a_pdf_is_refused():
    with pytest.raises(letter_pdf.LetterheadError):
        letter_pdf.render(LetterContent.model_validate({"blocks": [_para("x")]}), letterhead=b"not a pdf")


def test_annexures_are_added_after_the_letter():
    content = LetterContent.model_validate({"blocks": [_para("Dear Neha")]})
    one = letter_pdf.render(content, letterhead=LETTERHEAD)
    two = letter_pdf.render(content, letterhead=LETTERHEAD, annexures=one)  # any PDF will do as stand-in annexures
    assert len(PdfReader(io.BytesIO(two)).pages) == 2


# ---------------------------------------------------------------- markers, preview and the checks

def test_markers_are_filled_in_for_the_candidate(client):
    h, eh, emp = _offer_ready(client)
    _give_role(emp["id"])
    body = _content(_para("Dear {{name}}, welcome as {{ Role }}. Joining {{joining_date}}. Issued {{release_date}}."))
    r = _preview(client, h, emp, body)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    text = " ".join(_text_of(r.content).split())
    assert "Dear Neha Joshi, welcome as Software Engineer." in text and "{{" not in text
    assert "Joining" in text and "Issued" in text


def test_a_marker_the_system_cannot_fill_stops_the_preview_and_release(client):
    h, eh, emp = _offer_ready(client)  # a new hire has no role yet
    body = _content(_para("Dear {{name}}, welcome as {{role}}."))
    r = _preview(client, h, emp, body)
    assert r.status_code == 400 and r.json()["code"] == "marker_value_missing" and "{{role}}" in r.json()["message"]
    sent = len(email_service.OUTBOX)
    assert _release(client, h, emp, body).json()["code"] == "marker_value_missing"
    assert len(email_service.OUTBOX) == sent
    view = client.get(f"/api/v1/onboarding/{emp['id']}/offer-letter", headers=h).json()
    assert view["markers"][1] == {"key": "role", "label": "Role", "value": None}
    _give_role(emp["id"])
    assert _release(client, h, emp, body).status_code == 200  # once the role is set it goes through


def test_an_unknown_marker_or_empty_or_unprintable_letter_is_refused_clearly(client):
    h, eh, emp = _offer_ready(client)
    unknown = _preview(client, h, emp, _content(_para("Dear {{nmae}},")))
    assert unknown.status_code == 400 and unknown.json()["code"] == "unknown_marker" and "{{nmae}}" in unknown.json()["message"]
    assert _preview(client, h, emp, _content(_para("   "))).json()["code"] == "empty_letter"
    assert _preview(client, h, emp, {"content": {"blocks": []}}).json()["code"] == "empty_letter"
    bad = _preview(client, h, emp, _content(_para("नमस्ते")))
    assert bad.status_code == 400 and bad.json()["code"] == "unprintable_text" and "न" in bad.json()["message"]


def test_the_letter_format_and_size_are_checked(client):
    h, eh, emp = _offer_ready(client)
    too_many = {"content": {"blocks": [{"type": "paragraph", "text": "x"}] * 201}}
    assert _preview(client, h, emp, too_many).status_code == 422
    mixed = _content({"type": "paragraph", "text": "x", "items": ["y"]})
    assert _preview(client, h, emp, mixed).status_code == 422
    wide = _content({"type": "table", "rows": [["a"] * 9]})
    assert _preview(client, h, emp, wide).status_code == 422
    assert _preview(client, h, emp, _content({"type": "unknown", "text": "x"})).status_code == 422
    big = _content(*[_para("x" * 3900) for _ in range(20)])
    assert _preview(client, h, emp, big).status_code == 422  # over 60,000 letters in all
    nul = _preview(client, h, emp, _content(_para("a\x00b")))
    assert nul.status_code == 200  # control characters are dropped, not stored or printed


# ---------------------------------------------------------------- drafts and saved starting texts

def test_the_draft_is_saved_and_comes_back(client):
    h, eh, emp = _offer_ready(client)
    url = f"/api/v1/onboarding/{emp['id']}"
    first = client.get(f"{url}/offer-letter", headers=h).json()
    assert first["draft"] is None and [m["key"] for m in first["markers"]] == ["name", "role", "joining_date", "release_date"]
    assert first["markers"][0]["value"] == "Neha Joshi"
    half = _content(_para("Dear {{name}}, half-written {{nmae}}"))  # a draft isn't checked: work in progress is fine
    saved = client.put(f"{url}/offer-letter-draft", headers=h, json=half)
    assert saved.status_code == 200 and saved.json()["updated_by"] == "Hema Rao"
    client.put(f"{url}/offer-letter-draft", headers=h, json=_content(_para("Second version")))
    back = client.get(f"{url}/offer-letter", headers=h).json()["draft"]
    assert back["content"]["blocks"][0]["text"] == "Second version"
    with SessionLocal() as db:
        assert len(db.scalars(select(OfferLetterDraft)).all()) == 1  # one draft per candidate, replaced each time


def test_starting_texts_are_saved_listed_and_never_changed_or_deleted(client):
    h = _hr(client)
    body = {"name": "Standard offer letter", "content": {"blocks": [_para("Dear {{name}}, welcome as {{role}}.")]}}
    r = client.post("/api/v1/letter-texts", headers=h, json=body)
    assert r.status_code == 201 and r.json()["created_by"] == "Hema Rao"
    text_id = r.json()["id"]
    assert [t["name"] for t in client.get("/api/v1/letter-texts", headers=h).json()] == ["Standard offer letter"]
    assert client.get(f"/api/v1/letter-texts/{text_id}", headers=h).json()["content"]["blocks"][0]["text"].startswith("Dear {{name}}")
    again = client.post("/api/v1/letter-texts", headers=h, json={**body, "name": "STANDARD OFFER LETTER"})
    assert again.status_code == 409 and again.json()["code"] == "name_taken"  # not overwritten, whatever the capitals
    assert client.put(f"/api/v1/letter-texts/{text_id}", headers=h, json=body).status_code == 405
    assert client.delete(f"/api/v1/letter-texts/{text_id}", headers=h).status_code == 405
    assert client.get(f"/api/v1/letter-texts/{uuid.uuid4()}", headers=h).status_code == 404
    with SessionLocal() as db:
        assert db.scalars(select(AuditLog).where(AuditLog.action == "letter_text.created")).one().details == {"name": "Standard offer letter"}


def test_a_starting_text_must_be_usable(client):
    h = _hr(client)
    post = lambda name, *blocks: client.post("/api/v1/letter-texts", headers=h, json={"name": name, "content": {"blocks": list(blocks)}})  # noqa: E731
    assert post("Empty one", _para(" ")).json()["code"] == "empty_letter"
    assert post("Typo one", _para("Dear {{nmae}}")).json()["code"] == "unknown_marker"
    assert post("Hindi one", _para("नमस्ते")).json()["code"] == "unprintable_text"
    assert post("ab", _para("x")).status_code == 422  # a name of at least 3 letters
    with SessionLocal() as db:
        assert db.scalars(select(LetterText)).all() == []


def test_only_hr_can_use_the_letter_editor_or_starting_texts(client):
    h, eh, emp = _offer_ready(client)
    mgr = auth(login(client, make_user(["manager"], "Mohan Rao")[0])["access_token"])
    base = f"/api/v1/onboarding/{emp['id']}"
    paths = [("get", f"{base}/offer-letter", None), ("put", f"{base}/offer-letter-draft", _content(_para("x"))),
             ("post", f"{base}/offer-preview", LETTER), ("post", f"{base}/release-offer", LETTER),
             ("get", "/api/v1/letter-texts", None), ("post", "/api/v1/letter-texts", {"name": "Mine", "content": LETTER["content"]})]
    for who in (eh, mgr, {}):
        for method, url, body in paths:
            r = getattr(client, method)(url, headers=who, **({"json": body} if body else {}))
            assert r.status_code in (401, 403), (method, url, r.status_code)
    with SessionLocal() as db:
        assert db.scalars(select(OfferLetterDraft)).all() == [] and db.scalars(select(LetterText)).all() == []


# ---------------------------------------------------------------- releasing it

def test_release_sends_the_letter_hr_wrote_and_it_matches_the_preview(client, graph):  # noqa: F811
    h, eh, emp = _offer_ready(client)
    _give_role(emp["id"])
    saved_text = {"name": "Standard offer letter", "content": {"blocks": [_para("Dear {{name}}, {{role}}.")]}}
    text = client.post("/api/v1/letter-texts", headers=h, json=saved_text).json()
    body = _content(_para("Dear {{name}}, welcome as {{role}}."), _para("Extra line HR added by hand."))
    url = f"/api/v1/onboarding/{emp['id']}"
    client.put(f"{url}/offer-letter-draft", headers=h, json={**body, "based_on_id": text["id"]})
    previewed = _text_of(_preview(client, h, emp, body).content)
    rel = _release(client, h, emp, body)
    assert rel.status_code == 200 and rel.json()["status"] == "offer_released"
    mail = next(m for m in reversed(email_service.OUTBOX) if m["Subject"].startswith("Your offer letter"))
    sent = next(p for p in mail.iter_attachments() if p.get_content_type() == "application/pdf").get_content()
    assert _text_of(sent) == previewed and "Dear Neha Joshi, welcome as Software Engineer." in " ".join(previewed.split())
    assert "Extra line HR added by hand." in previewed and "www.yuva-ai.com" in previewed  # on the letterhead
    (saved,) = (b for path, b in graph.letters.items() if "/Offer letter - " in path)
    assert _text_of(saved) == previewed  # the copy kept in SharePoint is the one that was emailed
    with SessionLocal() as db:
        event = db.scalars(select(AuditLog).where(AuditLog.action == "onboarding.offer.released")).one()
        assert event.details["starting_text"] == "Standard offer letter" and "welcome" not in str(event.details)  # not the letter's text


def test_the_letterhead_is_fetched_from_sharepoint_every_time(client, graph):  # noqa: F811
    h, eh, emp = _offer_ready(client)
    for _ in range(2):
        assert _preview(client, h, emp, LETTER).status_code == 200
    fetched = [c for c in graph.calls if c[0] == "GET" and c[1].startswith("https://graph.") and "Templates/Yuva_Letter_Head.pdf" in c[1]]
    assert len(fetched) == 2  # nothing is kept between previews, so a changed letterhead is used straight away


def test_release_stops_when_the_letterhead_cannot_be_fetched(client, graph):  # noqa: F811
    h, eh, emp = _offer_ready(client)
    sent = len(email_service.OUTBOX)
    graph.down = True
    r = _release(client, h, emp)
    assert r.status_code == 503 and r.json()["code"] == "storage_unavailable"
    graph.down = False
    del graph.files["Templates/Yuva_Letter_Head.pdf"]
    missing = _release(client, h, emp)
    assert missing.status_code == 409 and missing.json()["code"] == "template_missing" and "Yuva_Letter_Head.pdf" in missing.json()["message"]
    graph.files["Templates/Yuva_Letter_Head.pdf"] = b"this is not a pdf"
    assert _release(client, h, emp).json()["code"] == "template_invalid"
    with SessionLocal() as db:
        assert db.get(Employee, uuid.UUID(emp["id"])).offer_letter_id is None
        assert db.scalars(select(EmployeeDocument).where(EmployeeDocument.title == "Offer letter")).first() is None
    assert len(email_service.OUTBOX) == sent  # nothing sent
    assert not any("/Offer letter - " in path for path in graph.letters)  # and no letter saved
    graph.files["Templates/Yuva_Letter_Head.pdf"] = LETTERHEAD  # fixed in SharePoint: HR just clicks again
    assert _release(client, h, emp).status_code == 200


def test_annexures_are_added_only_when_a_file_is_named(client, graph, monkeypatch):  # noqa: F811
    h, eh, emp = _offer_ready(client)
    base = len(PdfReader(io.BytesIO(_preview(client, h, emp, LETTER).content)).pages)
    monkeypatch.setattr(get_settings(), "sharepoint_annexures_file", "Annexures.pdf")
    missing = _preview(client, h, emp, LETTER)
    assert missing.status_code == 409 and "Annexures.pdf" in missing.json()["message"]  # named but not there: stop, don't skip it
    graph.files["Templates/Annexures.pdf"] = _two_page_pdf()
    with_annex = PdfReader(io.BytesIO(_preview(client, h, emp, LETTER).content))
    assert len(with_annex.pages) == base + 2


def test_without_sharepoint_the_bundled_letterhead_is_used(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "sharepoint_enabled", False)
    from app.core import sharepoint

    monkeypatch.setattr(sharepoint, "_call", lambda *a, **k: (_ for _ in ()).throw(AssertionError("SharePoint must not be called")))
    h, eh, emp = _offer_ready(client)
    r = _preview(client, h, emp, LETTER)
    assert r.status_code == 200 and "www.yuva-ai.com" in _text_of(r.content)
    assert _release(client, h, emp).status_code == 200


def test_the_old_get_preview_is_gone_and_a_body_is_required(client):
    h, eh, emp = _offer_ready(client)
    assert client.get(f"/api/v1/onboarding/{emp['id']}/offer-preview", headers=h).status_code == 405
    assert client.post(f"/api/v1/onboarding/{emp['id']}/release-offer", headers=h).status_code == 422
