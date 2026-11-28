from fastapi import APIRouter, HTTPException, Request, Response

from app.schemas.auth import LoginRequest
from app.services.auth import InvalidCredentials
from app.services.login import LoginLimited, LoginService

router = APIRouter(prefix="/auth")
NO_STORE = {"Cache-Control": "no-store"}


@router.post("/login", status_code=204)
async def login(data: LoginRequest, request: Request) -> Response:
    service: LoginService | None = request.app.state.login
    if service is None:
        raise HTTPException(503, "Sign-in is unavailable.", headers=NO_STORE)
    settings = service.settings
    if (
        request.headers.get("origin") != settings.frontend_origin
        or request.headers.get("x-csrf-protection") != "1"
    ):
        raise HTTPException(403, "Sign-in request was denied.", headers=NO_STORE)

    try:
        tokens = await service.login(
            data.email,
            data.password.get_secret_value(),
            request.client.host if request.client else "unknown",
        )
    except InvalidCredentials as error:
        raise HTTPException(401, str(error), headers=NO_STORE) from None
    except LoginLimited as error:
        raise HTTPException(
            429, str(error), headers={**NO_STORE, "Retry-After": str(error.retry_after)}
        ) from None

    response = Response(status_code=204, headers=NO_STORE)
    response.set_cookie(
        "access_token",
        tokens.access,
        max_age=settings.auth_access_ttl_min * 60,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    response.set_cookie(
        "refresh_token",
        tokens.refresh,
        max_age=settings.auth_refresh_ttl_hours * 3600,
        path="/auth",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    return response
