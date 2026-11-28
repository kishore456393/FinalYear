# API skeleton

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
