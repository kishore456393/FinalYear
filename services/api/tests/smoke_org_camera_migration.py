"""Verify migrations and manager accounts on disposable PostgreSQL."""

import json
import os
import re
import secrets
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[3]
TABLES = """
SELECT concat_ws(',', to_regclass('public.alembic_version'),
                      to_regclass('public.cameras'), to_regclass('public.orgs'),
                      to_regclass('public.users'), to_regclass('public.auth_sessions'));
"""
ORG_CAMERA_ROWS = """
SELECT id, name, created_at FROM orgs ORDER BY id;
SELECT id, org_id, name, rtsp_url_encrypted, location, is_active FROM cameras ORDER BY id;
"""
USER_ROWS = """
SELECT id, org_id, email, role, is_active, created_at FROM users ORDER BY id;
"""
ORG_CAMERA_CONSTRAINTS = """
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
    IF (SELECT count(*) FROM orgs
        WHERE created_at IS NOT NULL AND name IN ('Test org one', 'Test org two')) <> 2
       OR (SELECT count(*) FROM cameras WHERE is_active AND location IS NULL) <> 2
       OR (SELECT count(DISTINCT org_id) FROM cameras) <> 2 THEN
        RAISE EXCEPTION 'Expected two organizations and cameras with defaults';
    END IF;
    BEGIN
        INSERT INTO cameras (id, org_id, name, rtsp_url_encrypted) VALUES
            ('00000000-0000-0000-0000-000000000013',
             '00000000-0000-0000-0000-000000000003', 'Invalid', 'fake-ciphertext');
        RAISE EXCEPTION 'Unknown organization was accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO cameras (id, org_id, name, rtsp_url_encrypted) VALUES
            ('00000000-0000-0000-0000-000000000014', NULL, 'Invalid', 'fake-ciphertext');
        RAISE EXCEPTION 'Null organization was accepted';
    EXCEPTION WHEN not_null_violation THEN NULL;
    END;
END $$;
"""
USER_CONSTRAINTS = """
DO $$
DECLARE
    user_id uuid := '00000000-0000-0000-0000-000000000021';
    valid_org uuid := '00000000-0000-0000-0000-000000000001';
BEGIN
    BEGIN
        INSERT INTO users (id, org_id, email, password_hash, role)
        VALUES (user_id, NULL, 'constraint@example.test', 'placeholder', 'manager');
        RAISE EXCEPTION 'Null organization was accepted';
    EXCEPTION WHEN not_null_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO users (id, org_id, email, password_hash, role)
        VALUES (user_id, '00000000-0000-0000-0000-000000000099',
                'constraint@example.test', 'placeholder', 'manager');
        RAISE EXCEPTION 'Missing organization was accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO users (id, org_id, email, password_hash, role)
        VALUES (user_id, valid_org, 'constraint@example.test', 'placeholder', 'employee');
        RAISE EXCEPTION 'Unsupported role was accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
END $$;
"""


def run(
    label: str,
    *args: str,
    env: dict[str, str],
    timeout: int = 60,
    input_text: str | None = None,
) -> str:
    try:
        process = subprocess.run(
            args,
            cwd=ROOT,
            env=env,
            input=input_text,
            capture_output=True,
            timeout=timeout,
            check=False,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{label} timed out.") from None
    except OSError:
        raise RuntimeError(f"Could not start {label}.") from None
    if process.returncode:
        if "cannot connect to the docker daemon" in process.stderr.lower():
            raise RuntimeError(f"{label} could not reach the Docker daemon.")
        raise RuntimeError(f"{label} exited with code {process.returncode}.")
    return process.stdout.strip()


def write_compose_config(directory: Path) -> tuple[Path, Path]:
    config = directory / "migration-compose.json"
    env_file = directory / "empty.env"
    env_file.write_text("", encoding="utf-8")
    password = uuid4().hex
    config.write_text(
        json.dumps(
            {
                "services": {
                    "postgres": {
                        "image": "pgvector/pgvector:pg16",
                        "environment": {
                            "POSTGRES_USER": "migration_test",
                            "POSTGRES_PASSWORD": password,
                            "POSTGRES_DB": "migration_test",
                        },
                        "healthcheck": {
                            "test": ["CMD", "pg_isready", "-U", "migration_test"],
                            "interval": "3s",
                            "retries": 10,
                        },
                        "volumes": ["pgdata:/var/lib/postgresql/data"],
                        "networks": ["backend"],
                    },
                    "api": {
                        "build": {"context": (ROOT / "services/api").as_posix()},
                        "environment": {
                            "APP_ENV": "test",
                            "DATABASE_URL": (
                                f"postgresql+asyncpg://migration_test:{password}"
                                "@postgres/migration_test"
                            ),
                            "REDIS_URL": "redis://localhost/0",
                        },
                        "networks": ["backend"],
                    },
                },
                "volumes": {"pgdata": {}},
                "networks": {"backend": {"internal": True}},
            }
        ),
        encoding="utf-8",
    )
    return config, env_file


def verify_target(compose: tuple[str, ...], project: str, env: dict[str, str]) -> None:
    config = json.loads(
        run("Compose configuration", *compose, "config", "--format", "json", env=env)
    )
    api = config["services"]["api"]
    postgres = config["services"]["postgres"]
    database = postgres["environment"]["POSTGRES_DB"]
    url = urlsplit(api["environment"]["DATABASE_URL"])
    network = config["networks"]["backend"]
    volume = config["volumes"]["pgdata"]
    mounts = postgres["volumes"]
    if (
        not project.startswith("m1-mig-")
        or not re.fullmatch(r"[a-z0-9][a-z0-9-]*[a-z0-9]", project)
        or config["name"] != project
        or url.scheme != "postgresql+asyncpg"
        or url.hostname != "postgres"
        or url.port not in (None, 5432)
        or url.query
        or url.fragment
        or url.path != f"/{database}"
        or network["name"] != f"{project}_backend"
        or network.get("external")
        or not network.get("internal")
        or volume["name"] != f"{project}_pgdata"
        or volume.get("external")
        or set(api["networks"]) != {"backend"}
        or set(postgres["networks"]) != {"backend"}
        or postgres.get("ports")
        or len(mounts) != 1
        or mounts[0]["source"] != "pgdata"
        or mounts[0]["type"] != "volume"
        or mounts[0]["target"] != "/var/lib/postgresql/data"
    ):
        raise RuntimeError("Could not verify the isolated PostgreSQL target.")
    print(f"Verified migration target project: {project}", flush=True)


def verify_migration(
    compose: tuple[str, ...], project: str, env: dict[str, str]
) -> None:
    psql = (
        *compose,
        "exec",
        "-T",
        "postgres",
        "sh",
        "-c",
        'exec psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
    )
    api = (*compose, "run", "--rm", "--no-deps", "-T", "api")
    base_tables = "alembic_version,cameras,orgs"
    head_tables = f"{base_tables},users"

    verify_target(compose, project, env)
    run("PostgreSQL startup", *compose, "up", "-d", "--wait", "postgres", env=env)
    run("API image build", *compose, "build", "api", env=env, timeout=300)
    run("Upgrade to 0001", *api, "alembic", "upgrade", "0001", env=env)
    if run("Baseline table check", *psql, env=env, input_text=TABLES) != base_tables:
        raise RuntimeError("Expected the 0001 tables before adding users.")
    run("Upgrade to 0002", *api, "alembic", "upgrade", "0002", env=env)
    if run("New table check", *psql, env=env, input_text=TABLES) != head_tables:
        raise RuntimeError("Expected the users table after upgrading to 0002.")

    account_tests = Path(__file__).with_name("test_auth.py").read_text(encoding="utf-8")
    account_result = run(
        "PostgreSQL account checks",
        *api,
        "python",
        "-",
        env=env,
        input_text=account_tests,
    )
    expected = (
        "PostgreSQL account setup, organization isolation, and leak checks passed."
    )
    if account_result != expected:
        raise RuntimeError("PostgreSQL account checks produced unexpected output.")
    print(expected, flush=True)

    run("Org and camera constraints", *psql, env=env, input_text=ORG_CAMERA_CONSTRAINTS)
    run("User constraints", *psql, env=env, input_text=USER_CONSTRAINTS)
    before_rows = run(
        "Save org and camera rows", *psql, env=env, input_text=ORG_CAMERA_ROWS
    )
    if not before_rows:
        raise RuntimeError("Expected org and camera fixtures before downgrade.")

    user_rows = run("Save user rows", *psql, env=env, input_text=USER_ROWS)
    run("Upgrade to 0003", *api, "alembic", "upgrade", "0003", env=env)
    session_tables = f"{head_tables},auth_sessions"
    if run("Session table check", *psql, env=env, input_text=TABLES) != session_tables:
        raise RuntimeError("Expected the auth_sessions table after upgrade to 0003.")
    session_result = run(
        "PostgreSQL session checks",
        *api,
        "python",
        "-",
        "sessions",
        env=env,
        input_text=account_tests,
    )
    expected_sessions = "PostgreSQL session storage, tenant constraint, concurrent refresh, and logout passed."
    if session_result != expected_sessions:
        raise RuntimeError("PostgreSQL session checks produced unexpected output.")
    print(expected_sessions, flush=True)

    verify_target(compose, project, env)
    run("Downgrade to 0002", *api, "alembic", "downgrade", "0002", env=env)
    if (
        run("Session downgrade tables", *psql, env=env, input_text=TABLES)
        != head_tables
    ):
        raise RuntimeError("The 0003 downgrade should remove only auth_sessions.")
    if run("Check preserved users", *psql, env=env, input_text=USER_ROWS) != user_rows:
        raise RuntimeError("The 0003 downgrade did not preserve user rows.")

    verify_target(compose, project, env)
    run("Downgrade to 0001", *api, "alembic", "downgrade", "0001", env=env)
    if run("Downgrade table check", *psql, env=env, input_text=TABLES) != base_tables:
        raise RuntimeError("Downgrade should remove only the users table.")
    if (
        run("Check preserved rows", *psql, env=env, input_text=ORG_CAMERA_ROWS)
        != before_rows
    ):
        raise RuntimeError("Downgrade did not preserve the org and camera rows.")

    run("Re-upgrade to 0002", *api, "alembic", "upgrade", "0002", env=env)
    if run("Re-upgrade table check", *psql, env=env, input_text=TABLES) != head_tables:
        raise RuntimeError("Expected the users table after re-upgrade.")
    if (
        run("Check re-upgrade rows", *psql, env=env, input_text=ORG_CAMERA_ROWS)
        != before_rows
    ):
        raise RuntimeError("Re-upgrade did not preserve the org and camera rows.")
    run("Re-upgrade user constraints", *psql, env=env, input_text=USER_CONSTRAINTS)
    run("Re-upgrade to 0003", *api, "alembic", "upgrade", "0003", env=env)
    if (
        run("Session re-upgrade tables", *psql, env=env, input_text=TABLES)
        != session_tables
    ):
        raise RuntimeError("Expected auth_sessions after re-upgrade to 0003.")
    print("Migration constraints, downgrade, and re-upgrade passed.", flush=True)


def docker_inventory(env: dict[str, str]) -> tuple[list[str], list[str]]:
    containers = run(
        "Docker container inventory",
        "docker",
        "ps",
        "-a",
        "--format",
        "{{.ID}} {{.Names}} {{.State}}",
        env=env,
    )
    volumes = run(
        "Docker volume inventory",
        "docker",
        "volume",
        "ls",
        "--format",
        "{{.Name}} {{.Driver}}",
        env=env,
    )
    return sorted(containers.splitlines()), sorted(volumes.splitlines())


def verify_cleanup(
    project: str, before: tuple[list[str], list[str]], env: dict[str, str]
) -> None:
    label_filter = f"label=com.docker.compose.project={project}"
    containers = run(
        "Throwaway container check",
        "docker",
        "ps",
        "-a",
        "--filter",
        label_filter,
        "--format",
        "{{.Names}}",
        env=env,
    )
    volumes = run(
        "Throwaway volume check",
        "docker",
        "volume",
        "ls",
        "--filter",
        label_filter,
        "--format",
        "{{.Name}}",
        env=env,
    )
    print(f"docker ps -a, filtered to {project}: {containers or '(none)'}", flush=True)
    print(f"docker volume ls, filtered to {project}: {volumes or '(none)'}", flush=True)
    if containers or volumes:
        raise RuntimeError("Throwaway Docker resources remain.")
    if docker_inventory(env) != before:
        raise RuntimeError("The Docker container or volume inventory changed.")
    print("Existing Docker containers and volumes are unchanged.", flush=True)


def run_project(directory: Path, project: str) -> int:
    if not project.startswith("m1-mig-") or not re.fullmatch(
        r"[a-z0-9][a-z0-9-]*[a-z0-9]", project
    ):
        raise RuntimeError("Expected a throwaway migration project.")
    config, env_file = write_compose_config(directory)
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("COMPOSE_")
    }
    compose = (
        "docker",
        "compose",
        "-p",
        project,
        "--env-file",
        str(env_file),
        "-f",
        str(config),
    )
    print(f"Migration test project: {project}", flush=True)
    status = 0
    before = None
    try:
        before = docker_inventory(env)
        verify_migration(compose, project, env)
    except RuntimeError as error:
        print(f"Migration check failed: {error}")
        status = 1
    except (ValueError, KeyError, TypeError):
        print("Migration check failed: unexpected Compose configuration.")
        status = 1
    finally:
        try:
            run("Compose cleanup", *compose, "down", "-v", "--remove-orphans", env=env)
            print(f"Cleaned up migration test project: {project}", flush=True)
            if before is not None:
                verify_cleanup(project, before, env)
        except RuntimeError as error:
            print(f"Migration cleanup failed: {error}")
            status = 1
    return status


def main() -> int:
    project = f"m1-mig-{secrets.token_hex(6)}"
    if not project.startswith("m1-mig-") or not re.fullmatch(
        r"[a-z0-9][a-z0-9-]*[a-z0-9]", project
    ):
        raise RuntimeError("Expected a throwaway migration project.")
    with TemporaryDirectory(prefix="m1-mig-") as directory:
        return run_project(Path(directory), project)


if __name__ == "__main__":
    raise SystemExit(main())
