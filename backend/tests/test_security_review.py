"""Fixes from the 25 Nov 2026 security review (docs/DECISIONS.md has the rules).

#1/#2 sign-in and reset requests are limited per network address; #3 CSV exports are safe to open in Excel;
#4 oversized requests are refused before they're read; #5 an unknown Employee ID gets the same answers as a real
one; #6 signing out cancels the sign-in token at once; #7 the API sends CSP (and HSTS over HTTPS).
"""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.csv_safe import safe_cell
from app.main import app
from tests.conftest import PASSWORD, auth, login, make_user
from tests.test_timesheets import _entries, _setup, _workday


@pytest.fixture
def from_address(client):
    """A client with a real network address (the default test client has none, so per-address limits skip it)."""
    with TestClient(app, base_url="http://testserver", client=("203.0.113.7", 50000)) as c:
        yield c


def _fail(client, employee_id):
    return client.post("/api/v1/auth/login", json={"employee_id": employee_id, "password": "Wrong-password-1"})


def test_too_many_failed_sign_ins_from_one_address_are_stopped(from_address):
    client = from_address
    code, _, _ = make_user(["employee"], "Esha Nair", "esha@example.com")
    limit = get_settings().login_max_failures_per_address
    # Spread over many IDs, as someone trying a common password on every account would.
    for n in range(limit):
        assert _fail(client, f"YIS9{n:03d}").status_code in (401, 423)

    r = client.post("/api/v1/auth/login", json={"employee_id": code, "password": PASSWORD})
    assert r.status_code == 429 and r.json()["code"] == "too_many_attempts"
    # Esha's own account was never touched, so HR doesn't need to unlock anything.
    assert "Try again in" in r.json()["message"]


def test_an_unknown_employee_id_locks_like_a_real_one(client):
    code, _, _ = make_user(["employee"], "Esha Nair", "esha@example.com")
    n = get_settings().login_max_attempts  # 5 in the app; the tests use 3
    real = [_fail(client, code).json()["code"] for _ in range(n)]
    unknown = [_fail(client, "YIS9999").json()["code"] for _ in range(n)]
    assert real == unknown == ["invalid_credentials"] * (n - 1) + ["account_locked"]
    assert _fail(client, "YIS9999").json()["code"] == "account_locked"


def test_reset_requests_from_one_address_are_limited(from_address):
    client = from_address
    make_user(["employee"], "Esha Nair", "esha@example.com")
    limit = get_settings().reset_max_requests_per_address
    for n in range(limit):  # unknown IDs count too, and get the usual answer
        r = client.post("/api/v1/auth/forgot-password", json={"employee_id": f"YIS9{n:03d}"})
        assert r.status_code == 202
    r = client.post("/api/v1/auth/forgot-password", json={"employee_id": "YIS0001"})
    assert r.status_code == 429 and r.json()["code"] == "too_many_attempts"


def test_signing_out_cancels_the_sign_in_token_at_once(client):
    code, _, _ = make_user(["employee"], "Esha Nair", "esha@example.com")
    h = auth(login(client, code)["access_token"])
    assert client.get("/api/v1/me", headers=h).status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/me", headers=h).status_code == 401
    # Signing in again works as usual.
    assert client.get("/api/v1/me", headers=auth(login(client, code)["access_token"])).status_code == 200


def test_csv_cells_that_excel_would_run_are_made_plain_text():
    assert safe_cell('=HYPERLINK("http://evil.example","Click")') == '\'=HYPERLINK("http://evil.example","Click")'
    for risky in ("+1+1", "-cmd", "@SUM(A1)", "\tx", "\rx"):
        assert safe_cell(risky) == "'" + risky
    for fine in ("Checkout page", "-1.5", "+2", "1.00", 42, None):
        assert safe_cell(fine) == fine


def test_timesheet_export_is_safe_to_open_in_excel(client):
    s = _setup(client)
    day = _workday()
    body = _entries(s)
    body["entries"][0]["description"] = '=HYPERLINK("http://evil.example","Click for details")'
    assert client.put(f"/api/v1/me/timesheets/{day}", headers=s["emp"], json=body).status_code == 200
    assert client.post(f"/api/v1/me/timesheets/{day}/submit", headers=s["emp"]).status_code == 200
    csv_text = client.get("/api/v1/timesheets/entries.csv", headers=s["hr"], params={"month": day.strftime("%Y-%m")}).text
    assert '"\'=HYPERLINK(' in csv_text
    assert ',=HYPERLINK(' not in csv_text and ',"=HYPERLINK(' not in csv_text


def test_oversized_requests_are_refused_before_reading(client):
    code, _, _ = make_user(["employee"], "Esha Nair", "esha@example.com")
    h = auth(login(client, code)["access_token"])
    too_big = (get_settings().max_upload_mb + 2) * 1024 * 1024
    r = client.post("/api/v1/onboarding/me/documents", headers={**h, "content-length": str(too_big)}, content=b"x")
    assert r.status_code == 413 and r.json()["code"] == "file_too_large"


def test_api_sends_safety_headers(client):
    r = client.get("/api/health")
    assert r.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert r.headers["x-frame-options"] == "DENY" and r.headers["x-content-type-options"] == "nosniff"
    # Locally there's no HTTPS, so no HSTS; it's sent once COOKIE_SECURE is on (always in production).
    assert "strict-transport-security" not in r.headers
