from app.modules.transfers.domain.entities import Transfer, TransferEvent

from .transfer_dto import TransferEventResponse, TransferResponse


def transfer_to_response(
    transfer: Transfer,
    *,
    sender_name: str,
    recipient_name: str,
    direction: str = "SENT",
) -> TransferResponse:
    return TransferResponse(
        id=transfer.id,
        customer_id=transfer.customer_id,
        recipient_id=transfer.recipient_id,
        sender_name=sender_name,
        recipient_name=recipient_name,
        direction=direction,
        amount=f"{transfer.amount:.2f}",
        fee=f"{transfer.fee:.2f}",
        total=f"{transfer.total:.2f}",
        currency=transfer.currency,
        status=transfer.status.value,
        created_at=transfer.created_at,
        updated_at=transfer.updated_at,
    )


def event_to_response(event: TransferEvent) -> TransferEventResponse:
    return TransferEventResponse(
        id=event.id,
        from_status=event.from_status.value if event.from_status else None,
        to_status=event.to_status.value,
        reason=event.reason,
        created_at=event.created_at,
    )
