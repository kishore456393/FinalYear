from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from hmac import compare_digest
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from .cameras import Cameras
from .config import ROOT, Settings
from .vision import Faces, Source, decode_image, jpeg, open_source, preview


class Start(Source):
    org_id: UUID


def create_app(config: Settings | None = None) -> FastAPI:
    config = config or Settings(_env_file=ROOT.parents[1] / ".env")
    cameras = Cameras(config)
    faces = Faces(config)

    async def worker_auth(x_service_token: str = Header(default="")) -> None:
        if not compare_digest(
            x_service_token.encode(),
            config.inference_service_token.get_secret_value().encode(),
        ):
            raise HTTPException(401, "Invalid service credential.")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        if cameras.current:
            await run_in_threadpool(cameras.stop, cameras.current.key)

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

    @app.get("/metrics")
    def metrics() -> dict:
        camera = cameras.current
        return {"cameras": {str(camera.key): asdict(camera.metrics)} if camera else {}}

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

    @app.post("/sources/test")
    def test(source: Source) -> Response:
        cap = open_source(source, config)
        try:
            ok, frame = cap.read()
            if not ok:
                raise HTTPException(422, "Source unavailable.")
            return Response(jpeg(preview(frame)), media_type="image/jpeg")
        finally:
            cap.release()

    @app.post("/cameras/{key}/start")
    def start(key: UUID, data: Start) -> dict:
        try:
            cameras.start(key, data.org_id, data)
        except ValueError:
            raise HTTPException(409, "Stop the active camera first.") from None
        return {"status": "starting"}

    @app.post("/cameras/{key}/stop")
    def stop(key: UUID) -> dict:
        try:
            cameras.stop(key)
        except ValueError:
            raise HTTPException(409, "Camera is still stopping.") from None
        return {"status": "offline"}

    @app.get("/cameras/{key}/mjpeg")
    def mjpeg(key: UUID) -> StreamingResponse:
        camera = cameras.current
        if camera is None or camera.key != key:
            raise HTTPException(404, "Camera offline.")

        async def frames() -> AsyncIterator[bytes]:
            sequence = -1
            while not camera.stop.is_set():
                sequence, image = await run_in_threadpool(camera.next_frame, sequence)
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
