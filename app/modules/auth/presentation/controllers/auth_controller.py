from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse

from app.modules.auth.dependencies import AuthServiceDep
from app.modules.auth.presentation.dto.auth_dto import (
    CustomerResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
)
from app.modules.auth.service.auth_service import LoginCommand, RegisterCommand
from app.shared.kernel.errors import ErrorCode
from app.shared.web.auth import CurrentCustomer
from app.shared.web.endpoint import endpoint
from app.shared.web.responses import created, ok

router = APIRouter(tags=["Auth"])


@endpoint(
    router.post,
    "/auth/register",
    data=CustomerResponse,
    status_code=201,
    public=True,
    errors=[ErrorCode.EMAIL_TAKEN],
    summary="Register a new customer",
)
async def register(
    body: RegisterRequest,
    service: AuthServiceDep,
) -> JSONResponse:
    result = await service.register(
        RegisterCommand(
            full_name=body.full_name,
            email=body.email,
            password=body.password,
        )
    )
    dto = CustomerResponse(
        id=str(result.customer.id),
        full_name=result.customer.full_name,
        email=result.customer.email,
        balance="2500.00",
        currency="USD",
        created_at=result.customer.created_at,
    )
    return created(
        dto.model_dump(mode="json"),
        message="Account created.",
        location=f"/customers/{result.customer.id}",
    )


@endpoint(
    router.post,
    "/auth/login",
    data=TokenResponse,
    public=True,
    errors=[ErrorCode.INVALID_CREDENTIALS],
    summary="Log in",
)
async def login(
    body: LoginRequest,
    service: AuthServiceDep,
) -> JSONResponse:
    result = await service.login(
        LoginCommand(email=body.email, password=body.password)
    )
    dto = TokenResponse(
        access_token=result.access_token,
        token_type=result.token_type,
        expires_in=result.expires_in,
    )
    return ok(dto.model_dump(mode="json"), message="Logged in.")


@endpoint(
    router.post,
    "/auth/logout",
    data=None,
    status_code=204,
    errors=[],
    summary="Log out (revoke token)",
)
async def logout(
    caller: CurrentCustomer,
    service: AuthServiceDep,
) -> JSONResponse:
    await service.logout(caller.jti, caller.id, caller.expires_at)
    return Response(status_code=204)
