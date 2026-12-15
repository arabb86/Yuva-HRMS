"""Letters in SharePoint, through Microsoft Graph (3 Dec 2026).

The API signs in as an app registered in Microsoft Entra with the Graph permission Sites.Selected, granted on one
SharePoint site (see SHAREPOINT_* in app/core/config.py). Only two things happen here: a file is saved into the
site's document library, and a saved file is read back. Nothing is overwritten. The only deletion is delete(), used
when HR deletes an employee's document and asks for a new one (decided 15 Dec 2026).

Every call can fail because SharePoint is down, slow or refusing the app. That is one error, SharePointError, so
callers can stop cleanly: nothing is saved, emailed or marked as released.
"""

import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request

from app.core.config import Settings, get_settings
from app.services import ms_oauth

log = logging.getLogger(__name__)

GRAPH = "https://graph.microsoft.com/v1.0"
MAX_NAME_TRIES = 20  # "Offer letter - YIS0001 - 2026-12-03 (2).pdf" and so on, when a name is already taken

_ids: dict[tuple[str, str], tuple[str, str]] = {}  # (site address, library) -> (site id, drive id)


class SharePointError(RuntimeError):
    """SharePoint couldn't be reached, or refused the request. The message is safe to log (no secrets)."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Graph answers a file read with a redirect to a pre-signed download address. Following it by hand keeps our
    access token from being sent to that other address."""

    def redirect_request(self, *args, **kwargs):
        return None


def _token(s: Settings) -> str:
    tenant = s.ms_tenant_id
    client = s.sharepoint_client_id or s.ms_client_id
    secret = s.sharepoint_client_secret or s.ms_client_secret
    if not (s.sharepoint_site_url and tenant and client and secret):
        raise SharePointError("SharePoint isn't set up (site address or sign-in details missing)")
    try:
        return ms_oauth.get_graph_token(tenant, client, secret, s.sharepoint_timeout_seconds)
    except ms_oauth.MicrosoftSignInError as exc:
        raise SharePointError(f"Microsoft refused the sign-in: {exc}") from None
    except OSError as exc:
        raise SharePointError(f"couldn't reach Microsoft sign-in: {exc}") from None


def _call(s: Settings, method: str, url: str, *, token: str | None = None, data: bytes | None = None,
          content_type: str | None = None) -> tuple[int, dict[str, str], bytes]:
    """One HTTP call. Returns (status, headers, body) for any answer from the server, even an error status."""
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=s.sharepoint_timeout_seconds) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()
    except OSError as exc:  # URLError, timeouts, connection resets
        raise SharePointError(f"couldn't reach SharePoint: {exc}") from None


def _fail(what: str, status: int, body: bytes) -> SharePointError:
    code = ""
    try:
        code = str(json.loads(body).get("error", {}).get("code", ""))
    except (ValueError, AttributeError):
        pass
    log.warning("SharePoint %s failed: HTTP %s %s", what, status, code)
    return SharePointError(f"SharePoint refused {what} (HTTP {status}{' ' + code if code else ''})")


def _json(s: Settings, token: str, what: str, url: str) -> dict:
    status, _, body = _call(s, "GET", url, token=token)
    if status != 200:
        raise _fail(what, status, body)
    try:
        return json.loads(body)
    except ValueError:
        raise SharePointError(f"SharePoint sent an unreadable answer when {what}") from None


def _drive(s: Settings, token: str) -> str:
    """The document library's id, found once from the site address and library name, then remembered."""
    key = (s.sharepoint_site_url or "", s.sharepoint_library)
    if key in _ids:
        return _ids[key][1]
    parsed = urllib.parse.urlparse(s.sharepoint_site_url or "")
    if parsed.scheme != "https" or not parsed.netloc:
        raise SharePointError("SHAREPOINT_SITE_URL must be a full https address")
    site_path = urllib.parse.quote(parsed.path.rstrip("/"), safe="/-_.~")
    site = _json(s, token, "finding the site", f"{GRAPH}/sites/{parsed.netloc}:{site_path}")
    site_id = site.get("id")
    if not site_id:
        raise SharePointError("SharePoint didn't return the site")
    drives = _json(s, token, "listing the libraries", f"{GRAPH}/sites/{urllib.parse.quote(site_id, safe=',')}/drives?$select=id,name")
    wanted = s.sharepoint_library.strip().lower()
    for d in drives.get("value", []):
        if str(d.get("name", "")).strip().lower() == wanted and d.get("id"):
            _ids[key] = (site_id, d["id"])
            return d["id"]
    raise SharePointError(f"the site has no library called {s.sharepoint_library!r}")


def clean_name(name: str) -> str:
    """A file or folder name SharePoint accepts: no \\ / : * ? \" < > | # %, no leading or trailing dots or spaces."""
    cleaned = re.sub(r'[\\/:*?"<>|#%\x00-\x1f]+', "_", name).strip(" .")
    return cleaned[:150] or "file"


def _item_url(drive: str, path: str, suffix: str = "") -> str:
    return f"{GRAPH}/drives/{urllib.parse.quote(drive, safe=',')}/root:/{urllib.parse.quote(path, safe='/')}:{suffix}"


def upload(data: bytes, *, folder: str, filename: str, content_type: str) -> str:
    """Saves a new file as <employee folder>/<employee>/<filename> and returns its path inside the library.

    Missing folders are created by SharePoint as part of the save. A name already taken is never overwritten:
    the file gets " (2)", " (3)" and so on instead."""
    s = get_settings()
    token = _token(s)
    drive = _drive(s, token)
    base_folder = "/".join(clean_name(p) for p in (s.sharepoint_employee_folder, folder) if p)
    stem, dot, ext = clean_name(filename).rpartition(".")
    if not dot:
        stem, ext = ext, ""
    for attempt in range(1, MAX_NAME_TRIES + 1):
        name = f"{stem}{'' if attempt == 1 else f' ({attempt})'}{'.' + ext if ext else ''}"
        path = f"{base_folder}/{name}"
        url = _item_url(drive, path, "/content") + "?@microsoft.graph.conflictBehavior=fail"
        status, _, body = _call(s, "PUT", url, token=token, data=data, content_type=content_type)
        if status in (200, 201):
            return path
        if status == 409:  # that name is taken; try the next one
            continue
        raise _fail("saving the file", status, body)
    raise SharePointError("couldn't find a free file name")


def download(path: str) -> bytes:
    """Reads a file saved earlier. FileNotFoundError if it is no longer there."""
    s = get_settings()
    token = _token(s)
    drive = _drive(s, token)
    status, headers, body = _call(s, "GET", _item_url(drive, path, "/content"), token=token)
    if status in (301, 302, 303, 307, 308):
        location = next((v for k, v in headers.items() if k.lower() == "location"), "")
        if urllib.parse.urlparse(location).scheme != "https":
            raise SharePointError("SharePoint sent an unusable download address")
        status, _, body = _call(s, "GET", location)  # pre-signed address: no access token
    if status == 404:
        raise FileNotFoundError(path)
    if status != 200:
        raise _fail("reading the file", status, body)
    return body


def delete(path: str) -> None:
    """Permanently deletes a saved file (15 Dec 2026: HR deletes a document and asks the employee for a new one).
    A file that is already gone counts as deleted."""
    s = get_settings()
    token = _token(s)
    drive = _drive(s, token)
    status, _, body = _call(s, "DELETE", _item_url(drive, path).rstrip(":"), token=token)  # /root:/{path}, as Graph documents it
    if status in (200, 204, 404):
        return
    raise _fail("deleting the file", status, body)
