"""Send one test email with the current email settings, and say plainly whether it worked.

    docker compose exec api python -m app.mailtest you@example.com

Nothing is saved; it only checks the SMTP settings (host, port, sign-in, sender).
"""

import sys
from email.message import EmailMessage

from app.core.config import get_settings
from app.services.email import _send
from app.services.ms_oauth import MicrosoftSignInError

# Microsoft's error codes, in plain words. Checked in order; the first match is shown.
MICROSOFT_HINTS = [
    ("AADSTS7000222", "The client secret has expired. Create a new one in Entra (App registrations → "
                      "YUVA HRMS Mailer → Certificates & secrets) and put it in MS_CLIENT_SECRET."),
    ("AADSTS7000215", "The client secret is wrong. Copy the secret's Value (not the Secret ID) into MS_CLIENT_SECRET."),
    ("AADSTS700016", "Microsoft doesn't know this app. Check MS_CLIENT_ID and MS_TENANT_ID."),
    ("AADSTS90002", "Microsoft doesn't know this tenant. Check MS_TENANT_ID (the Directory (tenant) ID)."),
    ("AADSTS900023", "MS_TENANT_ID isn't a valid tenant ID."),
    ("5.7.139", "SMTP sending is switched off for this mailbox. In the Microsoft 365 admin center, open the user → "
                "Mail → Manage email apps and tick Authenticated SMTP (it can take a while to apply)."),
    ("5.7.3", "Microsoft refused the app. Check that SMTP.SendAsApp has admin consent, that the app was registered "
              "in Exchange (New-ServicePrincipal) and has FullAccess on the mailbox in SMTP_USERNAME "
              "(Add-MailboxPermission). Permission changes can take up to an hour."),
    ("5.7.60", "The app may not send as EMAIL_FROM. Use the same address in EMAIL_FROM and SMTP_USERNAME."),
    ("SendAsDenied", "The app may not send as EMAIL_FROM. Use the same address in EMAIL_FROM and SMTP_USERNAME."),
]


def hint(error: str, smtp_auth: str) -> str | None:
    if smtp_auth == "microsoft":
        for code, text in MICROSOFT_HINTS:
            if code in error:
                return text
        return None
    if "Username and Password not accepted" in error or "535" in error:
        return "The email server refused the sign-in. For Gmail, use an App Password, not the normal password."
    return None


def main() -> int:
    if len(sys.argv) != 2 or "@" not in sys.argv[1]:
        print("Usage: python -m app.mailtest you@example.com")
        return 2
    try:
        s = get_settings()
    except RuntimeError as e:
        print(f"FAILED: the settings are incomplete: {e}")
        return 1
    msg = EmailMessage()
    msg["From"] = s.email_from
    msg["To"] = sys.argv[1]
    msg["Subject"] = "YUVA HRMS test email"
    msg.set_content(f"This is a test from YUVA HRMS. Email settings work.\n\nSent through {s.smtp_host}:{s.smtp_port}.")
    sign_in = f", signing in with Microsoft as {s.smtp_username}" if s.smtp_auth == "microsoft" else ""
    print(f"Sending through {s.email_backend} {s.smtp_host}:{s.smtp_port}{sign_in} as {s.email_from} to {sys.argv[1]} …")
    try:
        _send(msg)
    except MicrosoftSignInError as e:
        print(f"FAILED: Microsoft refused to sign the app in: {e}")
        if extra := hint(str(e), s.smtp_auth):
            print(extra)
        return 1
    except Exception as e:  # noqa: BLE001 - show any failure in plain words
        print(f"FAILED: {type(e).__name__}: {e}")
        if extra := hint(str(e), s.smtp_auth):
            print(extra)
        return 1
    print("Sent. Check the inbox (and the spam folder).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
