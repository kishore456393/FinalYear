"""Create an active demo manager from an interactive password prompt."""

import argparse
import asyncio
import sys
import warnings
from getpass import GetPassWarning, getpass
from uuid import UUID, uuid4

from argon2.exceptions import HashingError
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import create_database_engine, create_session_factory
from app.core.password_policy import is_acceptable_password
from app.core.security import hash_password
from app.models import Organization, User
from app.repositories.setup import setup_state
from app.services.auth import normalize_email


class BootstrapError(Exception):
    pass


def read_password() -> str:
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        password = getpass("Manager password: ")
        confirmation = getpass("Confirm manager password: ")
    if password != confirmation:
        raise BootstrapError("Passwords do not match.")
    if not is_acceptable_password(password):
        raise BootstrapError("Use 15 to 128 characters and avoid common passwords.")
    return password


async def select_organization(
    session: AsyncSession, org_id: UUID | None, org_name: str
) -> UUID:
    if org_id is not None:
        if await session.get(Organization, org_id) is None:
            raise BootstrapError("Organization does not exist.")
        return org_id

    # Serialize automatic selection and creation against other organization writes.
    await session.execute(text("LOCK TABLE orgs IN SHARE ROW EXCLUSIVE MODE"))
    existing = (await session.scalars(select(Organization.id).limit(2))).all()
    if len(existing) > 1:
        raise BootstrapError("More than one organization exists. Pass --org-id.")
    if existing:
        return existing[0]

    org_id = uuid4()
    session.add(Organization(id=org_id, name=org_name))
    await session.flush()
    return org_id


async def create_manager(
    email: str, password_hash: str, org_id: UUID | None, org_name: str
) -> UUID:
    engine = create_database_engine(Settings())
    try:
        factory = create_session_factory(engine)
        async with factory.begin() as session:
            state = await setup_state(session, lock=True)
            org_id = await select_organization(session, org_id, org_name)
            session.add(
                User(
                    id=uuid4(),
                    org_id=org_id,
                    email=email,
                    password_hash=password_hash,
                    role="manager",
                )
            )
            state.completed = True
        return org_id
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--org-id", type=UUID)
    parser.add_argument("--org-name", default="Demo Org")
    args = parser.parse_args(argv)
    email = normalize_email(args.email)
    local, _, domain = email.partition("@")
    org_name = args.org_name.strip()
    if (
        not local
        or not domain
        or "@" in domain
        or any(character.isspace() for character in email)
        or len(email) > 254
        or not org_name
    ):
        print("Enter a valid email and a nonempty organization name.", file=sys.stderr)
        return 1

    try:
        password_hash = hash_password(read_password())
        org_id = asyncio.run(
            create_manager(email, password_hash, args.org_id, org_name)
        )
    except (EOFError, GetPassWarning, KeyboardInterrupt):
        print("Password entry requires an interactive terminal.", file=sys.stderr)
        return 1
    except BootstrapError as error:
        print(error, file=sys.stderr)
        return 1
    except IntegrityError as error:
        if getattr(error.orig, "sqlstate", None) == "23505":
            print("An account with that email already exists.", file=sys.stderr)
        else:
            print("Could not create the manager account.", file=sys.stderr)
        return 1
    except (HashingError, SQLAlchemyError, ValueError, OSError):
        print("Could not create the manager account.", file=sys.stderr)
        return 1

    print(org_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
