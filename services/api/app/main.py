from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import Settings
from app.core.database import create_session_factory
from app.core.logging import log_request, unexpected_error
from app.repositories.readiness import ReadinessRepository
from app.routers.auth import router as auth_router
from app.routers.health import router as health_router
from app.services.login import LoginService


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
        try:
            app.state.login = (
                LoginService(config, create_session_factory(repository.engine))
                if config.auth_org_id is not None
                else None
            )
            yield
        finally:
            await repository.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.middleware("http")(log_request)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[config.frontend_origin],
        allow_credentials=True,
        allow_methods=["POST"],
        allow_headers=["Content-Type", "X-CSRF-Protection"],
    )
    app.add_exception_handler(RequestValidationError, invalid_request)
    app.add_exception_handler(Exception, unexpected_error)
    app.include_router(health_router)
    app.include_router(auth_router)
    return app
