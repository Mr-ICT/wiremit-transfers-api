from typing import Annotated

from fastapi import Depends

from app.modules.transfers.persistence.event_repository import SqlTransferEventRepository
from app.modules.transfers.persistence.transfer_repository import SqlTransferRepository
from app.modules.transfers.service.transfer_service import TransferService
from app.modules.wallets.api import wallet_service


def _transfer_service() -> TransferService:
    return TransferService(
        transfers=SqlTransferRepository(),
        events=SqlTransferEventRepository(),
        wallets=wallet_service(),
    )


TransferServiceDep = Annotated[TransferService, Depends(_transfer_service)]
