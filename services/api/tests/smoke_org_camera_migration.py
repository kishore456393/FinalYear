"""Verify the organization and camera migration on disposable PostgreSQL."""

import json
import os
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[3]
TABLES = """
SELECT concat_ws(',', to_regclass('public.alembic_version'),
                      to_regclass('public.cameras'), to_regclass('public.orgs'));
"""
CONSTRAINTS = """
DO $$
BEGIN
    INSERT INTO orgs (id, name) VALUES
        ('00000000-0000-0000-0000-000000000001', 'Test org one'),
        ('00000000-0000-0000-0000-000000000002', 'Test org two');
    INSERT INTO cameras (id, org_id, name, rtsp_url_encrypted) VALUES
        ('00000000-0000-0000-0000-000000000011',
         '00000000-0000-0000-0000-000000000001', 'Camera one', 'fake-ciphertext'),
        ('00000000-0000-0000-0000-000000000012',
         '00000000-0000-0000-0000-000000000002', 'Camera two', 'fake-ciphertext');
    IF (SELECT count(*) FROM orgs WHERE created_at IS NOT NULL) <> 2
       OR (SELECT count(*) FROM cameras WHERE is_active AND location IS NULL) <> 2
       OR (SELECT count(DISTINCT org_id) FROM cameras) <> 2 THEN
        RAISE EXCEPTION 'Expected two organizations and cameras with defaults';
    END IF;
    BEGIN
        INSERT INTO cameras (id, org_id, name, rtsp_url_encrypted) VALUES
            ('00000000-0000-0000-0000-000000000013',
             '00000000-0000-0000-0000-000000000003', 'Invalid', 'fake-ciphertext');
        RAISE EXCEPTION 'Unknown organization was accepted';
    EXCEPTION WHEN foreign_key_violation THEN
        NULL;
    END;
    BEGIN
        INSERT INTO cameras (id, org_id, name, rtsp_url_encrypted) VALUES
            ('00000000-0000-0000-0000-000000000014', NULL, 'Invalid', 'fake-ciphertext');
        RAISE EXCEPTION 'Null organization was accepted';
    EXCEPTION WHEN not_null_violation THEN
        NULL;
    END;
END $$;
"""


def run(
    label: str,
    *args: str,
    env: dict[str, str],
    timeout: int = 60,
    sql: str | None = None,
) -> str:
    try:
        result = subprocess.run(
            args,
            cwd=ROOT,
            env=env,
            input=sql.encode("utf-8") if sql is not None else None,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{label} timed out.") from None
    except OSError:
        raise RuntimeError(f"Could not start {label}.") from None
    if result.returncode:
        raise RuntimeError(f"{label} exited with code {result.returncode}.")
    return result.stdout.decode("utf-8", errors="replace").strip()


def verify_target(compose: tuple[str, ...], project: str, env: dict[str, str]) -> None:
    config = json.loads(
        run("Compose configuration", *compose, "config", "--format", "json", env=env)
    )
    services = config["services"]
    database = services["postgres"]["environment"]["POSTGRES_DB"]
    url = urlsplit(services["api"]["environment"]["DATABASE_URL"])
    if (
        not project.startswith("m1-mig-")
        or config["name"] != project
        or url.scheme != "postgresql+asyncpg"
        or url.hostname != "postgres"
        or url.port not in (None, 5432)
        or url.query
        or url.fragment
        or unquote(url.path) != f"/{database}"
        or config["networks"]["backend"]["name"] != f"{project}_backend"
        or config["networks"]["backend"].get("external")
        or "backend" not in services["api"]["networks"]
        or set(services["postgres"]["networks"]) != {"backend"}
    ):
        raise RuntimeError("Could not verify the isolated PostgreSQL target.")
    print(f"Verified migration target project: {project}", flush=True)


def main() -> int:
    project = f"m1-mig-{uuid4().hex}"
    env = {
        **os.environ,
        "COMPOSE_PROJECT_NAME": project,
        "COMPOSE_FILE": str(ROOT / "docker-compose.yml"),
        "COMPOSE_PROFILES": "",
    }
    compose = ("docker", "compose", "-p", project)
    psql = (
        *compose,
        "exec",
        "-T",
        "postgres",
        "sh",
        "-c",
        'exec psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
    )
    print(f"Migration test project: {project}", flush=True)
    status = 0
    try:
        verify_target(compose, project, env)
        run("PostgreSQL startup", *compose, "up", "-d", "--wait", "postgres", env=env)
        run("API image build", *compose, "build", "api", env=env, timeout=180)
        run("make migrate", "make", "migrate", env=env, timeout=90)
        if (
            run("Table check", *psql, env=env, sql=TABLES)
            != "alembic_version,cameras,orgs"
        ):
            raise RuntimeError(
                "Expected orgs, cameras and alembic_version after upgrade."
            )
        print("Upgrade passed: orgs, cameras and alembic_version exist.", flush=True)
        run("Database constraints", *psql, env=env, sql=CONSTRAINTS)
        print(
            "Two valid inserts and defaults passed. Unknown and null org_id were rejected.",
            flush=True,
        )
        verify_target(compose, project, env)
        run(
            "Alembic downgrade",
            *compose,
            "run",
            "--rm",
            "api",
            "alembic",
            "downgrade",
            "-1",
            env=env,
        )
        if run("Table check", *psql, env=env, sql=TABLES) != "alembic_version":
            raise RuntimeError(
                "Organization and camera tables should be absent after downgrade."
            )
        run("make migrate again", "make", "migrate", env=env, timeout=90)
        if (
            run("Table check", *psql, env=env, sql=TABLES)
            != "alembic_version,cameras,orgs"
        ):
            raise RuntimeError(
                "Organization and camera tables should return after re-upgrade."
            )
        print("Downgrade and re-upgrade passed.", flush=True)
    except RuntimeError as error:
        print(f"Migration check failed: {error}")
        status = 1
    except (ValueError, KeyError, TypeError):
        print("Migration check failed: unexpected Compose configuration.")
        status = 1
    finally:
        try:
            run("Compose cleanup", *compose, "down", "-v", "--remove-orphans", env=env)
            print(f"Cleaned up migration test project: {project}")
        except RuntimeError as error:
            print(f"Migration cleanup failed: {error}")
            status = 1
    return status


if __name__ == "__main__":
    raise SystemExit(main())
