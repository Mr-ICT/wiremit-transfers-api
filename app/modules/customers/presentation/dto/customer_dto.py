from app.shared.web.envelope import CamelModel, UtcDateTime


class CustomerResponse(CamelModel):
    id: str
    full_name: str
    email: str
    balance: str
    currency: str
    created_at: UtcDateTime


class RecipientResponse(CamelModel):
    id: str
    customer_id: str
    full_name: str
    masked_email: str
    created_at: UtcDateTime


class WalletResponse(CamelModel):
    customer_id: str
    balance: str
    currency: str
    updated_at: UtcDateTime


class WalletEntryResponse(CamelModel):
    id: int
    entry_type: str
    amount: str
    balance_after: str
    currency: str
    transfer_id: str | None
    created_at: UtcDateTime
