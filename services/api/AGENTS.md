# API service rules
- FastAPI, async, SQLAlchemy 2 async, Alembic migrations for every schema change.
- Structure: app/routers, app/services, app/repositories, app/schemas, app/core (config, security, deps).
- Auth: argon2/bcrypt hashing, short-lived JWT access + refresh tokens, RBAC dependency `require_role("manager")`.
- Add rate limiting on /auth/*. CORS restricted to configured frontend origin.
- Consume Redis Stream `events` in a separate worker, not in request handlers.
- Never return embeddings. Evidence = presigned MinIO URL (<= 5 min).
- Write an audit_log row whenever a manager views an event, clip, or employee record.
- Endpoints must match docs/API.md; update it when they change.
