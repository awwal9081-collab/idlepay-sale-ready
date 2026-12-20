from pydantic import BaseModel, EmailStr, Field

class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    age_confirmed: bool
    terms_version: str = Field(min_length=1, max_length=50)

class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, min_length=6, max_length=8)

class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=4096)

class VerifyIn(BaseModel):
    token: str = Field(min_length=20, max_length=4096)
    password: str = Field(min_length=1, max_length=128)

class ResendIn(BaseModel):
    email: EmailStr

class MessageOut(BaseModel):
    message: str

class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

class LoginOut(BaseModel):
    access_token: str | None = None
    refresh_token: str | None = None
    setup_token: str | None = None
    requires_2fa_setup: bool = False
    token_type: str = "bearer"

class TwoFactorVerifyIn(BaseModel):
    code: str = Field(min_length=6, max_length=8)
