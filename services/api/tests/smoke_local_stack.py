"""Verify the default three-service stack on a local Docker installation."""

import json
import os
import socket
import subprocess
from pathlib import Path
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[3]
STARTUP_TIMEOUT = 120
API_PORT = 8000


def docker(*args: str, timeout: int = 30) -> str:
    try:
        result = subprocess.run(
            ["docker", *args],
            cwd=ROOT,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Docker {args[0]} timed out.") from None
    except OSError:
        raise RuntimeError(
            "Could not run Docker. Check that it is installed."
        ) from None
    if result.returncode:
        # Compose diagnostics can include secrets from environment values.
        raise RuntimeError(
            f"Docker {' '.join(args[:4])} exited with {result.returncode}."
        )
    return result.stdout.decode("utf-8", errors="replace").strip()


def listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def wait_for_api() -> None:
    opener = build_opener(ProxyHandler({}))
    deadline = monotonic() + STARTUP_TIMEOUT
    while monotonic() < deadline:
        try:
            for path in ("health", "ready"):
                remaining = deadline - monotonic()
                if remaining <= 0:
                    break
                with opener.open(
                    f"http://127.0.0.1:{API_PORT}/{path}", timeout=min(2, remaining)
                ) as response:
                    if response.status != 200:
                        break
            else:
                print("/health and /ready returned HTTP 200.")
                return
        except (URLError, OSError):
            pass
        sleep(min(1, max(0, deadline - monotonic())))
    raise RuntimeError(
        "API health and readiness did not both return 200 in 120 seconds."
    )


def check_containers(
    compose: tuple[str, ...], project: str, expected_port: str
) -> None:
    uid = docker(*compose, "exec", "-T", "api", "id", "-u")
    if not uid.isdecimal() or int(uid) == 0:
        raise RuntimeError("API must run as a non-root user.")
    print(f"API runs as non-root UID {uid}.")

    backend = f"{project}_backend"
    internal = docker("network", "inspect", "--format", "{{.Internal}}", backend)
    if internal != "true":
        raise RuntimeError("Backend network is not internal.")

    for service in ("api", "postgres", "redis"):
        container = docker(*compose, "ps", "--status", "running", "-q", service)
        if len(container.splitlines()) != 1 or not container:
            raise RuntimeError(f"Expected one running {service} container.")
        ports = json.loads(
            docker("inspect", "--format", "{{json .NetworkSettings.Ports}}", container)
        )
        published = {
            port: bindings for port, bindings in (ports or {}).items() if bindings
        }
        if service == "api":
            expected = {
                "8000/tcp": [{"HostIp": "127.0.0.1", "HostPort": expected_port}]
            }
            if published != expected:
                raise RuntimeError(
                    f"API port mapping did not match 127.0.0.1:{expected_port}."
                )
            print(f"Only the API publishes a host port on 127.0.0.1:{expected_port}.")
        else:
            networks = json.loads(
                docker(
                    "inspect",
                    "--format",
                    "{{json .NetworkSettings.Networks}}",
                    container,
                )
            )
            if published or set(networks) != {backend}:
                raise RuntimeError(
                    f"{service} must have no host ports and use only the backend."
                )
            print(
                f"{service} has no published ports and uses only the internal backend."
            )


def main() -> int:
    if listening(API_PORT):
        print("Port 8000 is already in use. The smoke stack was not started.")
        return 1

    expected_port = os.getenv("SMOKE_EXPECTED_API_PORT", str(API_PORT))
    if not expected_port.isascii() or not expected_port.isdecimal():
        print("SMOKE_EXPECTED_API_PORT must contain only ASCII digits.")
        return 1

    project = f"m1-smoke-{uuid4().hex}"
    compose = ("compose", "-p", project)
    print(f"Smoke project: {project}", flush=True)
    status = 0
    try:
        docker(*compose, "up", "--build", "-d", "api", "postgres", "redis", timeout=120)
        wait_for_api()
        check_containers(compose, project, expected_port)
        for port in (5432, 6379):
            if listening(port):
                print(
                    f"TCP {port}: inconclusive because another host listener is present."
                )
            else:
                print(f"TCP {port}: no connection to localhost.")
    except RuntimeError as error:
        print(f"Smoke check failed: {error}")
        status = 1
    except (ValueError, TypeError):
        print("Smoke check failed: Docker returned unexpected inspection data.")
        status = 1
    finally:
        try:
            docker(*compose, "down", "-v", "--remove-orphans", timeout=60)
            print(f"Cleaned up smoke project: {project}")
        except RuntimeError as error:
            print(f"Smoke cleanup failed: {error}")
            status = 1
    return status


if __name__ == "__main__":
    raise SystemExit(main())
