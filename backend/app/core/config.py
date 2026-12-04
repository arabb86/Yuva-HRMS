"""Application settings, read from environment variables (or a .env file).

Every security-relevant number here is a *default*, not a confirmed business
rule. Change them per environment without touching code.
"""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- General -----------------------------------------------------------
    app_name: str = "YUVA HRMS"
    environment: Literal["development", "test", "production"] = "development"
    organization_name: str = "YUVA Intelli AI Solutions Pvt Ltd"  # legal name: payslips and emails (12 Nov 2026)
    frontend_url: str = "http://localhost:5173"
    # Comma-separated in the environment: CORS_ORIGINS=http://localhost:5173,https://hrms.example.com
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:5173"])

    # --- Database ----------------------------------------------------------
    database_url: str = "postgresql+psycopg://postgres@localhost:5432/yuva_hrms"

    # --- Tokens ------------------------------------------------------------
    jwt_secret: str = "change-me-in-every-environment"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    refresh_cookie_name: str = "yuva_refresh"
    refresh_cookie_path: str = "/api/v1/auth"
    cookie_secure: bool = False  # must be True in production (HTTPS)

    # --- Passwords and login ----------------------------------------------
    password_min_length: int = 10
    temp_password_hours: int = 72
    login_max_attempts: int = 5
    lockout_minutes: int = 15
    reset_token_minutes: int = 30
    # Per network address (25 Nov 2026 security review): failed sign-ins and reset requests from one address in a
    # window. The office shares one address, so the sign-in limit stays well above honest typos.
    address_window_minutes: int = 15
    login_max_failures_per_address: int = 30
    reset_max_requests_per_address: int = 10

    # --- Employee IDs -----------------------------------------------------
    employee_id_prefix: str = "YIS"
    employee_id_digits: int = 4

    # --- Email (SMTP) ------------------------------------------------------
    email_backend: Literal["smtp", "console", "memory"] = "console"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = False
    smtp_ssl: bool = False
    smtp_timeout_seconds: int = 15
    email_from: str = "YUVA HR <no-reply@localhost>"
    email_max_attempts: int = 3
    # How the API signs in to the SMTP server (24 Nov 2026):
    #   password: SMTP_USERNAME + SMTP_PASSWORD (Gmail App Password, or none for Mailpit)
    #   microsoft: Microsoft 365 with OAuth. A token is fetched for the app registered in
    #     Microsoft Entra (MS_TENANT_ID, MS_CLIENT_ID, MS_CLIENT_SECRET) and the mailbox in
    #     SMTP_USERNAME sends. No mailbox password is used. Password sign-in for Microsoft
    #     365 SMTP is switched off by default from the end of December 2026.
    smtp_auth: Literal["password", "microsoft"] = "password"
    ms_tenant_id: str | None = None
    ms_client_id: str | None = None
    ms_client_secret: str | None = None

    # --- Sensitive fields and files ----------------------------------------
    # Fernet key for encrypting ID numbers (PAN). Generate one per environment:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # Losing it makes stored ID numbers unreadable, so back it up with the database backups.
    field_encryption_key: str = "dev-only-insecure-key-change-me"
    file_storage_dir: str = "./storage"
    max_upload_mb: int = 10

    # --- SharePoint for letters (3 Dec 2026) -------------------------------
    # When on, new letters (offer letter, signed offer, relieving and experience letter) are saved in a SharePoint
    # library instead of FILE_STORAGE_DIR. Everything else, and letters saved before it was switched on, stay on
    # the server. Off by default. Signs in with MS_TENANT_ID and, unless SHAREPOINT_CLIENT_ID / SHAREPOINT_CLIENT_SECRET
    # are set (a separate Entra app for SharePoint), MS_CLIENT_ID and MS_CLIENT_SECRET. The app needs the Microsoft
    # Graph permission Sites.Selected, granted on this one site.
    sharepoint_enabled: bool = False
    sharepoint_site_url: str | None = None  # e.g. https://yuvaintelli.sharepoint.com/sites/Yuva-HRMS
    sharepoint_library: str = "Documents"
    sharepoint_employee_folder: str = "Employee-Docs"
    sharepoint_client_id: str | None = None
    sharepoint_client_secret: str | None = None
    sharepoint_timeout_seconds: int = 20
    # The YUVA letterhead (a one-page PDF) every letter is written on, fetched from this folder of the library each
    # time a letter is previewed or released. While SharePoint is off (developer machines only) a copy bundled in
    # app/assets is used instead; with SharePoint on it is never used, so a stale copy can't be sent.
    sharepoint_templates_folder: str = "Templates"
    sharepoint_letterhead_file: str = "Yuva_Letter_Head.pdf"
    # Optional PDF added after the offer letter, the same for everyone (e.g. "Annexures.pdf"). Empty: nothing is added.
    sharepoint_annexures_file: str | None = None

    # --- Background jobs ----------------------------------------------------
    # Runs the onboarding reminder check inside the API process every RUN_JOBS_EVERY_MINUTES.
    # Turn off when a separate scheduler runs `python -m app.jobs` instead.
    run_scheduler: bool = True
    run_jobs_every_minutes: int = 60
    # Office time zone as minutes from UTC (India: +330). Used to decide what "today" is.
    org_utc_offset_minutes: int = 330

    # --- Attendance --------------------------------------------------------
    # Addresses of the reverse proxies / load balancers in front of the API, comma-separated
    # (e.g. TRUSTED_PROXIES=10.0.0.0/8). Only requests arriving from these may set the
    # X-Forwarded-For header; anyone else's header is ignored. Empty = trust no proxy and use
    # the direct connection address. This must be set correctly in production, or every
    # check-in will appear to come from the proxy.
    trusted_proxies: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # --- First Super Admin (used only by the seed command) ---------------
    seed_superadmin_name: str = "System Administrator"
    seed_superadmin_email: str = "admin@example.com"

    @field_validator("trusted_proxies", mode="before")
    @classmethod
    def split_proxies(cls, v):
        import ipaddress

        items = [p.strip() for p in v.split(",") if p.strip()] if isinstance(v, str) else list(v or [])
        for item in items:
            ipaddress.ip_network(item, strict=False)  # fail at start-up, not at the first check-in
        return items

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value):
        if isinstance(value, str):
            return [v.strip() for v in value.split(",") if v.strip()]
        return value

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_production:
        if settings.jwt_secret == "change-me-in-every-environment" or len(settings.jwt_secret) < 32:
            raise RuntimeError("JWT_SECRET must be set to a random value of at least 32 characters in production")
        if not settings.cookie_secure:
            raise RuntimeError("COOKIE_SECURE must be true in production")
        if settings.field_encryption_key == "dev-only-insecure-key-change-me":
            raise RuntimeError("FIELD_ENCRYPTION_KEY must be set in production")
        if settings.email_backend != "smtp":
            raise RuntimeError("EMAIL_BACKEND must be smtp in production")
    if settings.email_backend == "smtp" and settings.smtp_auth == "microsoft":
        missing = [name for name, value in (
            ("SMTP_USERNAME", settings.smtp_username), ("MS_TENANT_ID", settings.ms_tenant_id),
            ("MS_CLIENT_ID", settings.ms_client_id), ("MS_CLIENT_SECRET", settings.ms_client_secret),
        ) if not value]
        if missing:
            raise RuntimeError(f"SMTP_AUTH=microsoft needs {', '.join(missing)}")
    if settings.sharepoint_enabled:
        missing = [name for name, value in (
            ("SHAREPOINT_SITE_URL", settings.sharepoint_site_url), ("MS_TENANT_ID", settings.ms_tenant_id),
            ("SHAREPOINT_CLIENT_ID or MS_CLIENT_ID", settings.sharepoint_client_id or settings.ms_client_id),
            ("SHAREPOINT_CLIENT_SECRET or MS_CLIENT_SECRET", settings.sharepoint_client_secret or settings.ms_client_secret),
        ) if not value]
        if missing:
            raise RuntimeError(f"SHAREPOINT_ENABLED needs {', '.join(missing)}")
    return settings
