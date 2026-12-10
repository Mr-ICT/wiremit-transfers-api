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


def create_app() -> FastAPI:
    app = FastAPI(title="Wiremit Transfers API", version="0.1.0", lifespan=lifespan)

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
