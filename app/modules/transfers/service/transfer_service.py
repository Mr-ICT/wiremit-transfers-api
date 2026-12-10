import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text

from app.shared.db.outbox import write_outbox
from app.shared.db.transaction import current_session, transactional
from app.shared.kernel.money import calculate_fee
from app.shared.web.pagination import Cursor, CursorPage

from app.modules.wallets.api import WalletService

from ..domain.entities import Transfer, TransferEvent, TransferStatus
from ..domain.errors import (
    IdempotencyKeyReused,
    RecipientNotOwned,
    TransferNotCancellable,
    TransferNotFound,
)
from ..domain.ports import TransferEventRepository, TransferRepository


@dataclass(frozen=True, slots=True)
class CreateTransferCommand:
    customer_id: UUID
    recipient_id: UUID
    amount: Decimal
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class CreateTransferResult:
    transfer: Transfer
    replayed: bool
    sender_name: str
    recipient_name: str


class TransferService:
    def __init__(
        self,
        transfers: TransferRepository,
        events: TransferEventRepository,
        wallets: WalletService,
    ) -> None:
        self._transfers = transfers
        self._events = events
        self._wallets = wallets

    @transactional
    async def create_transfer(self, cmd: CreateTransferCommand) -> CreateTransferResult:
        session = current_session()

        recipient = await session.execute(
            text(
                "SELECT r.id, c.full_name AS recipient_name "
                "FROM recipients r JOIN customers c ON c.id = r.recipient_customer_id "
                "WHERE r.id = :rid AND r.customer_id = :cid"
            ),
            {"rid": cmd.recipient_id, "cid": cmd.customer_id},
        )
        rec_row = recipient.mappings().first()
        if rec_row is None:
            raise RecipientNotOwned()

        sender = await session.execute(
            text("SELECT full_name FROM customers WHERE id = :cid"),
            {"cid": cmd.customer_id},
        )
        sender_row = sender.mappings().one()

        fee = calculate_fee(cmd.amount)
        total = cmd.amount + fee

        request_hash = hashlib.sha256(
            json.dumps(
                {
                    "customerId": str(cmd.customer_id),
                    "recipientId": str(cmd.recipient_id),
                    "amount": str(cmd.amount),
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()

        transfer = await self._transfers.insert(
            customer_id=cmd.customer_id,
            recipient_id=cmd.recipient_id,
            amount=cmd.amount,
            fee=fee,
            total=total,
            idempotency_key=cmd.idempotency_key,
            request_hash=request_hash,
        )

        if transfer is not None:
            await self._events.add(
                transfer_id=transfer.id,
                from_status=None,
                to_status=TransferStatus.PENDING,
                reason="Transfer created.",
            )
            await self._wallets.hold(cmd.customer_id, transfer.id, total)
            await write_outbox(
                "transfer.created",
                transfer.id,
                {
                    "transferId": str(transfer.id),
                    "customerId": str(cmd.customer_id),
                    "recipientId": str(cmd.recipient_id),
                    "amount": str(cmd.amount),
                    "fee": str(fee),
                    "total": str(total),
                },
            )
            return CreateTransferResult(
                transfer=transfer,
                replayed=False,
                sender_name=sender_row["full_name"],
                recipient_name=rec_row["recipient_name"],
            )

        existing = await self._transfers.find_by_idempotency_key(
            cmd.customer_id, cmd.idempotency_key
        )
        assert existing is not None
        if existing.request_hash != request_hash:
            raise IdempotencyKeyReused()
        return CreateTransferResult(
            transfer=existing,
            replayed=True,
            sender_name=sender_row["full_name"],
            recipient_name=rec_row["recipient_name"],
        )

    @transactional(read_only=True)
    async def get_transfer(
        self, transfer_id: UUID, caller_id: UUID | None = None
    ) -> tuple[Transfer, str, str, str]:
        """Returns (transfer, sender_name, recipient_name, direction)."""
        transfer = await self._transfers.find_by_id(transfer_id)
        if transfer is None:
            raise TransferNotFound()

        session = current_session()
        sender = await session.execute(
            text("SELECT full_name FROM customers WHERE id = :cid"),
            {"cid": transfer.customer_id},
        )
        recipient = await session.execute(
            text(
                "SELECT c.full_name FROM recipients r "
                "JOIN customers c ON c.id = r.recipient_customer_id "
                "WHERE r.id = :rid"
            ),
            {"rid": transfer.recipient_id},
        )

        sender_name = sender.scalars().one()
        rec_row = recipient.scalars().first()
        recipient_name = rec_row or "Unknown"

        if caller_id is not None and caller_id != transfer.customer_id:
            direction = "RECEIVED"
        else:
            direction = "SENT"

        return transfer, sender_name, recipient_name, direction

    @transactional(read_only=True)
    async def get_events(self, transfer_id: UUID) -> list[TransferEvent]:
        transfer = await self._transfers.find_by_id(transfer_id)
        if transfer is None:
            raise TransferNotFound()
        return await self._events.list_for_transfer(transfer_id)

    @transactional
    async def cancel_transfer(
        self, transfer_id: UUID, caller_id: UUID | None = None
    ) -> tuple[Transfer, str, str]:
        """Returns (cancelled_transfer, sender_name, recipient_name)."""
        existing = await self._transfers.find_by_id(transfer_id)
        if existing is None:
            raise TransferNotFound()
        if caller_id is not None and existing.customer_id != caller_id:
            raise TransferNotFound()
        if existing.status != TransferStatus.PENDING:
            raise TransferNotCancellable(existing.status)

        cancelled = await self._transfers.cancel(transfer_id)
        if cancelled is None:
            existing = await self._transfers.find_by_id(transfer_id)
            assert existing is not None
            raise TransferNotCancellable(existing.status)

        await self._events.add(
            transfer_id=transfer_id,
            from_status=TransferStatus.PENDING,
            to_status=TransferStatus.CANCELLED,
            reason="Customer requested cancellation.",
        )
        await self._wallets.refund(cancelled.customer_id, transfer_id, cancelled.total)
        await write_outbox(
            "transfer.cancelled",
            transfer_id,
            {
                "transferId": str(transfer_id),
                "customerId": str(cancelled.customer_id),
                "amount": str(cancelled.amount),
                "fee": str(cancelled.fee),
                "total": str(cancelled.total),
            },
        )

        session = current_session()
        sender = await session.execute(
            text("SELECT full_name FROM customers WHERE id = :cid"),
            {"cid": cancelled.customer_id},
        )
        recipient = await session.execute(
            text(
                "SELECT c.full_name FROM recipients r "
                "JOIN customers c ON c.id = r.recipient_customer_id "
                "WHERE r.id = :rid"
            ),
            {"rid": cancelled.recipient_id},
        )
        return cancelled, sender.scalars().one(), recipient.scalars().first() or "Unknown"

    @transactional(read_only=True)
    async def list_transfers(
        self,
        customer_id: UUID,
        *,
        direction: str = "sent",
        status: TransferStatus | None = None,
        limit: int,
        cursor: Cursor | None = None,
    ) -> CursorPage[Transfer]:
        return await self._transfers.list_for_customer(
            customer_id, direction=direction, status=status, limit=limit, cursor=cursor
        )
