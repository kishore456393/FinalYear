import asyncio
import logging
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID, uuid4

from app.commands import create_manager
from app.core.config import Settings
from app.core.database import create_database_engine, create_session_factory
from app.core.security import hash_password, verify_password
from app.models import Organization, User
from app.repositories.users import find_user_by_email
from app.services.auth import InvalidCredentials, authenticate_manager

FAKE_PASSWORD = "test-only manager password 29"
WRONG_PASSWORD = "test-only incorrect password 72"
MANAGER_EMAIL = "manager@example.test"
SECOND_EMAIL = "second@example.test"
OTHER_ORG_EMAIL = "other-org@example.test"
DISABLED_EMAIL = "disabled@example.test"
ADMIN_EMAIL = "admin@example.test"


def run_bootstrap(
    *args: str, passwords: tuple[str, str] = (FAKE_PASSWORD, FAKE_PASSWORD)
) -> tuple[int, str, str]:
    stdout, stderr = StringIO(), StringIO()
    with (
        patch.object(create_manager, "getpass", side_effect=passwords),
        redirect_stdout(stdout),
        redirect_stderr(stderr),
    ):
        status = create_manager.main(list(args))
    return status, stdout.getvalue(), stderr.getvalue()


def check_for_secrets(output: str) -> None:
    if any(
        secret in output for secret in (FAKE_PASSWORD, WRONG_PASSWORD, "$argon2id$")
    ):
        raise AssertionError("A password or hash was exposed.")


class AuthTests(TestCase):
    def test_password_hashes_are_salted_and_verify(self) -> None:
        first = hash_password(FAKE_PASSWORD)
        second = hash_password(FAKE_PASSWORD)
        self.assertTrue(first.startswith("$argon2id$"))
        self.assertTrue(first != second)
        self.assertTrue(verify_password(FAKE_PASSWORD, first))
        self.assertFalse(verify_password(WRONG_PASSWORD, first))
        self.assertFalse(verify_password(FAKE_PASSWORD, "invalid hash"))

    def test_mismatched_prompts_stop_before_database_access(self) -> None:
        with patch.object(create_manager, "create_manager") as create:
            status, stdout, stderr = run_bootstrap(
                "--email", MANAGER_EMAIL, passwords=(FAKE_PASSWORD, WRONG_PASSWORD)
            )
        create.assert_not_called()
        self.assertEqual(status, 1)
        self.assertEqual(stdout, "")
        check_for_secrets(stderr)
        self.assertEqual(stderr, "Passwords do not match.\n")

    def test_cookie_secure_defaults_to_true_and_reads_environment(self) -> None:
        with patch.dict(
            "os.environ",
            {
                "DATABASE_URL": "postgresql+asyncpg://test@localhost/test",
                "REDIS_URL": "redis://localhost/0",
            },
            clear=True,
        ):
            self.assertTrue(Settings().cookie_secure)
            with patch.dict("os.environ", {"COOKIE_SECURE": "false"}):
                self.assertFalse(Settings().cookie_secure)


def expect_bootstrap_success(*args: str) -> UUID:
    status, stdout, stderr = run_bootstrap(*args)
    check_for_secrets(stdout + stderr)
    if status != 0 or stderr:
        raise AssertionError("Manager bootstrap failed.")
    org_id = UUID(stdout.strip())
    if stdout != f"{org_id}\n":
        raise AssertionError("Bootstrap printed more than the organization ID.")
    return org_id


def expect_bootstrap_error(message: str, *args: str) -> None:
    status, stdout, stderr = run_bootstrap(*args)
    check_for_secrets(stdout + stderr)
    if status != 1 or stdout or stderr != f"{message}\n":
        raise AssertionError("Bootstrap did not return the expected safe error.")


async def check_database_accounts(org_id: UUID) -> UUID:
    engine = create_database_engine(Settings())
    try:
        factory = create_session_factory(engine)
        async with factory.begin() as session:
            org = await session.get(Organization, org_id)
            manager = await find_user_by_email(session, org_id, MANAGER_EMAIL)
            second = await find_user_by_email(session, org_id, SECOND_EMAIL)
            if org is None or org.name != "Migration Demo Org":
                raise AssertionError("Bootstrap did not create the requested org.")
            if manager is None or second is None:
                raise AssertionError("Expected both manager accounts in the demo org.")
            if (
                manager.role != "manager"
                or manager.is_active is not True
                or manager.created_at is None
                or not manager.password_hash.startswith("$argon2id$")
                or not verify_password(FAKE_PASSWORD, manager.password_hash)
                or manager.password_hash == second.password_hash
            ):
                raise AssertionError("Stored account or password hash was incorrect.")

            other_org_id = uuid4()
            session.add(Organization(id=other_org_id, name="Other Test Org"))
            session.add_all(
                [
                    User(
                        id=uuid4(),
                        org_id=org_id,
                        email=email,
                        password_hash=manager.password_hash,
                        role=role,
                        is_active=active,
                    )
                    for email, role, active in [
                        (DISABLED_EMAIL, "manager", False),
                        (ADMIN_EMAIL, "admin", True),
                    ]
                ]
            )
        return other_org_id
    finally:
        await engine.dispose()


async def check_credential_errors(org_id: UUID, other_org_id: UUID) -> None:
    engine = create_database_engine(Settings())
    try:
        factory = create_session_factory(engine)
        async with factory() as session:
            identity = await authenticate_manager(
                session, org_id, " MANAGER@EXAMPLE.TEST ", FAKE_PASSWORD
            )
            other = await authenticate_manager(
                session, other_org_id, OTHER_ORG_EMAIL, FAKE_PASSWORD
            )
            if identity.org_id != org_id or other.org_id != other_org_id:
                raise AssertionError("Account was matched to the wrong organization.")
            check_for_secrets(repr(identity) + repr(other))

            for candidate_org, email, password in [
                (org_id, MANAGER_EMAIL, WRONG_PASSWORD),
                (org_id, "missing@example.test", FAKE_PASSWORD),
                (org_id, DISABLED_EMAIL, FAKE_PASSWORD),
                (org_id, ADMIN_EMAIL, FAKE_PASSWORD),
                (other_org_id, MANAGER_EMAIL, FAKE_PASSWORD),
                (org_id, OTHER_ORG_EMAIL, FAKE_PASSWORD),
            ]:
                try:
                    await authenticate_manager(session, candidate_org, email, password)
                except InvalidCredentials as error:
                    check_for_secrets(str(error))
                    if str(error) != "Invalid sign-in credentials.":
                        raise AssertionError("Credential errors were inconsistent.")
                else:
                    raise AssertionError("Invalid credentials were accepted.")
    finally:
        await engine.dispose()


def run_database_checks() -> None:
    logs = StringIO()
    handler = logging.StreamHandler(logs)
    logger = logging.getLogger()
    logger.addHandler(handler)
    try:
        with patch.object(logger, "level", logging.INFO):
            org_id = expect_bootstrap_success(
                "--email", MANAGER_EMAIL, "--org-name", "Migration Demo Org"
            )
            if expect_bootstrap_success("--email", SECOND_EMAIL) != org_id:
                raise AssertionError("The only existing organization was not reused.")
            expect_bootstrap_error(
                "An account with that email already exists.",
                "--email",
                " MANAGER@EXAMPLE.TEST ",
            )
            expect_bootstrap_error(
                "Organization does not exist.",
                "--email",
                "missing-org@example.test",
                "--org-id",
                str(uuid4()),
            )
            other_org_id = asyncio.run(check_database_accounts(org_id))
            expect_bootstrap_error(
                "More than one organization exists. Pass --org-id.",
                "--email",
                OTHER_ORG_EMAIL,
            )
            if (
                expect_bootstrap_success(
                    "--email", OTHER_ORG_EMAIL, "--org-id", str(other_org_id)
                )
                != other_org_id
            ):
                raise AssertionError("Bootstrap did not use the explicit org ID.")
            expect_bootstrap_error(
                "An account with that email already exists.",
                "--email",
                MANAGER_EMAIL,
                "--org-id",
                str(other_org_id),
            )
            asyncio.run(check_credential_errors(org_id, other_org_id))
            check_for_secrets(logs.getvalue())
    finally:
        logger.removeHandler(handler)

    print("PostgreSQL account setup, organization isolation, and leak checks passed.")


if __name__ == "__main__":
    run_database_checks()
