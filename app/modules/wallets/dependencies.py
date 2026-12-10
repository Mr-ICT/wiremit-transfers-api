from typing import Annotated

from fastapi import Depends

from app.modules.wallets.persistence.entry_repository import SqlWalletEntryRepository
from app.modules.wallets.persistence.wallet_repository import SqlWalletRepository
from app.modules.wallets.service.wallet_service import WalletService


def _wallet_service() -> WalletService:
    return WalletService(
        wallets=SqlWalletRepository(),
        entries=SqlWalletEntryRepository(),
    )


WalletServiceDep = Annotated[WalletService, Depends(_wallet_service)]
