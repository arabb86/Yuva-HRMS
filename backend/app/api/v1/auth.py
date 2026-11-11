from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import current_user_allowing_password_change
from app.models import User
from app.schemas.auth import ChangePasswordIn, ForgotPasswordIn, LoginIn, MeOut, ResetPasswordIn, TokenOut
from app.services import auth as auth_service
from app.services.audit import RequestMeta
from app.services.email import deliver

router = APIRouter(prefix="/auth", tags=["auth"])
me_router = APIRouter(tags=["me"])


def _set_refresh_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        key=s.refresh_cookie_name,
        value=token,
        max_age=s.refresh_token_days * 86400,
        httponly=True,
        secure=s.cookie_secure,
        samesite="strict",
        path=s.refresh_cookie_path,
    )


def _clear_refresh_cookie(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(s.refresh_cookie_name, path=s.refresh_cookie_path, httponly=True, secure=s.cookie_secure,
                           samesite="strict")


def _token_out(response: Response, tokens: auth_service.IssuedTokens) -> TokenOut:
    _set_refresh_cookie(response, tokens.refresh_token)
    response.headers["Cache-Control"] = "no-store"
    return TokenOut(access_token=tokens.access_token, expires_in=tokens.expires_in,
                    must_change_password=tokens.must_change_password)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    tokens = auth_service.login(db, body.employee_id, body.password, RequestMeta.from_request(request))
    return _token_out(response, tokens)


@router.post("/refresh", response_model=TokenOut)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(get_settings().refresh_cookie_name)
    try:
        tokens = auth_service.refresh(db, raw, RequestMeta.from_request(request))
    except Exception:
        _clear_refresh_cookie(response)
        raise
    return _token_out(response, tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: Session = Depends(get_db)):
    raw = request.cookies.get(get_settings().refresh_cookie_name)
    auth_service.logout(db, raw, None, RequestMeta.from_request(request))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(response)
    return response


@router.post("/change-password", response_model=TokenOut)
def change_password(
    body: ChangePasswordIn,
    request: Request,
    response: Response,
    user: User = Depends(current_user_allowing_password_change),
    db: Session = Depends(get_db),
):
    tokens = auth_service.change_password(db, user, body.current_password, body.new_password,
                                          RequestMeta.from_request(request))
    return _token_out(response, tokens)


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(body: ForgotPasswordIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    email = auth_service.request_password_reset(db, body.employee_id, RequestMeta.from_request(request))
    if email is not None:
        background.add_task(deliver, email)
    return {"message": "If the Employee ID exists, a reset link has been sent to the registered email."}


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(body: ResetPasswordIn, request: Request, db: Session = Depends(get_db)):
    auth_service.reset_password(db, body.token, body.new_password, RequestMeta.from_request(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


ROLE_ORDER = {"super_admin": 0, "hr_admin": 1, "employee": 9}


@me_router.get("/me", response_model=MeOut)
def me(user: User = Depends(current_user_allowing_password_change)):
    return MeOut(
        user_id=str(user.id),
        employee_id=user.username,
        full_name=user.employee.full_name,
        email=user.employee.personal_email,
        roles=user.role_codes,
        role_names=[r.name for r in sorted(user.roles, key=lambda r: ROLE_ORDER.get(r.code, 5))],
        # Until the first password change, the account can do nothing else.
        permissions=[] if user.must_change_password else sorted(user.permission_codes),
        onboarding_status=user.employee.onboarding_status.value,
        must_change_password=user.must_change_password,
    )
