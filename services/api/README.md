# Vision Monitor API

From the project root, run `docker compose up --build`. In another terminal,
open `http://127.0.0.1:8000/health` to check that the API is running. Open
`http://127.0.0.1:8000/ready` to check PostgreSQL and Redis. Readiness returns
HTTP 503 while either dependency is unavailable.

On Windows, run these commands from `services/api` to verify the code:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
```

The API reads its settings from the environment. Compose takes the database and
Redis connection URLs from the root `.env` file.

With Docker running, use `docker compose build api` and then `make migrate`
from the project root. To list the tables, run
`docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt"'`.

## Create the first demo manager

For the browser-based first run, configure `SETUP_TOKEN` in `.env` using a value generated with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Open the website and follow the setup link. Setup creates the demo organization and closes permanently. The terminal command below remains available for administrative use.

After building the API image and applying the migrations, run this from the
project root. Replace the example email with your manager's email address.

```powershell
docker compose run --rm --no-deps api python -m app.commands.create_manager --email manager@example.com --org-name "Demo Org"
```

The command asks for the password twice at hidden prompts. Type a password
between 15 and 128 characters. On success, the command prints only the
organization ID. It creates `Demo Org` if the database has no organizations,
or uses the only organization already present. If several organizations exist,
pass `--org-id` with the ID of the one you want to use.

## Local stack smoke test

From the project root, run `py -3.11 services/api/tests/smoke_local_stack.py`.
The test needs Docker and your local `.env`, so it runs locally outside GitHub
Actions. It checks that the API starts as a non-root user, that both health
endpoints respond, and that PostgreSQL and Redis stay on the private network
without published host ports.

The test needs host port 8000 free. It creates a unique Compose project and
removes its own containers, networks, and disposable volumes on exit. Docker's
port mappings determine whether the isolation check passes. A separate
listener on host port 5432 or 6379 makes that TCP check inconclusive.

For a cleanup failure test, set `SMOKE_EXPECTED_API_PORT` to a different port
for one invocation. This changes only the check's expectation.
