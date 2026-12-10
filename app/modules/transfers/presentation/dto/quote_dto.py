from app.shared.web.envelope import CamelModel


class QuoteResponse(CamelModel):
    amount: str
    fee: str
    total: str
    currency: str
