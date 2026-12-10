from pydantic import EmailStr, Field

from app.shared.web.envelope import CamelModel, UtcDateTime


class RegisterRequest(CamelModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class CustomerResponse(CamelModel):
    id: str
    full_name: str
    email: str
    balance: str
    currency: str
    created_at: UtcDateTime


class TokenResponse(CamelModel):
    access_token: str
    token_type: str
    expires_in: int


class LoginRequest(CamelModel):
    email: EmailStr
    password: str = Field(min_length=1)
