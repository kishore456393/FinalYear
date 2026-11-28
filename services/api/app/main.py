from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import Settings
from app.core.logging import log_request, unexpected_error
from app.repositories.readiness import ReadinessRepository
from app.routers.health import router


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        repository = ReadinessRepository(settings or Settings())
        app.state.readiness = repository
        try:
            yield
        finally:
            await repository.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.middleware("http")(log_request)
    app.add_exception_handler(Exception, unexpected_error)
    app.include_router(router)
    return app
