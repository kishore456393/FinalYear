from fastapi import APIRouter, Request, Response

from app.schemas.health import HealthStatus
from app.services.readiness import is_ready

router = APIRouter()


@router.get("/health")
async def health() -> HealthStatus:
    return HealthStatus(status="ok")


@router.get("/ready", responses={503: {"model": HealthStatus}})
async def ready(request: Request, response: Response) -> HealthStatus:
    if await is_ready(request.app.state.readiness):
        return HealthStatus(status="ready")
    response.status_code = 503
    return HealthStatus(status="unavailable")
