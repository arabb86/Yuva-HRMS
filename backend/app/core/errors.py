"""One error shape for every API response: {code, message, details?}."""

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: dict[str, str] | None = None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        super().__init__(message)


def bad_request(code: str, message: str, details: dict[str, str] | None = None) -> AppError:
    return AppError(status.HTTP_400_BAD_REQUEST, code, message, details)


def unauthorized(code: str = "not_authenticated", message: str = "Please sign in.") -> AppError:
    return AppError(status.HTTP_401_UNAUTHORIZED, code, message)


def forbidden(code: str = "forbidden", message: str = "You don't have access to this.") -> AppError:
    return AppError(status.HTTP_403_FORBIDDEN, code, message)


def not_found(message: str = "Not found.") -> AppError:
    return AppError(status.HTTP_404_NOT_FOUND, "not_found", message)


def conflict(code: str, message: str, details: dict[str, str] | None = None) -> AppError:
    return AppError(status.HTTP_409_CONFLICT, code, message, details)


def _body(code: str, message: str, details: dict | None = None) -> dict:
    body = {"code": code, "message": message}
    if details:
        body["details"] = details
    return body


_LABELS = {"code": "Short code", "dob": "Date of birth", "pan": "PAN", "ifsc": "IFSC", "ctc": "CTC", "url": "Link"}


def _label(loc: list[str]) -> str:
    """A readable name for a field: "annual_days" → "Annual days", "days.2.end_time" → "End time (row 3)"."""
    words = [p for p in loc if not p.isdigit()]
    rows = [int(p) + 1 for p in loc if p.isdigit()]
    if not words:
        return "This value"
    last = words[-1]
    name = _LABELS.get(last, last.replace("_", " ").strip().capitalize())
    return f"{name} (row {rows[-1]})" if rows else name


def _plain_message(msg: str) -> str:
    msg = msg.removeprefix("Value error, ")
    plain = {"Field required": "This is required.", "Input should be a valid number": "Enter a number.",
             "Input should be a valid date": "Enter a date.", "Input should be a valid integer": "Enter a whole number."}
    if msg in plain:
        return plain[msg]
    if "less than or equal to 1440" in msg:
        return "A day can't have more than 24 hours."
    if msg.startswith("String should have at least"):
        return "This is too short."
    if msg.startswith("String should have at most"):
        return "This is too long."
    return msg if msg.endswith((".", "?", "!")) else msg + "."


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code, content=_body(exc.code, exc.message, exc.details))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError):
        details: dict[str, str] = {}
        labels: dict[str, str] = {}
        for err in exc.errors():
            loc = [str(p) for p in err.get("loc", []) if p not in ("body", "query", "path")]
            field = ".".join(loc) or "request"
            msg = _plain_message(err.get("msg", "Invalid value"))
            if field not in details:
                details[field] = msg
                labels[field] = _label(loc)
        # Name the fields in the message itself, so every form says what to fix (13 Nov 2026).
        named = [
            m if m == "A day can't have more than 24 hours." else f"{labels[f]}: {m}"
            for f, m in details.items()
        ]
        message = named[0] if len(named) == 1 else "Check these: " + " ".join(named[:3]) + (" …" if len(named) > 3 else "")
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_body("validation_error", message, details),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException):
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return JSONResponse(status_code=exc.status_code, content=_body(code, str(exc.detail)))
