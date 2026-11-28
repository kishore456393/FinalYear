from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from app.core.deps import NO_STORE, check_browser_origin, client_address
from app.services.setup import SetupClosed, SetupRejected, SetupService

router = APIRouter(prefix="/auth/setup")


class SetupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: SecretStr = Field(min_length=1, max_length=512)
    email: str = Field(min_length=1, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=128)


@router.get("")
async def status(request: Request) -> Response:
    request.app.state.setup_limits.count_attempt(client_address(request))
    service: SetupService = request.app.state.setup
    if not await service.available():
        raise HTTPException(404, headers=NO_STORE)
    return Response(status_code=204, headers=NO_STORE)


@router.post("")
async def create(request: Request) -> Response:
    request.app.state.setup_limits.count_attempt(client_address(request))
    service: SetupService = request.app.state.setup
    if not await service.available():
        raise HTTPException(404, headers=NO_STORE)
    check_browser_origin(request, service.settings)
    try:
        data = SetupRequest.model_validate_json(await request.body())
    except ValidationError:
        raise HTTPException(422, "Invalid request.", headers=NO_STORE) from None
    try:
        await service.create(
            data.token.get_secret_value(), data.email, data.password.get_secret_value()
        )
    except SetupClosed:
        raise HTTPException(404, headers=NO_STORE) from None
    except SetupRejected:
        raise HTTPException(
            400, "Setup request was rejected.", headers=NO_STORE
        ) from None
    return Response(status_code=204, headers=NO_STORE)
