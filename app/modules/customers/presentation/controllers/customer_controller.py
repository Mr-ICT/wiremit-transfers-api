from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.modules.customers.dependencies import CustomerServiceDep
from app.modules.customers.internal.masking import mask_email
from app.modules.customers.presentation.dto.customer_dto import (
    CustomerResponse,
    RecipientResponse,
    WalletEntryResponse,
    WalletResponse,
)
from app.modules.wallets.dependencies import WalletServiceDep
from app.shared.kernel.errors import ErrorCode, Forbidden
from app.shared.web.auth import CurrentCustomer
from app.shared.web.endpoint import endpoint
from app.shared.web.pagination import CursorPage, PageQuery, encode_cursor
from app.shared.web.responses import ok, page

router = APIRouter(tags=["Customers"])

PageParams = Annotated[PageQuery, Depends()]


@endpoint(
    router.get,
    "/me",
    data=CustomerResponse,
    errors=[],
    summary="Get the logged-in customer",
    description="Returns the caller's profile including their current wallet balance.",
)
async def get_me(
    caller: CurrentCustomer,
    service: CustomerServiceDep,
) -> JSONResponse:
    customer, balance = await service.get_me(caller.id)
    if customer is None:
        raise Forbidden()
    dto = CustomerResponse(
        id=str(customer.id),
        full_name=customer.full_name,
        email=customer.email,
        balance=f"{balance:.2f}",
        currency="USD",
        created_at=customer.created_at,
    )
    return ok(dto.model_dump(mode="json"), message="Customer returned.")


@endpoint(
    router.get,
    "/customers/{customer_id}/recipients",
    data=RecipientResponse,
    paginated=True,
    errors=[ErrorCode.FORBIDDEN],
    summary="List recipients for a customer",
    description="Returns every registered customer the caller can send money to, newest first. "
    "Use `q` to filter by name (case-insensitive). Cursor-paginated.",
)
async def list_recipients(
    customer_id: UUID,
    caller: CurrentCustomer,
    service: CustomerServiceDep,
    paging: PageParams = None,  # type: ignore[assignment]
    q: str | None = Query(None, min_length=1, max_length=200),
) -> JSONResponse:
    if customer_id != caller.id:
        raise Forbidden()
    if paging is None:
        paging = PageQuery()

    rows = await service.list_recipients(
        customer_id,
        q=q,
        limit=paging.limit,
        cursor_ts=paging.cursor.created_at if paging.cursor else None,
        cursor_id=paging.cursor.id if paging.cursor else None,
    )

    has_more = len(rows) > paging.limit
    items = rows[:paging.limit]

    next_cursor: str | None = None
    if has_more and items:
        last = items[-1]
        next_cursor = encode_cursor(last.created_at, last.id)

    dtos = [
        RecipientResponse(
            id=str(item.id),
            customer_id=str(item.recipient_customer_id),
            full_name=item.full_name,
            masked_email=mask_email(item.email),
            created_at=item.created_at,
        ).model_dump(mode="json")
        for item in items
    ]

    result_page = CursorPage(
        items=dtos,
        limit=paging.limit,
        next_cursor=next_cursor,
        has_more=has_more,
    )
    return page(
        result_page,
        message=f"{len(dtos)} recipient{'s' if len(dtos) != 1 else ''} returned.",
    )


@endpoint(
    router.get,
    "/customers/{customer_id}/wallet",
    data=WalletResponse,
    errors=[ErrorCode.FORBIDDEN],
    summary="Get the customer's wallet",
    description="Returns the caller's wallet with the current balance and currency.",
)
async def get_wallet(
    customer_id: UUID,
    caller: CurrentCustomer,
    wallets: WalletServiceDep,
) -> JSONResponse:
    if customer_id != caller.id:
        raise Forbidden()
    wallet = await wallets.get_wallet(customer_id)
    if wallet is None:
        raise Forbidden()
    dto = WalletResponse(
        customer_id=str(wallet.customer_id),
        balance=f"{wallet.balance:.2f}",
        currency=wallet.currency,
        updated_at=wallet.updated_at,
    )
    return ok(dto.model_dump(mode="json"), message="Wallet returned.")


@endpoint(
    router.get,
    "/customers/{customer_id}/wallet/entries",
    data=WalletEntryResponse,
    paginated=True,
    errors=[ErrorCode.FORBIDDEN],
    summary="List wallet entries (statement)",
    description="The wallet statement: every balance change, newest first. "
    "Entry types: WELCOME_CREDIT, TRANSFER_HOLD, TRANSFER_REFUND, TRANSFER_CREDIT, FEE_INCOME. "
    "Cursor-paginated by entry id.",
)
async def list_wallet_entries(
    customer_id: UUID,
    caller: CurrentCustomer,
    wallets: WalletServiceDep,
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
) -> JSONResponse:
    if customer_id != caller.id:
        raise Forbidden()

    after_id: int | None = None
    if cursor is not None:
        try:
            after_id = int(cursor)
        except ValueError:
            from app.shared.web.pagination import InvalidCursor
            raise InvalidCursor()

    entries = await wallets.list_entries(
        customer_id, limit=limit + 1, after_id=after_id,
    )

    has_more = len(entries) > limit
    items = entries[:limit]

    next_cursor: str | None = None
    if has_more and items:
        next_cursor = str(items[-1].id)

    dtos = [
        WalletEntryResponse(
            id=entry.id,
            entry_type=str(entry.entry_type),
            amount=f"{entry.amount:.2f}",
            balance_after=f"{entry.balance_after:.2f}",
            currency="USD",
            transfer_id=str(entry.transfer_id) if entry.transfer_id else None,
            created_at=entry.created_at,
        ).model_dump(mode="json")
        for entry in items
    ]

    result_page = CursorPage(
        items=dtos,
        limit=limit,
        next_cursor=next_cursor,
        has_more=has_more,
    )
    return page(
        result_page,
        message=f"{len(dtos)} entr{'ies' if len(dtos) != 1 else 'y'} returned.",
    )
