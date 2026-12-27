from datetime import UTC, datetime, timedelta
from hmac import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import AwareDatetime, ValidationError
from sqlalchemy import select
from starlette.datastructures import UploadFile
from starlette.types import Message

from app.core.workspace import Config, Database, Manager, ManagerDatabase, audit
from app.models import AuditLog, RuleSettings
from app.repositories.events import (
    listing,
    primary_snapshot,
    supporting_view,
    thresholds,
)
from app.repositories.scope import require_site
from app.repositories.setup import saved_org_id
from app.schemas.cameras import MediaGrant
from app.schemas.events import (
    AuditEntry,
    DeletedEvents,
    EventInput,
    EventView,
    Review,
    TemplateFeed,
    Thresholds,
)
from app.services.coverage import Coverage, coverage
from app.services.events import (
    ingest,
    remove_all_events,
    remove_event,
    review,
    seed,
    template_feed,
)
from app.services.media import issue, verify

router = APIRouter()


@router.get("/settings/audit")
async def audit_history(db: ManagerDatabase, m: Manager) -> list[AuditEntry]:
    require_site(db)
    rows = await db.scalars(
        select(AuditLog)
        .where(AuditLog.org_id == m.org_id)
        .order_by(AuditLog.at.desc(), AuditLog.id.desc())
        .limit(100)
    )
    return [AuditEntry.model_validate(row, from_attributes=True) for row in rows]


@router.get("/settings")
async def settings(db: ManagerDatabase, m: Manager) -> Thresholds:
    return await thresholds(db, m.org_id)


@router.patch("/settings")
async def configure(data: Thresholds, db: ManagerDatabase, m: Manager) -> Thresholds:
    require_site(db)
    previous = await thresholds(db, m.org_id)
    if previous.primary_retention_days != data.primary_retention_days:
        audit(db, m, f"retention.primary.{data.primary_retention_days}")
    await db.merge(RuleSettings(org_id=m.org_id, thresholds=data.model_dump()))
    audit(db, m, "settings.update")
    return data


async def service_org(
    c: Config, db: Database, x_service_token: str = Header(default="")
) -> UUID:
    if not c.api_service_token or not compare_digest(
        x_service_token.encode(), c.api_service_token.get_secret_value().encode()
    ):
        raise HTTPException(401, "Invalid service credential.")
    org = c.auth_org_id or await saved_org_id(db)
    if org is None:
        raise HTTPException(503, "Organization unavailable.")
    return org


WorkerOrg = Annotated[UUID, Depends(service_org)]


@router.get("/internal/embeddings")
async def embeddings(db: Database, org: WorkerOrg) -> TemplateFeed:
    return await template_feed(db, org)


async def bounded_event(request: Request, limit: int) -> Request:
    """Check the envelope before the multipart parser can create temporary files."""
    length = request.headers.get("content-length")
    if length is not None:
        try:
            size = int(length)
        except ValueError:
            raise HTTPException(400, "Invalid content length.") from None
        if size < 0:
            raise HTTPException(400, "Invalid content length.")
        if size > limit:
            raise HTTPException(413, "Event too large.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            raise HTTPException(413, "Event too large.")
        data.extend(chunk)

    async def receive_body() -> Message:
        body = bytes(data)
        data.clear()
        return {"type": "http.request", "body": body, "more_body": False}

    return Request(request.scope, receive_body)


@router.post("/internal/events")
async def receive(
    request: Request, db: Database, c: Config, org: WorkerOrg
) -> dict[str, UUID]:
    envelope = await bounded_event(request, c.max_image_bytes + c.event_overhead_bytes)
    async with envelope.form(
        max_fields=1, max_files=1, max_part_size=c.max_image_bytes
    ) as form:
        try:
            data = EventInput.model_validate_json(form.get("event"))
        except (ValidationError, TypeError):
            raise HTTPException(422, "Invalid event metadata.") from None
        snapshot = form.get("snapshot")
        if not isinstance(snapshot, UploadFile):
            raise HTTPException(422, "JPEG snapshot required.")
        image = await snapshot.read(c.max_image_bytes + 1)
        if len(image) > c.max_image_bytes:
            raise HTTPException(413, "Snapshot too large.")
        if not image.startswith(b"\xff\xd8\xff") or not image.endswith(b"\xff\xd9"):
            raise HTTPException(422, "Invalid JPEG snapshot.")
    return {"event_id": await ingest(db, org, c, data, image)}


@router.get("/events")
async def events(db: ManagerDatabase, m: Manager) -> list[EventView]:
    audit(db, m, "event.list")
    return await listing(db, m.org_id)


@router.patch("/events/{key}")
async def update(key: UUID, data: Review, db: ManagerDatabase, m: Manager) -> EventView:
    return await review(db, m, key, data)


@router.delete("/events")
async def remove_all(db: ManagerDatabase, m: Manager) -> DeletedEvents:
    return DeletedEvents(deleted=await remove_all_events(db, m))


@router.delete("/events/{key}", status_code=204)
async def remove(key: UUID, db: ManagerDatabase, m: Manager) -> None:
    await remove_event(db, m, key)


@router.post("/events/{key}/evidence-url")
async def evidence(key: UUID, db: ManagerDatabase, m: Manager, c: Config) -> MediaGrant:
    await primary_snapshot(db, m.org_id, key)
    return issue(db, m, c, "snapshot", key)


@router.get("/media/snapshot/{key}")
async def snapshot(
    key: UUID, ticket: str, db: ManagerDatabase, m: Manager, c: Config
) -> FileResponse:
    row = await primary_snapshot(db, m.org_id, key)
    verify(m, c, "snapshot", key, ticket)
    path = c.evidence_dir / row.snapshot_key
    if not path.is_file():
        raise HTTPException(404, "Snapshot unavailable.")
    audit(db, m, "media.view.snapshot", key)
    return FileResponse(
        path,
        media_type="image/png" if row.synthetic else "image/jpeg",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/settings/demo-data")
async def demo(db: ManagerDatabase, m: Manager, c: Config) -> dict[str, int]:
    require_site(db)
    return {"added": await seed(db, m, c)}


@router.post("/events/views/{key}/evidence-url")
async def view_grant(
    key: UUID, db: ManagerDatabase, m: Manager, c: Config
) -> MediaGrant:
    await supporting_view(db, m.org_id, key)
    return issue(db, m, c, "view", key)


@router.get("/media/view/{key}")
async def supporting_snapshot(
    key: UUID, ticket: str, db: ManagerDatabase, m: Manager, c: Config
) -> FileResponse:
    view = await supporting_view(db, m.org_id, key)
    verify(m, c, "view", key, ticket)
    path = c.evidence_dir / view.snapshot_key
    if not path.is_file():
        raise HTTPException(404, "Snapshot unavailable.")
    audit(db, m, "media.view.supporting", key)
    return FileResponse(
        path,
        media_type="image/png" if path.suffix == ".png" else "image/jpeg",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/reports/coverage")
async def coverage_report(
    db: ManagerDatabase,
    m: Manager,
    start: AwareDatetime | None = None,
    end: AwareDatetime | None = None,
) -> list[Coverage]:
    until = min(end or datetime.now(UTC), datetime.now(UTC))
    since = start or until - timedelta(days=1)
    if until <= since:
        raise HTTPException(422, "Invalid reporting interval.")
    audit(db, m, "coverage.read")
    return await coverage(db, m.org_id, since, until)
