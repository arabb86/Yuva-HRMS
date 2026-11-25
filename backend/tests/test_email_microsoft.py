"""Sending through Microsoft 365 with OAuth (SMTP_AUTH=microsoft), without contacting Microsoft.

A tiny SMTP server on localhost checks the XOAUTH2 sign-in; the token request is replaced.
"""

import base64
import io
import json
import socket
import threading
import urllib.error
from email.message import EmailMessage

import pytest

from app.core.config import Settings, get_settings
from app.mailtest import hint
from app.services import email as email_service
from app.services import ms_oauth

MAILBOX = "hr@yuva-ai.com"


class FakeSMTPServer:
    """Speaks just enough SMTP for smtplib: EHLO, AUTH XOAUTH2, MAIL, RCPT, DATA, QUIT."""

    def __init__(self, accept_token: str):
        self.accept_token = accept_token
        self.auth_strings: list[str] = []
        self.messages: list[str] = []
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen()
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn, conn.makefile("rb") as rf:
                def send(line: str, conn=conn):
                    conn.sendall((line + "\r\n").encode())

                send("220 fake ready")
                while line := rf.readline():
                    cmd = line.decode().rstrip("\r\n")
                    upper = cmd.upper()
                    if upper.startswith("EHLO"):
                        send("250-fake")
                        send("250 AUTH LOGIN XOAUTH2")
                    elif upper.startswith("AUTH XOAUTH2 "):
                        decoded = base64.b64decode(cmd.split(" ", 2)[2]).decode()
                        self.auth_strings.append(decoded)
                        if f"auth=Bearer {self.accept_token}\x01" in decoded:
                            send("235 2.7.0 Authentication successful")
                        else:  # Microsoft's way: a challenge with the reason, then 535 after the empty reply
                            send("334 " + base64.b64encode(b'{"status":"401"}').decode())
                            rf.readline()
                            send("535 5.7.3 Authentication unsuccessful")
                    elif upper.startswith(("MAIL", "RCPT", "RSET", "NOOP")):
                        send("250 OK")
                    elif upper == "DATA":
                        send("354 go ahead")
                        body = []
                        while (data := rf.readline()) not in (b".\r\n", b""):
                            body.append(data.decode())
                        self.messages.append("".join(body))
                        send("250 queued")
                    elif upper == "QUIT":
                        send("221 bye")
                        break
                    else:
                        send("500 unknown")

    def close(self):
        self.sock.close()


@pytest.fixture
def microsoft_settings(monkeypatch):
    server = FakeSMTPServer(accept_token="good-token")
    s = Settings(_env_file=None, email_backend="smtp", smtp_host="127.0.0.1", smtp_port=server.port,
                 smtp_auth="microsoft", smtp_username=MAILBOX, email_from=f"YUVA HR <{MAILBOX}>",
                 ms_tenant_id="tenant-1", ms_client_id="client-1", ms_client_secret="secret-1")
    monkeypatch.setattr(email_service, "get_settings", lambda: s)
    ms_oauth.forget_token()
    yield s, server
    ms_oauth.forget_token()
    server.close()


def _message() -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = f"YUVA HR <{MAILBOX}>"
    msg["To"] = "new.hire@gmail.com"
    msg["Subject"] = "Welcome"
    msg.set_content("Hello")
    return msg


def test_sends_with_a_token_and_no_password(microsoft_settings, monkeypatch):
    s, server = microsoft_settings
    calls = []
    monkeypatch.setattr(ms_oauth, "_fetch", lambda st: calls.append(st.ms_client_id) or ("good-token", 3600))

    email_service._send(_message())
    email_service._send(_message())

    assert server.auth_strings == [f"user={MAILBOX}\x01auth=Bearer good-token\x01\x01"] * 2
    assert len(server.messages) == 2 and "Subject: Welcome" in server.messages[0]
    assert calls == ["client-1"], "the token is reused until it nearly runs out"


def test_refused_token_is_dropped_so_the_retry_gets_a_new_one(microsoft_settings, monkeypatch):
    _, server = microsoft_settings
    tokens = iter([("stale-token", 3600), ("good-token", 3600)])
    monkeypatch.setattr(ms_oauth, "_fetch", lambda st: next(tokens))

    with pytest.raises(Exception, match="5.7.3"):
        email_service._send(_message())
    email_service._send(_message())

    assert len(server.messages) == 1
    assert "auth=Bearer good-token" in server.auth_strings[-1]


def test_token_is_fetched_again_shortly_before_it_runs_out(monkeypatch):
    s = Settings(_env_file=None, ms_tenant_id="t", ms_client_id="c", ms_client_secret="x")
    ms_oauth.forget_token()
    clock = [1000.0]
    monkeypatch.setattr(ms_oauth.time, "monotonic", lambda: clock[0])
    fetched = iter([("first", 3600), ("second", 3600)])
    monkeypatch.setattr(ms_oauth, "_fetch", lambda st: next(fetched))

    assert ms_oauth.get_token(s) == "first"
    clock[0] += 3600 - ms_oauth.REFRESH_EARLY_SECONDS - 1
    assert ms_oauth.get_token(s) == "first"
    clock[0] += 2
    assert ms_oauth.get_token(s) == "second"
    ms_oauth.forget_token()


def test_token_request_and_microsofts_error_in_plain_words(monkeypatch):
    s = Settings(_env_file=None, ms_tenant_id="tenant-1", ms_client_id="client-1", ms_client_secret="secret-1")
    seen = {}

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def ok(request, timeout):
        seen["url"], seen["body"] = request.full_url, request.data.decode()
        return Response(json.dumps({"access_token": "abc", "expires_in": 3599}).encode())

    monkeypatch.setattr(ms_oauth.urllib.request, "urlopen", ok)
    assert ms_oauth._fetch(s) == ("abc", 3599)
    assert seen["url"] == "https://login.microsoftonline.com/tenant-1/oauth2/v2.0/token"
    assert "grant_type=client_credentials" in seen["body"]
    assert "scope=https%3A%2F%2Foutlook.office365.com%2F.default" in seen["body"]

    def refused(request, timeout):
        body = json.dumps({"error": "invalid_client",
                           "error_description": "AADSTS7000215: Invalid client secret provided.\r\nTrace ID: 1"})
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, io.BytesIO(body.encode()))

    monkeypatch.setattr(ms_oauth.urllib.request, "urlopen", refused)
    with pytest.raises(ms_oauth.MicrosoftSignInError) as err:
        ms_oauth._fetch(s)
    assert str(err.value) == "AADSTS7000215: Invalid client secret provided."
    assert "secret-1" not in str(err.value)
    assert "Value (not the Secret ID)" in hint(str(err.value), "microsoft")


def test_microsoft_sign_in_needs_all_its_settings(monkeypatch):
    for key, value in {"EMAIL_BACKEND": "smtp", "SMTP_AUTH": "microsoft", "SMTP_USERNAME": MAILBOX,
                       "MS_TENANT_ID": "t", "MS_CLIENT_ID": ""}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("MS_CLIENT_SECRET", raising=False)
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="MS_CLIENT_ID, MS_CLIENT_SECRET"):
            get_settings()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_mailtest_explains_microsofts_smtp_errors():
    assert "Authenticated SMTP" in hint("(535, b'5.7.139 Authentication unsuccessful, SmtpClientAuthentication "
                                        "is disabled for the Mailbox')", "microsoft")
    assert "Add-MailboxPermission" in hint("(535, b'5.7.3 Authentication unsuccessful')", "microsoft")
    assert "App Password" in hint("(535, b'Username and Password not accepted')", "password")
