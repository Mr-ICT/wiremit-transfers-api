from typing import Annotated

from fastapi import Depends

from app.modules.auth.persistence.credential_repository import SqlCredentialRepository
from app.modules.auth.persistence.revoked_token_repository import SqlRevokedTokenRepository
from app.modules.auth.service.auth_service import AuthService
from app.modules.customers.api import customer_repository, recipient_repository
from app.modules.wallets.api import wallet_service


def _auth_service() -> AuthService:
    return AuthService(
        customers=customer_repository(),
        recipients=recipient_repository(),
        credentials=SqlCredentialRepository(),
        revoked_tokens=SqlRevokedTokenRepository(),
        wallets=wallet_service(),
    )


AuthServiceDep = Annotated[AuthService, Depends(_auth_service)]
