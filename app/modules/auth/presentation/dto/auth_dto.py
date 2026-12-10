import re
from typing import Annotated

from pydantic import Field
from pydantic.functional_validators import AfterValidator

from app.shared.web.envelope import CamelModel, UtcDateTime

_EMAIL_RE = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)+$")


def _validate_email(v: str) -> str:
    if not _EMAIL_RE.match(v):
        raise ValueError("value is not a valid email address")
    return v.lower()


Email = Annotated[str, AfterValidator(_validate_email)]


class RegisterRequest(CamelModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: Email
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
    email: Email
    password: str = Field(min_length=1)
