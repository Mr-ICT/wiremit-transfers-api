from app.shared.web.envelope import CamelModel, UtcDateTime


class MonthlySummaryResponse(CamelModel):
    customer_id: str
    month: str
    transfer_count: int
    total_amount: str
    total_fees: str
    currency: str
    as_of: UtcDateTime
