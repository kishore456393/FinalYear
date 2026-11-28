from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request

from app.core.config import Settings
from app.repositories.setup import saved_org_id
from app.services.auth import ManagerIdentity
from app.services.sessions import SessionService

NO_STORE = {"Cache-Control": "no-store"}
ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"


async def get_session_service(request: Request) -> SessionService:
    service: SessionService | None = request.app.state.sessions
    if service is None:
        config = request.app.state.config
        if (
            config.jwt_secret is not None
            and len(config.jwt_secret.get_secret_value().encode()) >= 32
        ):
            async with request.app.state.database_sessions() as database:
                org_id = await saved_org_id(database)
            if org_id is not None:
                return SessionService(
                    config.model_copy(update={"auth_org_id": org_id}),
                    request.app.state.database_sessions,
                )
    if service is None:
        raise HTTPException(503, "Sign-in is unavailable.", headers=NO_STORE)
    return service


def client_address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def check_browser_origin(request: Request, settings: Settings) -> None:
    if (
        request.headers.get("origin") != settings.frontend_origin
        or request.headers.get("x-csrf-protection") != "1"
    ):
        raise HTTPException(403, "Browser request was denied.", headers=NO_STORE)


async def limit_session_requests(request: Request) -> None:
    request.app.state.session_limits.count_attempt(client_address(request))


def require_role(role: str) -> Callable[[Request], Awaitable[ManagerIdentity]]:
    async def check(request: Request) -> ManagerIdentity:
        service = await get_session_service(request)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            check_browser_origin(request, service.settings)
        return await service.access(request.cookies.get(ACCESS_COOKIE), role)

    return check
