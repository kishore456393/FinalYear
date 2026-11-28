from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from app.core.config import Settings
from app.core.deps import (
    ACCESS_COOKIE,
    NO_STORE,
    REFRESH_COOKIE,
    check_browser_origin,
    client_address,
    get_session_service,
    limit_session_requests,
    require_role,
)
from app.schemas.auth import LoginRequest
from app.services.auth import InvalidCredentials, ManagerIdentity
from app.services.login import LoginLimited, LoginService
from app.services.sessions import (
    InvalidSession,
    SessionService,
    SessionTokens,
    WrongRole,
)

router = APIRouter(prefix="/auth")
SessionDependency = Annotated[SessionService, Depends(get_session_service)]


async def invalid_session_response(
    _request: Request, _error: InvalidSession
) -> JSONResponse:
    return JSONResponse(
        {"detail": "Invalid session."}, status_code=401, headers=NO_STORE
    )


async def wrong_role_response(_request: Request, _error: WrongRole) -> JSONResponse:
    return JSONResponse({"detail": "Access denied."}, status_code=403, headers=NO_STORE)


async def rate_limited_response(_request: Request, error: LoginLimited) -> JSONResponse:
    return JSONResponse(
        {"detail": str(error)},
        status_code=429,
        headers={**NO_STORE, "Retry-After": str(error.retry_after)},
    )


def session_response(
    settings: Settings, tokens: SessionTokens | None = None
) -> Response:
    response = Response(status_code=204, headers=NO_STORE)
    for name, path, value, age in (
        (
            ACCESS_COOKIE,
            "/",
            tokens.access if tokens else "",
            tokens.access_max_age if tokens else 0,
        ),
        (
            REFRESH_COOKIE,
            "/auth",
            tokens.refresh if tokens else "",
            tokens.refresh_max_age if tokens else 0,
        ),
    ):
        response.set_cookie(
            name,
            value,
            max_age=age,
            path=path,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="lax",
        )
    return response


@router.post("/login", status_code=204)
async def login(data: LoginRequest, request: Request) -> Response:
    service: LoginService | None = request.app.state.login
    if service is None:
        sessions = await get_session_service(request)
        service = LoginService(sessions.settings, sessions)
        service.rate = request.app.state.dynamic_login_rate
        service.capacity = request.app.state.dynamic_login_capacity
    check_browser_origin(request, service.settings)

    try:
        tokens = await service.login(
            data.email,
            data.password.get_secret_value(),
            client_address(request),
        )
    except InvalidCredentials as error:
        raise HTTPException(401, str(error), headers=NO_STORE) from None
    return session_response(service.settings, tokens)


@router.post("/refresh", status_code=204)
async def refresh(request: Request, service: SessionDependency) -> Response:
    check_browser_origin(request, service.settings)
    await limit_session_requests(request)
    tokens = await service.rotate(request.cookies.get(REFRESH_COOKIE))
    return session_response(service.settings, tokens)


@router.post("/logout", status_code=204)
async def logout(request: Request, service: SessionDependency) -> Response:
    check_browser_origin(request, service.settings)
    await limit_session_requests(request)
    await service.logout(request.cookies.get(ACCESS_COOKIE))
    return session_response(service.settings)


@router.get("/session", dependencies=[Depends(limit_session_requests)])
async def current_session(
    manager: Annotated[ManagerIdentity, Depends(require_role("manager"))],
) -> JSONResponse:
    return JSONResponse(
        {"user_id": str(manager.id), "org_id": str(manager.org_id), "role": "manager"},
        headers=NO_STORE,
    )
