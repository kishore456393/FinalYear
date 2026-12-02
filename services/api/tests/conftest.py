import asyncio
from collections.abc import Iterator
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.core.database import create_session_factory
from app.core.workspace import manager_guard
from app.main import create_app
from app.models import Base, Organization, User
from app.services.auth import ManagerIdentity


@pytest.fixture
def workspace(
    tmp_path: Path,
) -> Iterator[tuple[TestClient, ManagerIdentity, ManagerIdentity]]:
    first, second = [ManagerIdentity(uuid4(), uuid4(), uuid4()) for _ in range(2)]
    config = Settings(
        evidence_dir=tmp_path,
        database_url="postgresql+asyncpg://test@localhost/test",
        redis_url="redis://localhost/0",
        auth_org_id=first.org_id,
        jwt_secret=token_urlsafe(32),
        embedding_encryption_key=Fernet.generate_key().decode(),
        api_service_token=token_urlsafe(32),
        inference_service_token=token_urlsafe(32),
    )
    app = create_app(config)
    engine = create_async_engine("sqlite+aiosqlite://")
    factory = create_session_factory(engine)

    async def prepare() -> None:
        async with engine.begin() as conn:
            await conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            await conn.run_sync(Base.metadata.create_all)
        async with factory.begin() as db:
            for m in [first, second]:
                db.add(Organization(id=m.org_id, name="Sample org"))
                await db.flush()
                db.add(
                    User(
                        id=m.id,
                        org_id=m.org_id,
                        email=f"{m.id}@example.test",
                        password_hash="unused",
                        role="manager",
                        is_active=True,
                    )
                )

    asyncio.run(prepare())
    with TestClient(app) as client:
        app.state.database_sessions = factory
        app.dependency_overrides[manager_guard] = lambda: first
        yield client, first, second
    asyncio.run(engine.dispose())
