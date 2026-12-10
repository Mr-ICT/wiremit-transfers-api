from datetime import date, datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.reporting.dependencies import SummaryRepositoryDep
from app.modules.reporting.presentation.dto.summary_dto import MonthlySummaryResponse
from app.shared.db.transaction import transactional
from app.shared.kernel.errors import ErrorCode, Forbidden
from app.shared.web.auth import CurrentCustomer
from app.shared.web.endpoint import endpoint
from app.shared.web.responses import ok

router = APIRouter(tags=["Reporting"])


@endpoint(
    router.get,
    "/customers/{customer_id}/summary",
    data=MonthlySummaryResponse,
    errors=[ErrorCode.FORBIDDEN],
    summary="Monthly transfer summary",
)
async def get_summary(
    customer_id: UUID,
    caller: CurrentCustomer,
    repo: SummaryRepositoryDep,
    month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
) -> JSONResponse:
    if customer_id != caller.id:
        raise Forbidden()

    if month:
        year, mon = month.split("-")
        month_date = date(int(year), int(mon), 1)
    else:
        now = datetime.now(timezone.utc)
        month_date = date(now.year, now.month, 1)

    @transactional(read_only=True)
    async def _read():
        return await repo.get(customer_id, month_date)

    summary = await _read()

    if summary is None:
        dto = MonthlySummaryResponse(
            customer_id=str(customer_id),
            month=month_date.strftime("%Y-%m"),
            transfer_count=0,
            total_amount="0.00",
            total_fees="0.00",
            currency="USD",
            as_of=datetime.now(timezone.utc),
        )
    else:
        dto = MonthlySummaryResponse(
            customer_id=str(summary.customer_id),
            month=summary.month.strftime("%Y-%m"),
            transfer_count=summary.transfer_count,
            total_amount=f"{summary.total_amount:.2f}",
            total_fees=f"{summary.total_fees:.2f}",
            currency="USD",
            as_of=summary.updated_at,
        )

    return ok(dto.model_dump(mode="json"), message="Summary returned.")
