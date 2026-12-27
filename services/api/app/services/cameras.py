import asyncio
import time
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import httpx
from cryptography.fernet import InvalidToken
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.workspace import audit, cipher
from app.models import Area, Camera
from app.repositories.cameras import cameras, get_camera
from app.schemas.cameras import CameraInput, CameraView
from app.schemas.departments import DepartmentCameraStatus, DepartmentStatus
from app.services.auth import ManagerIdentity
from app.services.departments import area, department
from app.services.inference_client import call_worker, worker_headers


def view(
    row: Camera, metrics: dict | None = None, grace: float | None = None
) -> CameraView:
    stats = metrics or {}
    return CameraView(
        id=row.id,
        area_id=row.area_id,
        regions=row.regions,
        mode=row.mode,
        station_id=row.station_id,
        name=row.name,
        source_label=row.source_label,
        source_type=row.source_type,
        status=stats.get("status", "offline"),
        fps=stats.get("fps", 0),
        latency_ms=stats.get("latency_ms", 0),
        gpu_memory_mb=stats.get("gpu_memory_mb", 0),
        face_quality=stats.get("face_quality", {}),
        references_ready=stats.get("references_ready"),
        cpu_percent=stats.get("cpu_percent"),
        ram_percent=stats.get("ram_percent"),
        reconnects=stats.get("reconnects", 0),
        frame_age_seconds=stats.get("frame_age_seconds"),
        stale=grace is not None
        and stats.get("status") == "online"
        and (
            stats.get("frame_age_seconds") is None or stats["frame_age_seconds"] > grace
        ),
        matches=stats.get("matches", {}),
        rules=stats.get("rules", {}),
        rules_ready=stats.get("rules_ready"),
    )


async def inventory(
    db: AsyncSession, m: ManagerIdentity, c: Settings
) -> list[CameraView]:
    rows = await cameras(db, m.org_id)
    if not rows:
        return []
    try:
        stats = (await call_worker(c, "/metrics", method="GET")).json()["cameras"]
    except HTTPException:
        stats = {str(row.id): {"status": "unavailable"} for row in rows}
    return [
        view(row, stats.get(str(row.id)), c.coverage_poll_seconds * 2) for row in rows
    ]


def private_source(row: Camera, c: Settings) -> dict[str, str]:
    try:
        return {
            "source_type": row.source_type,
            "source": cipher(c).decrypt(row.rtsp_url_encrypted.encode()).decode(),
        }
    except InvalidToken:
        raise HTTPException(409, "Re-enter the private camera source.") from None


async def save(
    db: AsyncSession,
    m: ManagerIdentity,
    c: Settings,
    data: CameraInput,
    key: UUID | None = None,
) -> CameraView:
    target = (
        await area(db, m.org_id, data.area_id or m.org_id)
        if data.area_id or key is None
        else None
    )
    row = (
        await get_camera(db, m.org_id, key, True)
        if key
        else Camera(
            id=uuid4(), org_id=m.org_id, area_id=m.org_id, last_status="offline"
        )
    )
    if target is not None and target.id != row.area_id and row.last_status != "offline":
        raise HTTPException(409, "Stop the camera before moving it.")
    if target is not None:
        row.area_id = target.id
    if data.source:
        if key and row.last_status != "offline":
            await control(db, m, c, key, "stop")
        row.rtsp_url_encrypted = (
            cipher(c).encrypt(data.source.get_secret_value().encode()).decode()
        )
        row.source_type = data.source_type
        row.source_label = data.label()
    elif not key or row.source_type != data.source_type:
        raise HTTPException(422, "Enter the private source.")
    if (
        key
        and row.last_status != "offline"
        and (
            (
                "regions" in data.model_fields_set
                and row.regions != [r.model_dump(mode="json") for r in data.regions]
            )
            or ("mode" in data.model_fields_set and row.mode != data.mode)
            or (
                "station_id" in data.model_fields_set
                and row.station_id != data.station_id
            )
        )
    ):
        raise HTTPException(409, "Stop the camera before changing station assignments.")
    if "regions" in data.model_fields_set:
        row.regions = [r.model_dump(mode="json") for r in data.regions]
    if "mode" in data.model_fields_set:
        row.mode = data.mode
        if row.mode == "single":
            row.regions = []
        if row.mode == "several":
            row.station_id = None
    if "station_id" in data.model_fields_set:
        if row.mode == "several" and data.station_id:
            raise HTTPException(422, "Assign stations using regions.")
        row.station_id = data.station_id
    row.name = data.name
    db.add(row)
    audit(db, m, "camera.save", row.id)
    await db.flush()
    return view(row, {"status": row.last_status})


async def control(
    db: AsyncSession, m: ManagerIdentity, c: Settings, key: UUID, action: str
) -> CameraView:
    row = await get_camera(db, m.org_id, key, True)
    payload = None
    if action == "start":
        department_id = (
            await db.execute(
                select(Area.department_id).where(
                    Area.org_id == m.org_id, Area.id == row.area_id
                )
            )
        ).scalar_one()
        payload = {
            **private_source(row, c),
            "org_id": str(m.org_id),
            "department_id": str(department_id),
            "station_id": str(row.station_id) if row.station_id else None,
            "regions": row.regions,
        }
    result = await call_worker(c, f"/cameras/{key}/{action}", payload=payload)
    row.last_status = result.json()["status"]
    audit(db, m, "camera." + action, key)
    return view(row, {"status": row.last_status})


async def remove(db: AsyncSession, m: ManagerIdentity, key: UUID) -> None:
    row = await get_camera(db, m.org_id, key, True)
    if row.last_status not in ("offline", "stopped"):
        raise HTTPException(409, "Stop the camera before deleting it.")
    row.is_active = False
    row.rtsp_url_encrypted = ""
    audit(db, m, "camera.delete", key)


async def live(
    c: Settings, key: UUID, expires: int, tile: bool = False
) -> StreamingResponse:
    headers = worker_headers(c)
    client = httpx.AsyncClient(base_url=c.inference_url, timeout=10, trust_env=False)
    try:
        response = await client.send(
            client.build_request(
                "GET",
                f"/cameras/{key}/mjpeg",
                params={"tile": str(tile).lower()},
                headers=headers,
            ),
            stream=True,
        )
        response.raise_for_status()
    except httpx.HTTPError:
        await client.aclose()
        raise HTTPException(503, "Live feed unavailable.") from None

    async def frames() -> AsyncIterator[bytes]:
        try:
            async with asyncio.timeout(max(0, expires - time.time())):
                async for chunk in response.aiter_bytes():
                    yield chunk
        except (TimeoutError, httpx.HTTPError):
            pass
        finally:
            await response.aclose()
            await client.aclose()

    return StreamingResponse(
        frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "private, no-store"},
    )


async def control_department(
    db: AsyncSession, m: ManagerIdentity, c: Settings, key: UUID, action: str
) -> DepartmentStatus:
    await department(db, m.org_id, key)
    ids = await db.scalars(
        select(Camera.id)
        .join(Area, (Area.org_id == Camera.org_id) & (Area.id == Camera.area_id))
        .where(
            Camera.org_id == m.org_id,
            Area.department_id == key,
            Camera.is_active.is_(True),
        )
        .order_by(Camera.id)
    )
    results = []
    for camera_id in ids:
        try:
            camera = await control(db, m, c, camera_id, action)
            status = camera.status
        except HTTPException as error:
            if error.status_code not in (409, 503):
                raise
            status = "error"
        results.append(DepartmentCameraStatus(camera_id=camera_id, status=status))
    audit(db, m, "department." + action, key)
    return DepartmentStatus(department_id=key, cameras=results)
