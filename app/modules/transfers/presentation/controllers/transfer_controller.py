from decimal import Decimal, InvalidOperation
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import JSONResponse

from app.modules.transfers.dependencies import TransferServiceDep
from app.modules.transfers.domain.entities import TransferStatus
from app.modules.transfers.domain.errors import IdempotencyKeyRequired
from app.modules.transfers.presentation.dto.mappers import (
    event_to_response,
    transfer_to_response,
)
from app.modules.transfers.presentation.dto.quote_dto import QuoteResponse
from app.modules.transfers.presentation.dto.transfer_dto import (
    CreateTransferRequest,
    TransferEventResponse,
    TransferResponse,
)
from app.modules.transfers.service.transfer_service import CreateTransferCommand
from app.shared.kernel.errors import ErrorCode, Forbidden
from app.shared.kernel.money import calculate_fee
from app.shared.web.auth import CurrentCustomer
from app.shared.web.endpoint import endpoint
from app.shared.web.pagination import PageQuery
from app.shared.web.responses import created, ok, page, replayed

router = APIRouter(tags=["Transfers"])

PageParams = Annotated[PageQuery, Depends()]


@endpoint(
    router.post,
    "/transfers",
    data=TransferResponse,
    status_code=201,
    replayable=True,
    errors=[
        ErrorCode.IDEMPOTENCY_KEY_REQUIRED,
        ErrorCode.RECIPIENT_NOT_OWNED,
        ErrorCode.IDEMPOTENCY_KEY_REUSED,
        ErrorCode.INSUFFICIENT_FUNDS,
        ErrorCode.FORBIDDEN,
    ],
    summary="Create a transfer",
    description="Creates a PENDING transfer. The total (amount + fee) is held from the sender's wallet "
    "immediately. Requires an `Idempotency-Key` header (UUID). Same key + same body replays the "
    "original response (200 REPLAYED); same key + different body returns 409.",
)
async def create_transfer(
    body: CreateTransferRequest,
    caller: CurrentCustomer,
    service: TransferServiceDep,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
) -> JSONResponse:
    if idempotency_key is None:
        raise IdempotencyKeyRequired()
    if body.customer_id != caller.id:
        raise Forbidden()

    result = await service.create_transfer(
        CreateTransferCommand(
            customer_id=body.customer_id,
            recipient_id=body.recipient_id,
            amount=body.amount,
            idempotency_key=idempotency_key,
        )
    )

    dto = transfer_to_response(
        result.transfer,
        sender_name=result.sender_name,
        recipient_name=result.recipient_name,
        direction="SENT",
    )

    if result.replayed:
        return replayed(dto.model_dump(mode="json"), message="Transfer replayed.")
    return created(
        dto.model_dump(mode="json"),
        message="Transfer created.",
        location=f"/transfers/{result.transfer.id}",
    )


@endpoint(
    router.get,
    "/transfers/{transfer_id}",
    data=TransferResponse,
    errors=[ErrorCode.TRANSFER_NOT_FOUND, ErrorCode.FORBIDDEN],
    summary="Get a transfer",
    description="Returns a single transfer visible to the caller. "
    "`direction` is SENT or RECEIVED from the caller's point of view.",
)
async def get_transfer(
    transfer_id: UUID,
    caller: CurrentCustomer,
    service: TransferServiceDep,
) -> JSONResponse:
    transfer, sender_name, recipient_name, direction = await service.get_transfer(
        transfer_id, caller.id
    )
    dto = transfer_to_response(
        transfer,
        sender_name=sender_name,
        recipient_name=recipient_name,
        direction=direction,
    )
    return ok(dto.model_dump(mode="json"), message="Transfer returned.")


@endpoint(
    router.get,
    "/transfers/{transfer_id}/events",
    data=list[TransferEventResponse],
    errors=[ErrorCode.TRANSFER_NOT_FOUND],
    summary="Get transfer events",
    description="Returns the status history for a transfer, oldest first. "
    "At most 2 events (created → settled/cancelled). Not paginated.",
)
async def get_transfer_events(
    transfer_id: UUID,
    caller: CurrentCustomer,
    service: TransferServiceDep,
) -> JSONResponse:
    events = await service.get_events(transfer_id)
    items = [event_to_response(e).model_dump(mode="json") for e in events]
    return ok(items, message=f"{len(items)} event{'s' if len(items) != 1 else ''} returned.")


@endpoint(
    router.patch,
    "/transfers/{transfer_id}/cancel",
    data=TransferResponse,
    errors=[ErrorCode.TRANSFER_NOT_FOUND, ErrorCode.TRANSFER_NOT_CANCELLABLE, ErrorCode.FORBIDDEN],
    summary="Cancel a PENDING transfer",
    description="Cancels a PENDING transfer and refunds the total to the sender's wallet "
    "in the same transaction. Only the sender can cancel. "
    "Returns 409 TRANSFER_NOT_CANCELLABLE if the transfer is no longer PENDING.",
)
async def cancel_transfer(
    transfer_id: UUID,
    caller: CurrentCustomer,
    service: TransferServiceDep,
) -> JSONResponse:
    cancelled, sender_name, recipient_name = await service.cancel_transfer(
        transfer_id, caller.id
    )
    dto = transfer_to_response(
        cancelled,
        sender_name=sender_name,
        recipient_name=recipient_name,
        direction="SENT",
    )
    return ok(dto.model_dump(mode="json"), message="Transfer cancelled.")


@endpoint(
    router.get,
    "/customers/{customer_id}/transfers",
    data=TransferResponse,
    paginated=True,
    errors=[ErrorCode.FORBIDDEN],
    summary="List transfers for a customer",
    description="Returns the caller's transfers, newest first. "
    "Filter by `status` (PENDING, PAID, FAILED, CANCELLED) and `direction` (sent or received). "
    "Cursor-paginated.",
)
async def list_customer_transfers(
    customer_id: UUID,
    caller: CurrentCustomer,
    service: TransferServiceDep,
    paging: PageParams = None,  # type: ignore[assignment]
    status: TransferStatus | None = None,
    direction: str = "sent",
) -> JSONResponse:
    if customer_id != caller.id:
        raise Forbidden()
    if paging is None:
        paging = PageQuery()

    result = await service.list_transfers(
        customer_id,
        direction=direction,
        status=status,
        limit=paging.limit,
        cursor=paging.cursor,
    )
    mapped = result.map(
        lambda t: transfer_to_response(
            t, sender_name="", recipient_name="", direction="SENT"
        ).model_dump(mode="json")
    )
    return page(
        mapped,
        message=f"{len(result.items)} transfer{'s' if len(result.items) != 1 else ''} returned.",
    )


@endpoint(
    router.get,
    "/fees/quote",
    data=QuoteResponse,
    errors=[],
    summary="Get a fee quote for an amount",
    description="Returns the fee and total for a given amount. "
    "Fee is 3% of the amount (minimum $2.00). Amount must be between 10.00 and 1,000.00 USD.",
)
async def get_fee_quote(
    caller: CurrentCustomer,
    amount: Decimal = Query(..., ge=Decimal("10.00"), le=Decimal("1000.00")),
) -> JSONResponse:
    fee = calculate_fee(amount)
    total = amount + fee
    dto = QuoteResponse(
        amount=f"{amount:.2f}",
        fee=f"{fee:.2f}",
        total=f"{total:.2f}",
        currency="USD",
    )
    return ok(dto.model_dump(mode="json"), message="Fee quote returned.")
