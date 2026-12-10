"""API composition root: settings, logging, database engine, middleware and routes.

Run with ``uvicorn app.main:create_app --factory``. Building the app reads no settings and opens
no connection; both happen in the lifespan, when the server starts.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.shared.config import get_settings
from app.shared.db.engine import dispose_engine, init_engine
from app.shared.logging import configure_logging
from app.modules.auth.presentation.controllers.auth_controller import (
    router as auth_router,
)
from app.modules.customers.presentation.controllers.customer_controller import (
    router as customers_router,
)
from app.modules.reporting.presentation.controllers.summary_controller import (
    router as reporting_router,
)
from app.modules.transfers.presentation.controllers.transfer_controller import (
    router as transfers_router,
)
from app.shared.web import health
from app.shared.web.exception_handlers import install_error_handling
from app.shared.web.middleware import (
    AccessLogMiddleware,
    BodySizeLimitMiddleware,
    RequestIdMiddleware,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()  # raises here, before serving, if the environment is invalid
    init_engine(settings.database_url.get_secret_value(), pooler=settings.database_pooler)
    try:
        # Checked once so a bad URL shows in the logs at start-up; not fatal, since a serverless
        # database may still be waking. /health reports the state from then on.
        if not await health.database_is_reachable():
            logger.warning("database not reachable at start-up")
        yield
    finally:
        await dispose_engine()


DESCRIPTION = """\
A FastAPI service where registered customers send USD to each other from a wallet.

## Features

- **Transfers**: create, cancel, list and track money transfers between customers
- **Wallets**: real-time balance, hold/refund/credit with an append-only ledger
- **Fee engine**: 3% of the amount (minimum $2.00), computed server-side
- **Idempotency**: `Idempotency-Key` header on `POST /transfers` prevents double-charges
- **Settlement worker**: async outbox-driven worker settles PENDING transfers to PAID or FAILED
- **Monthly summaries**: async projector builds per-customer transfer summaries

## Authentication

1. Register with `POST /auth/register` or log in with `POST /auth/login` to get a JWT.
2. Send `Authorization: Bearer <token>` on every protected route.
3. Tokens last 15 minutes. Use `POST /auth/logout` to revoke early.

## Demo credentials

All seeded customers use password `Demo-Pass-2026!` and start with $2,500.00 USD.

| Name | Email |
| --- | --- |
| Chipo Moyo | chipo@demo.wiremit.test |
| Tendai Ncube | tendai@demo.wiremit.test |
| Rudo Dube | rudo@demo.wiremit.test |
| Farai Sibanda | farai@demo.wiremit.test |
"""

TAGS_METADATA = [
    {
        "name": "Health",
        "description": "Liveness and readiness probes.",
    },
    {
        "name": "Auth",
        "description": "Register, log in and log out. Public endpoints (no token needed): register and login.",
    },
    {
        "name": "Customers",
        "description": "Current customer profile, recipients list, wallet and wallet statement.",
    },
    {
        "name": "Transfers",
        "description": "Create, view, cancel and list transfers. Includes the fee quote endpoint.",
    },
    {
        "name": "Reporting",
        "description": "Monthly transfer summaries, built asynchronously by the settlement worker.",
    },
]


def create_app() -> FastAPI:
    app = FastAPI(
        title="Wiremit Transfers API",
        version="1.0.0",
        description=DESCRIPTION,
        openapi_tags=TAGS_METADATA,
        license_info={"name": "MIT"},
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    install_error_handling(app)

    # Starlette runs the last-added middleware first, so add them innermost first.
    # Order, outermost first: request id -> body size limit -> access log.
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(RequestIdMiddleware)

    app.include_router(health.router)
    app.include_router(auth_router)
    app.include_router(customers_router)
    app.include_router(transfers_router)
    app.include_router(reporting_router)
    return app
