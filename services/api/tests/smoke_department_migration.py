"""Exercise hierarchy upgrade, downgrade and backfill on a private RAM-only database."""

import json
import os
import secrets
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    project = "m1-mig-" + secrets.token_hex(6)
    with TemporaryDirectory(prefix=project) as directory:
        folder = Path(directory)
        empty = folder / "empty.env"
        empty.touch()
        config = folder / "compose.json"
        config.write_text(
            json.dumps(
                {
                    "services": {
                        "postgres": {
                            "image": "pgvector/pgvector:pg16",
                            "environment": {"POSTGRES_HOST_AUTH_METHOD": "trust"},
                            "tmpfs": ["/var/lib/postgresql/data"],
                            "healthcheck": {
                                "test": ["CMD", "pg_isready", "-U", "postgres"],
                                "interval": "1s",
                                "retries": 45,
                            },
                        },
                        "api": {
                            "image": "finalyearproject-api:latest",
                            "environment": {
                                "DATABASE_URL": "postgresql+asyncpg://postgres@postgres/postgres",
                                "REDIS_URL": "redis://localhost/0",
                            },
                            "volumes": [
                                f"{ROOT.as_posix()}/migrations:/app/migrations:ro"
                            ],
                        },
                    },
                    "networks": {"default": {"internal": True}},
                }
            ),
            encoding="utf8",
        )
        env = {k: v for k, v in os.environ.items() if not k.startswith("COMPOSE_")}

        def compose(*args: str) -> str:
            result = subprocess.run(
                [
                    "docker",
                    "compose",
                    "--env-file",
                    str(empty),
                    "-p",
                    project,
                    "-f",
                    str(config),
                    *args,
                ],
                env=env,
                cwd=folder,
                check=True,
                stdout=subprocess.PIPE,
                text=True,
                timeout=120,
            )
            return result.stdout.strip()

        def migrate(direction: str, target: str) -> None:
            compose("run", "--rm", "--no-deps", "api", "alembic", direction, target)

        def sql(statement: str) -> str:
            return compose(
                "exec",
                "-T",
                "postgres",
                "psql",
                "-U",
                "postgres",
                "-v",
                "ON_ERROR_STOP=1",
                "-Atc",
                statement,
            )

        print(project, flush=True)
        try:
            compose("up", "-d", "--wait", "postgres")
            migrate("upgrade", "0009")
            sql("INSERT INTO orgs(id,name) VALUES(gen_random_uuid(),'Migration test')")
            sql(
                "INSERT INTO cameras(id,org_id,name,rtsp_url_encrypted) "
                "SELECT gen_random_uuid(),id,'Legacy','fixture' FROM orgs"
            )
            for attempt in range(2):
                migrate("upgrade", "0010")
                if (
                    sql(
                        "SELECT count(*) FROM cameras c JOIN areas a ON "
                        "(c.org_id,c.area_id)=(a.org_id,a.id) JOIN departments d ON "
                        "(a.org_id,a.department_id)=(d.org_id,d.id) WHERE "
                        "a.name='Unassigned' AND d.name='Unassigned'"
                    )
                    != "1"
                ):
                    raise RuntimeError("Legacy camera backfill failed")
                if attempt == 0:
                    migrate("downgrade", "0009")
                    if sql("SELECT count(*) FROM cameras WHERE name='Legacy'") != "1":
                        raise RuntimeError("Downgrade lost legacy camera")
            sql(
                "INSERT INTO events(org_id,event_id,camera_id,recorded_area_id,activity,severity,"
                "started_at,ended_at,rule_fired_at,confidence,status,snapshot_key,synthetic) "
                "SELECT org_id,gen_random_uuid(),id,area_id,'resting','alert',now(),now(),now(),"
                "0.9,'new','fixture',false FROM cameras"
            )
            for direction, target in (
                ("upgrade", "0011"),
                ("downgrade", "0010"),
                ("upgrade", "0011"),
            ):
                migrate(direction, target)
                if (
                    target == "0011"
                    and sql(
                        "SELECT count(*) FROM event_views WHERE is_primary AND view_id=event_id"
                    )
                    != "1"
                ):
                    raise RuntimeError("Legacy event view backfill failed")
            migrate("upgrade", "0012")
            if sql("SELECT mode FROM cameras WHERE station_id IS NULL") != "single":
                raise RuntimeError("Incorrect legacy camera default")
            migrate("downgrade", "0011")
            migrate("upgrade", "0012")
            migrate("upgrade", "0013")
            migrate("downgrade", "0012")
            migrate("upgrade", "0013")
            migrate("upgrade", "0014")
            migrate("downgrade", "0013")
            migrate("upgrade", "0014")
            for _ in range(2):
                migrate("upgrade", "0015")
                if sql("SELECT count(*) FROM departments WHERE NOT archived") != "1":
                    raise RuntimeError("Legacy department was archived")
                sql("UPDATE departments SET archived=true")
                if sql("SELECT count(*) FROM events") != "1":
                    raise RuntimeError("Department archival lost recorded history")
                migrate("downgrade", "0014")
            migrate("upgrade", "0015")
        finally:
            compose("down")
        print("Upgrade, legacy backfill, downgrade and re-upgrade passed.")


if __name__ == "__main__":
    main()
