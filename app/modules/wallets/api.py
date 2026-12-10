"""Public interface of the wallets module. Other modules import only this file."""

from app.modules.wallets.domain.entities import EntryType, Wallet, WalletEntry, WalletKind
from app.modules.wallets.domain.errors import InsufficientFunds
from app.modules.wallets.domain.ports import WalletEntryRepository, WalletRepository
from app.modules.wallets.persistence.entry_repository import SqlWalletEntryRepository
from app.modules.wallets.persistence.wallet_repository import SqlWalletRepository
from app.modules.wallets.service.wallet_service import WalletService


def wallet_service() -> WalletService:
    return WalletService(
        wallets=SqlWalletRepository(),
        entries=SqlWalletEntryRepository(),
    )


__all__ = [
    "EntryType",
    "InsufficientFunds",
    "Wallet",
    "WalletEntry",
    "WalletEntryRepository",
    "WalletKind",
    "WalletRepository",
    "WalletService",
    "wallet_service",
]
