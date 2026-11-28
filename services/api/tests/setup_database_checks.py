"""Run setup transaction checks against the disposable database."""

import asyncio
from secrets import token_hex
from uuid import uuid4

from pydantic import SecretStr
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.core.database import create_database_engine, create_session_factory
from app.models import Base, Organization, SetupState, User
from app.services import setup as setup_module
from app.services.login import LoginService
from app.services.sessions import SessionService
from app.services.setup import SetupClosed, SetupService

SETUP_TOKEN = token_hex(24)


async def check_configured_org(settings: Settings, schema: str, existing: bool) -> None:
    engine = create_async_engine(
        settings.database_url.get_secret_value(),
        connect_args={"server_settings": {"search_path": schema}},
    )
    org_id = uuid4()
    configured = settings.model_copy(update={"auth_org_id": org_id})
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        sessions = create_session_factory(engine)
        async with sessions.begin() as database:
            database.add(SetupState(id=1, completed=False))
            if existing:
                database.add(Organization(id=org_id, name="Existing Org"))
        service = SetupService(configured, sessions)
        await service.create(
            SETUP_TOKEN,
            "configured@example.invalid",
            "A synthetic strong passphrase",
        )
        login = LoginService(configured, SessionService(configured, sessions))
        assert (
            await login.login(
                "configured@example.invalid",
                "A synthetic strong passphrase",
                "test-client",
            )
        ).access
        async with sessions() as database:
            assert (
                await database.scalar(select(func.count()).select_from(Organization))
                == 1
            )
            user = await database.scalar(select(User))
            assert user.org_id == org_id
            organization = await database.get(Organization, org_id)
            assert organization.name == ("Existing Org" if existing else "Demo Org")
        assert not await service.available()
    finally:
        await engine.dispose()


async def main() -> None:
    settings = Settings(
        setup_token=SecretStr(SETUP_TOKEN),
        jwt_secret=SecretStr("synthetic-key-" * 4),
    )
    engine = create_database_engine(settings)
    sessions = create_session_factory(engine)
    service = SetupService(settings, sessions)
    try:
        async with engine.begin() as connection:
            await connection.execute(text("CREATE SCHEMA configured_new"))
            await connection.execute(text("CREATE SCHEMA configured_existing"))
        await check_configured_org(settings, "configured_new", False)
        await check_configured_org(settings, "configured_existing", True)
        assert await service.available()
        original_uuid = setup_module.uuid4
        calls = 0

        def fail_after_organization():
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("synthetic save failure")
            return uuid4()

        setup_module.uuid4 = fail_after_organization
        try:
            try:
                await service.create(
                    SETUP_TOKEN,
                    "first@example.invalid",
                    "A synthetic strong passphrase",
                )
                raise AssertionError("Expected save failure")
            except RuntimeError:
                pass
        finally:
            setup_module.uuid4 = original_uuid
        async with sessions() as database:
            assert (
                await database.scalar(select(func.count()).select_from(Organization))
                == 0
            )
            assert await database.scalar(select(func.count()).select_from(User)) == 0
            assert not (await database.get(SetupState, 1)).completed

        async def attempt(email: str) -> bool:
            try:
                await service.create(
                    SETUP_TOKEN, email, "A synthetic strong passphrase"
                )
                return True
            except SetupClosed:
                return False

        assert sorted(
            await asyncio.gather(
                attempt("first@example.invalid"), attempt("second@example.invalid")
            )
        ) == [False, True]
        async with sessions() as database:
            assert (
                await database.scalar(select(func.count()).select_from(Organization))
                == 1
            )
            assert await database.scalar(select(func.count()).select_from(User)) == 1
            assert (await database.get(SetupState, 1)).completed
        assert not await SetupService(settings, sessions).available()
        print("Setup transaction, concurrency, and restart-state checks passed.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
