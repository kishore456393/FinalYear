from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import StreamingResponse

from app.core.workspace import Config, Manager, ManagerDatabase, audit
from app.repositories.cameras import get_camera
from app.schemas.cameras import CameraInput, CameraView, MediaGrant
from app.services.cameras import control, inventory, live, remove, save
from app.services.departments import area
from app.services.inference_client import call_worker
from app.services.media import issue, verify

router = APIRouter()


@router.get("/cameras")
async def listing(db: ManagerDatabase, m: Manager, c: Config) -> list[CameraView]:
    return await inventory(db, m, c)


@router.post("/cameras", status_code=201)
async def create(
    data: CameraInput, db: ManagerDatabase, m: Manager, c: Config
) -> CameraView:
    return await save(db, m, c, data)


@router.patch("/cameras/{key}")
async def edit(
    key: UUID, data: CameraInput, db: ManagerDatabase, m: Manager, c: Config
) -> CameraView:
    return await save(db, m, c, data, key)


@router.delete("/cameras/{key}", status_code=204)
async def delete(key: UUID, db: ManagerDatabase, m: Manager) -> None:
    await remove(db, m, key)


@router.post("/cameras/test")
async def preview(
    data: CameraInput, db: ManagerDatabase, m: Manager, c: Config
) -> Response:
    await area(db, m.org_id, data.area_id or m.org_id)
    if not data.source:
        raise HTTPException(422, "Enter a source to test.")
    result = await call_worker(
        c,
        "/sources/test",
        payload={
            "source_type": data.source_type,
            "source": data.source.get_secret_value(),
        },
    )
    audit(db, m, "camera.test")
    return Response(
        result.content,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("/cameras/{key}/live-url")
async def grant(key: UUID, db: ManagerDatabase, m: Manager, c: Config) -> MediaGrant:
    await get_camera(db, m.org_id, key)
    return issue(db, m, c, "live", key)


@router.post("/cameras/{key}/{action}")
async def change(
    key: UUID,
    action: Literal["start", "stop"],
    db: ManagerDatabase,
    m: Manager,
    c: Config,
) -> CameraView:
    return await control(db, m, c, key, action)


@router.get("/media/live/{key}")
async def stream(
    key: UUID,
    ticket: str,
    m: Manager,
    db: ManagerDatabase,
    c: Config,
    tile: bool = False,
) -> StreamingResponse:
    await get_camera(db, m.org_id, key)
    expires = verify(m, c, "live", key, ticket)
    response = (
        await live(c, key, expires, True) if tile else await live(c, key, expires)
    )
    audit(db, m, "media.view.live", key)
    return response
