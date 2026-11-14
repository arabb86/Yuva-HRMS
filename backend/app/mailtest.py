"""Send one test email with the current email settings, and say plainly whether it worked.

    docker compose exec api python -m app.mailtest you@example.com

Nothing is saved; it only checks the SMTP settings (host, port, sign-in, sender).
"""

import sys
from email.message import EmailMessage

from app.core.config import get_settings
from app.services.email import _send


def main() -> int:
    if len(sys.argv) != 2 or "@" not in sys.argv[1]:
        print("Usage: python -m app.mailtest you@example.com")
        return 2
    s = get_settings()
    msg = EmailMessage()
    msg["From"] = s.email_from
    msg["To"] = sys.argv[1]
    msg["Subject"] = "YUVA HRMS test email"
    msg.set_content(f"This is a test from YUVA HRMS. Email settings work.\n\nSent through {s.smtp_host}:{s.smtp_port}.")
    print(f"Sending through {s.email_backend} {s.smtp_host}:{s.smtp_port} as {s.email_from} to {sys.argv[1]} …")
    try:
        _send(msg)
    except Exception as e:  # noqa: BLE001 - show any failure in plain words
        print(f"FAILED: {type(e).__name__}: {e}")
        if "Username and Password not accepted" in str(e) or "535" in str(e):
            print("The email server refused the sign-in. For Gmail, use an App Password, not the normal password.")
        return 1
    print("Sent. Check the inbox (and the spam folder).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
