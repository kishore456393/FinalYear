"""Exercise setup migrations on a disposable Compose project."""

import os
import re
import secrets
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from smoke_org_camera_migration import ROOT, run, verify_target, write_compose_config


def build_api(compose: tuple[str, ...], env: dict[str, str]) -> None:
    with NamedTemporaryFile(prefix="m1-api-build-", suffix=".log", delete=False) as log:
        path = Path(log.name)
        try:
            result = subprocess.run(
                (*compose, "build", "api"),
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=120,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(
                f"Build timed out after 120 seconds. Log: {path}"
            ) from None
    output = path.read_text(encoding="utf-8", errors="replace").lower()
    if result.returncode:
        category = "other"
        if "invalid reference format" in output or "invalid tag" in output:
            category = "invalid image name"
        elif "failed to resolve" in output or "connection timed out" in output:
            category = "dependency download"
        elif "no such file" in output:
            category = "missing file"
        raise RuntimeError(
            f"Build failed: {category} (exit {result.returncode}). Log: {path}"
        )
    path.unlink()


def main() -> None:
    project = f"m1-mig-{secrets.token_hex(6)}"
    if not project.startswith("m1-mig-") or not re.fullmatch(
        r"[a-z0-9][a-z0-9-]*[a-z0-9]", project
    ):
        raise RuntimeError("Invalid throwaway project name")
    with TemporaryDirectory(prefix="m1-mig-") as directory:
        if not project.startswith("m1-mig-"):
            raise RuntimeError("Invalid throwaway project name")
        config, env_file = write_compose_config(Path(directory))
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
        api = (*compose, "run", "--rm", "--no-deps", "-T", "api")
        sql = (
            *compose,
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            "migration_test",
            "-d",
            "migration_test",
            "-tA",
            "-v",
            "ON_ERROR_STOP=1",
        )
        print(f"Migration test project: {project}", flush=True)
        try:
            verify_target(compose, project, env)
            run(
                "Start database",
                *compose,
                "up",
                "-d",
                "--wait",
                "postgres",
                env=env,
                timeout=90,
            )
            build_api(compose, env)
            run("Upgrade fresh database", *api, "alembic", "upgrade", "head", env=env)
            fresh = run(
                "Check fresh setup",
                *sql,
                env=env,
                input_text="SELECT completed FROM setup_state WHERE id=1;",
            )
            if fresh != "f":
                raise RuntimeError("Fresh database must have setup open")
            checks = (
                Path(__file__)
                .with_name("setup_database_checks.py")
                .read_text(encoding="utf-8")
            )
            result = run(
                "Setup database checks", *api, "python", "-", env=env, input_text=checks
            )
            if (
                result
                != "Setup transaction, concurrency, and restart-state checks passed."
            ):
                raise RuntimeError("Setup database checks produced unexpected output")
            print("PASS: setup database checks", flush=True)
            verify_target(compose, project, env)
            print(f"Verified downgrade target: {project}", flush=True)
            run(
                "Downgrade setup migration",
                *api,
                "alembic",
                "downgrade",
                "0003",
                env=env,
            )
            run(
                "Upgrade existing database", *api, "alembic", "upgrade", "head", env=env
            )
            existing = run(
                "Check existing setup",
                *sql,
                env=env,
                input_text="SELECT completed FROM setup_state WHERE id=1;",
            )
            if existing != "t":
                raise RuntimeError("Existing users must close setup")
            print("Fresh and existing-user migration checks passed.", flush=True)
        finally:
            verify_target(compose, project, env)
            print(f"Cleaning throwaway project: {project}", flush=True)
            run("Cleanup", *compose, "down", "-v", "--remove-orphans", env=env)


if __name__ == "__main__":
    main()
