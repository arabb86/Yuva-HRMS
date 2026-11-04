from pathlib import Path

from app.core.config import Settings

EXAMPLE = Path(__file__).resolve().parents[1] / ".env.example"


def test_example_env_file_loads(monkeypatch):
    """The settings file shipped for Docker and local setup must start the app."""
    for key in ("CORS_ORIGINS", "EMAIL_BACKEND", "DATABASE_URL", "ENVIRONMENT", "JWT_SECRET", "LOGIN_MAX_ATTEMPTS"):
        monkeypatch.delenv(key, raising=False)
    s = Settings(_env_file=EXAMPLE)
    assert s.cors_origins == ["http://localhost:5173"]
    assert s.email_from == "YUVA HRMS <no-reply@localhost>"
    assert s.smtp_username in (None, "")


def test_cors_origins_accepts_a_comma_separated_list(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173, https://hrms.example.com")
    assert Settings(_env_file=None).cors_origins == ["http://localhost:5173", "https://hrms.example.com"]
