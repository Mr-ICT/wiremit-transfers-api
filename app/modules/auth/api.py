"""Public interface of the auth module. Other modules import only this file."""

from app.modules.auth.domain.errors import EmailTaken, Forbidden, InvalidCredentials
from app.modules.auth.domain.ports import CredentialRepository, RevokedTokenRepository
from app.modules.auth.internal.tokens import decode_access_token

__all__ = [
    "CredentialRepository",
    "EmailTaken",
    "Forbidden",
    "InvalidCredentials",
    "RevokedTokenRepository",
    "decode_access_token",
]
