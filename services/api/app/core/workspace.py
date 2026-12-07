from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.deps import require_role
from app.models import AuditLog
from app.repositories.scope import load_scope
from app.services.auth import ManagerIdentity

manager_guard = require_role("manager")
Manager = Annotated[ManagerIdentity, Depends(manager_guard)]


async def database(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.database_sessions.begin() as session:
        yield session


Database = Annotated[AsyncSession, Depends(database, scope="function")]


async def manager_database(db: Database, manager: Manager) -> AsyncSession:
    await load_scope(db, manager.org_id, manager.id)
    return db


ManagerDatabase = Annotated[AsyncSession, Depends(manager_database)]


def configuration(request: Request) -> Settings:
    return request.app.state.config


Config = Annotated[Settings, Depends(configuration)]


def audit(
    db: AsyncSession, manager: ManagerIdentity, action: str, target: UUID | None = None
) -> None:
    db.add(
        AuditLog(
            org_id=manager.org_id, user_id=manager.id, action=action, target_id=target
        )
    )


def cipher(config: Settings) -> Fernet:
    try:
        if config.embedding_encryption_key:
            return Fernet(config.embedding_encryption_key.get_secret_value())
    except ValueError:
        pass
    raise HTTPException(503, "Encryption key unavailable.")


async def read_image(request: Request, config: Settings) -> bytes:
    if request.headers.get("content-type", "").split(";")[0] not in {
        "image/jpeg",
        "image/png",
    }:
        raise HTTPException(415, "Upload a JPEG or PNG image.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > config.max_image_bytes:
            raise HTTPException(413, "Image exceeds the upload limit.")
        data.extend(chunk)
    if not data:
        raise HTTPException(422, "Empty image.")
    return bytes(data)
