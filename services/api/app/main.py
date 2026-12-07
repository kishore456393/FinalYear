import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from anyio import CapacityLimiter
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import Settings
from app.core.database import create_session_factory
from app.core.logging import log_request, unexpected_error
from app.repositories.readiness import ReadinessRepository
from app.routers.auth import (
    invalid_session_response,
    rate_limited_response,
    wrong_role_response,
)
from app.routers.auth import router as auth_router
from app.routers.cameras import router as camera_router
from app.routers.departments import router as department_router
from app.routers.employees import router as employee_router
from app.routers.events import router as event_router
from app.routers.health import router as health_router
from app.routers.setup import router as setup_router
from app.services.login import AuthRateLimit, LoginLimited, LoginService
from app.services.monitor import monitor
from app.services.sessions import InvalidSession, SessionService, WrongRole
from app.services.setup import SetupService


async def invalid_request(
    _request: Request, _error: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        {"detail": "Invalid request."},
        status_code=422,
        headers={"Cache-Control": "no-store"},
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        repository = ReadinessRepository(config)
        app.state.readiness = repository
        app.state.config = config
        app.state.database_sessions = create_session_factory(repository.engine)
        app.state.setup = SetupService(config, app.state.database_sessions)
        app.state.setup_limits = AuthRateLimit(config)
        app.state.dynamic_login_rate = AuthRateLimit(config)
        app.state.dynamic_login_capacity = CapacityLimiter(
            config.auth_max_concurrent_checks
        )
        try:
            app.state.sessions = (
                SessionService(config, create_session_factory(repository.engine))
                if config.auth_org_id is not None
                else None
            )
            app.state.login = (
                LoginService(config, app.state.sessions) if app.state.sessions else None
            )
            app.state.session_limits = AuthRateLimit(config)
            maintenance = asyncio.create_task(
                monitor(app.state.database_sessions, config)
            )
            try:
                yield
            finally:
                maintenance.cancel()
                with suppress(asyncio.CancelledError):
                    await maintenance
        finally:
            await repository.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.middleware("http")(log_request)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[config.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Protection"],
    )
    app.add_exception_handler(RequestValidationError, invalid_request)
    app.add_exception_handler(InvalidSession, invalid_session_response)
    app.add_exception_handler(WrongRole, wrong_role_response)
    app.add_exception_handler(LoginLimited, rate_limited_response)
    app.add_exception_handler(Exception, unexpected_error)
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(setup_router)
    app.include_router(employee_router)
    app.include_router(department_router)
    app.include_router(camera_router)
    app.include_router(event_router)
    return app
