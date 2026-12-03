"""Sign-in to Microsoft 365 SMTP with OAuth (SMTP_AUTH=microsoft).

The API is registered in Microsoft Entra as an app ("YUVA HRMS Mailer") with the
Office 365 Exchange Online permission SMTP.SendAsApp, and Exchange lets that app
send only from the mailbox in SMTP_USERNAME. Here the API swaps its client ID and
secret for a short-lived token (about an hour, client-credentials flow) and signs
in to smtp.office365.com with it (SASL XOAUTH2). No person signs in and no mailbox
password is stored. The token is kept in memory and fetched again shortly before
it runs out. It is never logged.
"""

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from app.core.config import Settings

TOKEN_URL = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
SCOPE = "https://outlook.office365.com/.default"
REFRESH_EARLY_SECONDS = 300  # fetch a new token 5 minutes before the old one runs out


class MicrosoftSignInError(RuntimeError):
    """Microsoft refused to give the app a token (wrong ID, wrong or expired secret, no consent)."""


_lock = threading.Lock()
_cached: dict[tuple[str, str], tuple[str, float]] = {}  # (tenant, client) -> (token, valid until)


def get_token(s: Settings) -> str:
    key = (s.ms_tenant_id or "", s.ms_client_id or "")
    with _lock:
        hit = _cached.get(key)
        if hit and hit[1] > time.monotonic():
            return hit[0]
        token, expires_in = _fetch(s)
        _cached[key] = (token, time.monotonic() + max(expires_in - REFRESH_EARLY_SECONDS, 60))
        return token


def forget_token() -> None:
    """Drop cached tokens, e.g. after the mail server refused one."""
    with _lock:
        _cached.clear()
        _graph_cached.clear()


def xoauth2(username: str, token: str) -> str:
    """The XOAUTH2 sign-in string; smtplib base64-encodes it."""
    return f"user={username}\x01auth=Bearer {token}\x01\x01"


def _fetch(s: Settings) -> tuple[str, int]:
    return request_token(s.ms_tenant_id, s.ms_client_id, s.ms_client_secret, SCOPE, s.smtp_timeout_seconds)


def request_token(tenant: str | None, client_id: str | None, client_secret: str | None, scope: str, timeout: int) -> tuple[str, int]:
    """Swap a client ID and secret for a short-lived token (client-credentials flow) for one Microsoft service."""
    body = urllib.parse.urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "scope": scope,
        "grant_type": "client_credentials",
    }).encode()
    url = TOKEN_URL.format(tenant=urllib.parse.quote(tenant or "", safe=""))
    request = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            detail = json.load(exc)
        except ValueError:
            detail = {}
        raise MicrosoftSignInError(_describe(detail) or f"HTTP {exc.code}") from None
    token = data.get("access_token")
    if not token:
        raise MicrosoftSignInError("Microsoft returned no token")
    return token, int(data.get("expires_in", 3600))


GRAPH_SCOPE = "https://graph.microsoft.com/.default"
_graph_cached: dict[tuple[str, str], tuple[str, float]] = {}  # (tenant, client) -> (token, valid until)


def get_graph_token(tenant: str | None, client_id: str | None, client_secret: str | None, timeout: int) -> str:
    """A Microsoft Graph token for SharePoint (same sign-in as the mail token, different service). Kept in memory, never logged."""
    key = (tenant or "", client_id or "")
    with _lock:
        hit = _graph_cached.get(key)
        if hit and hit[1] > time.monotonic():
            return hit[0]
        token, expires_in = request_token(tenant, client_id, client_secret, GRAPH_SCOPE, timeout)
        _graph_cached[key] = (token, time.monotonic() + max(expires_in - REFRESH_EARLY_SECONDS, 60))
        return token


def _describe(detail: dict) -> str:
    """First line of Microsoft's error, e.g. 'AADSTS7000215: Invalid client secret provided.'"""
    text = str(detail.get("error_description") or detail.get("error") or "")
    return text.splitlines()[0].strip() if text else ""
