import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.v1 import (
    admin,
    attendance,
    auth,
    dashboard,
    employees,
    leave,
    notifications,
    offboarding,
    onboarding,
    payroll,
    reimbursements,
    team,
    timesheets,
    training,
)
from app.core.config import get_settings
from app.core.db import engine
from app.core.errors import register_error_handlers

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = None
    if get_settings().run_scheduler:
        from app.jobs import start_background_scheduler

        stop = start_background_scheduler()
    yield
    if stop is not None:
        stop.set()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        lifespan=lifespan,
        title=f"{s.app_name} API",
        version="0.1.0",
        docs_url=None if s.is_production else "/api/docs",
        openapi_url=None if s.is_production else "/api/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    # Largest request accepted: the biggest upload plus room for the form around it (25 Nov 2026 security review).
    # Refused before the body is read; the web server in front should cap it too, since not every client sends a length.
    max_body = (s.max_upload_mb + 1) * 1024 * 1024

    @app.middleware("http")
    async def security_headers(request, call_next):
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > max_body:
            response = JSONResponse(status_code=413, content={
                "code": "file_too_large", "message": "The file is too large.",
                "details": {"file": f"Files can be up to {s.max_upload_mb} MB."}})
        else:
            response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        # The API only returns data and files, never pages to run: nothing may load or frame it (25 Nov 2026).
        # The web app's own page gets its policy from the web server when hosting is set up.
        if not request.url.path.startswith("/api/docs"):  # Swagger's page loads its own scripts (development only)
            response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        if s.cookie_secure:  # only over HTTPS: tells browsers to never use plain HTTP for this site again
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    register_error_handlers(app)
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(auth.me_router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    app.include_router(onboarding.router, prefix="/api/v1")
    app.include_router(offboarding.router, prefix="/api/v1")
    app.include_router(attendance.router, prefix="/api/v1")
    app.include_router(leave.router, prefix="/api/v1")
    app.include_router(timesheets.router, prefix="/api/v1")
    app.include_router(payroll.router, prefix="/api/v1")
    app.include_router(reimbursements.router, prefix="/api/v1")
    app.include_router(training.router, prefix="/api/v1")
    app.include_router(dashboard.router, prefix="/api/v1")
    app.include_router(employees.router, prefix="/api/v1")
    app.include_router(team.router, prefix="/api/v1")
    app.include_router(notifications.router, prefix="/api/v1")

    @app.get("/api/health", tags=["health"])
    def health():
        with engine.connect() as conn:
            conn.execute(text("select 1"))
        return {"status": "ok"}

    return app


app = create_app()
