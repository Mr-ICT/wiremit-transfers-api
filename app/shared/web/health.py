"""GET /health: liveness plus a database check, for Docker and the hosting platform.

The one route outside the response envelope: probes want a tiny, stable body.
"""

import logging
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.shared.db.engine import get_engine, ping_database
from app.shared.web.responses import NO_STORE

HEALTH_DB_TIMEOUT_SECONDS = 15.0  # long enough for a serverless database to wake up

logger = logging.getLogger(__name__)
router = APIRouter()


class HealthOk(BaseModel):
    status: Literal["ok"]


class HealthUnavailable(BaseModel):
    status: Literal["error"]
    database: Literal["unreachable"]


async def database_is_reachable() -> bool:
    try:
        await ping_database(get_engine(), timeout=HEALTH_DB_TIMEOUT_SECONDS)
    except Exception as exc:  # any failure, including no engine, means "unreachable"
        # Only the exception type: driver messages can contain host names.
        logger.warning(
            "health check: database unreachable", extra={"fields": {"error": type(exc).__name__}}
        )
        return False
    return True


@router.get(
    "/health",
    summary="Liveness and database check",
    description="Returns `{\"status\": \"ok\"}` when the API and database are reachable. "
    "Returns 503 when the database is unreachable. Not enveloped.",
    tags=["Health"],
    response_model=HealthOk,
    responses={503: {"model": HealthUnavailable, "description": "Database unreachable"}},
)
async def health() -> JSONResponse:
    if await database_is_reachable():
        return JSONResponse({"status": "ok"}, headers=NO_STORE)
    return JSONResponse(
        {"status": "error", "database": "unreachable"}, status_code=503, headers=NO_STORE
    )
