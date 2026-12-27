from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from hmac import compare_digest
from os import environ
from time import monotonic
from uuid import UUID

import httpx
import psutil
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .cameras import Cameras
from .config import ROOT, Settings
from .events import Publisher, fetch_feed
from .identity import match
from .vision import Faces, Source, decode_image, jpeg, open_source


class Budget(BaseModel):
    shared_fps: int = Field(ge=1, le=15)
    minimum_camera_fps: int = Field(ge=1, le=15)
    active_camera_cap: int = Field(ge=1, le=64)


class Start(Source):
    department_id: UUID | None = None
    station_id: UUID | None = None
    regions: list[dict] = Field(default_factory=list, max_length=64)
    org_id: UUID


def create_app(config: Settings | None = None) -> FastAPI:
    config = config or Settings(
        _env_file=None
        if "INFERENCE_SERVICE_TOKEN" in environ and "API_SERVICE_TOKEN" in environ
        else ROOT.parents[1] / ".env"
    )
    faces = Faces(config)
    publisher = Publisher(config)
    cameras = Cameras(config, faces, publisher)

    async def worker_auth(x_service_token: str = Header(default="")) -> None:
        if not compare_digest(
            x_service_token.encode(),
            config.inference_service_token.get_secret_value().encode(),
        ):
            raise HTTPException(401, "Invalid service credential.")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        publisher.thread.start()
        yield
        for camera in reversed(cameras.snapshots()):
            await run_in_threadpool(cameras.stop, camera.key)
        cameras.budget.executor.shutdown()
        publisher.stop.set()
        await run_in_threadpool(publisher.thread.join, 5)

    app = FastAPI(
        dependencies=[Depends(worker_auth)],
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, err: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "Invalid request."}, status_code=422)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/budget", status_code=204)
    def configure_budget(data: Budget) -> None:
        cameras.configure(
            data.shared_fps, data.minimum_camera_fps, data.active_camera_cap
        )

    @app.get("/metrics")
    def metrics() -> dict:
        cpu = psutil.cpu_percent()
        ram = psutil.virtual_memory().percent
        return {
            "cameras": {
                str(camera.key): {
                    **asdict(camera.metrics),
                    "cpu_percent": cpu,
                    "ram_percent": ram,
                    "frame_age_seconds": monotonic() - camera.frame_time
                    if camera.frame_time
                    else None,
                }
                for camera in cameras.snapshots()
            }
        }

    @app.post("/embed")
    async def embed(request: Request) -> dict:
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > config.max_image_bytes:
                raise HTTPException(413, "Image too large.")
            data.extend(chunk)

        def extract() -> dict:
            try:
                vector, quality = faces.embed(decode_image(data, config))
            except (OSError, ValueError):
                raise HTTPException(
                    422, "One sharp, clearly visible face required."
                ) from None
            return {"face_count": 1, "quality": quality, "embedding": vector}

        return await run_in_threadpool(extract)

    @app.post("/identify/{org}")
    async def identify(org: UUID, request: Request) -> dict:
        sample = await embed(request)
        try:
            feed = await run_in_threadpool(fetch_feed, config, org)
        except (ValueError, httpx.HTTPError):
            return {"name": "Unidentified", "employee_id": None, "similarity": 0}
        key, score = match(
            sample["embedding"],
            feed["templates"],
            feed["thresholds"]["face_match_threshold"],
            config.match_margin,
        )
        name = next(
            (t["name"] for t in feed["templates"] if t["employee_id"] == key),
            "Unidentified",
        )
        return {"name": name, "employee_id": key, "similarity": score}

    @app.post("/templates/refresh/{org}", status_code=204)
    def refresh_templates(org: UUID) -> None:
        for camera in cameras.snapshots():
            if camera.org == org:
                camera.refresh_templates.set()

    @app.post("/sources/test")
    def test(source: Source) -> Response:
        cap = open_source(source, config)
        try:
            ok, frame = cap.read()
            if not ok:
                raise HTTPException(422, "Source unavailable.")
            return Response(jpeg(frame), media_type="image/jpeg")
        finally:
            cap.release()

    @app.post("/cameras/{key}/start")
    def start(key: UUID, data: Start) -> dict:
        try:
            status = cameras.start(key, data.org_id, data)
        except ValueError:
            raise HTTPException(409, "Stop the active camera first.") from None
        return {"status": status}

    @app.post("/cameras/{key}/stop")
    def stop(key: UUID) -> dict:
        try:
            cameras.stop(key)
        except ValueError:
            raise HTTPException(409, "Camera is still stopping.") from None
        return {"status": "offline"}

    @app.get("/cameras/{key}/mjpeg")
    def mjpeg(key: UUID, tile: bool = False) -> StreamingResponse:
        camera = cameras.get(key)
        if camera is None or camera.metrics.status == "waiting":
            raise HTTPException(404, "Camera offline.")

        async def frames() -> AsyncIterator[bytes]:
            sequence = 0
            while not camera.stop.is_set():
                sequence, image = await run_in_threadpool(
                    camera.next_frame, sequence, tile
                )
                if image:
                    yield (
                        b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + image + b"\r\n"
                    )

        return StreamingResponse(
            frames(),
            media_type="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-store"},
        )

    return app
