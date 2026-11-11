from pydantic import BaseModel, EmailStr, Field, field_validator


class LoginIn(BaseModel):
    employee_id: str = Field(min_length=1, max_length=20)
    password: str = Field(min_length=1, max_length=200)

    @field_validator("employee_id")
    @classmethod
    def _normalize(cls, v: str) -> str:
        return v.strip().upper()


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    must_change_password: bool


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class ForgotPasswordIn(BaseModel):
    employee_id: str = Field(min_length=1, max_length=20)

    @field_validator("employee_id")
    @classmethod
    def _normalize(cls, v: str) -> str:
        return v.strip().upper()


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class MeOut(BaseModel):
    user_id: str
    employee_id: str
    full_name: str
    email: EmailStr
    roles: list[str]
    role_names: list[str] = []
    permissions: list[str]
    onboarding_status: str
    must_change_password: bool
