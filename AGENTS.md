# Project: Real-time workplace activity detection (final-year project, production-style)

## What this is
Manager-only platform: CCTV (RTSP) -> person detection + tracking -> face-based identity ->
rule-based activity events (phone use, prolonged inactivity, prolonged rest, extended interaction)
-> evidence clip -> manager dashboard. Read docs/PRD.md and docs/ARCHITECTURE.md before any task.

## Stack
Python 3.11, Ultralytics YOLO11, InsightFace, ONNX Runtime, FastAPI, SQLAlchemy 2 + Alembic,
PostgreSQL 16, Redis Streams, MinIO, MediaMTX, Next.js (TypeScript) + Tailwind + shadcn/ui,
Docker Compose, GitHub Actions, pytest, Playwright.

## Commands
- Start everything: `make up`   | Stop: `make down`
- Tests: `make test`            | Lint/format/typecheck: `make lint`
- Migrations: `make migrate` / `make revision m="message"`
Run `make lint test` before saying a task is done.

## Architecture rules (do not violate)
1. Three services: inference, api, web. They talk only via Redis Streams and REST.
2. Never run video/ML work inside API request handlers.
3. The organization is the root record. Every organization-owned table and query is scoped by org_id. Foreign keys between owned records include org_id.
4. Store events + short evidence clips only, never continuous raw video.
5. Cache a reliable face match per track. Clear it on track loss, stream reconnect, a later conflicting match, or consent withdrawal. Use bounded samples, never per-frame face recognition.
6. An activity fires only if a condition holds across a time window (N of M frames over T seconds).
7. Weak, conflicting, or missing face evidence means "Unidentified". A roster assignment is a hint only.
8. All thresholds/config come from environment or DB config, never hardcoded.

## Code rules
- Type hints everywhere; Pydantic models for all API input/output.
- Layering in api: router -> service -> repository. No business logic in routers.
- Small functions, explicit errors, structured JSON logs.
- Every feature ships with tests. Bug fix = failing test first.
- Ask before adding any dependency; pin versions; prefer well-maintained packages.

## Security rules (non-negotiable) - see docs/SECURITY.md
- Never commit secrets; use .env (gitignored) and keep .env.example updated.
- Parameterized queries only; validate all inputs.
- Every manager endpoint uses the RBAC dependency; enforce on the server.
- Never log face images, embeddings, passwords, or tokens. Keep face images, passwords, and embeddings out of public API responses. Only the authenticated internal inference endpoint may return encrypted templates.
- Set access and refresh tokens only in HttpOnly cookies. Keep them out of response bodies. Login and refresh do not require an access token.
- Serve clips, snapshots, and live video only through the API using short-lived signed URLs. Audit each URL issued.
- Do not run destructive commands (rm -rf, DROP, force-push) without explicit approval.

## Workflow
- Work on one branch per milestone or phase, one commit per task, never commit directly to main.
- One task at a time. For anything bigger than ~100 lines, write a short plan first.
- Update docs/ and docs/TASKS.md when behavior changes.
- Small commits, conventional messages (feat:, fix:, docs:, test:).
- If you learn a repo convention the hard way, add it to the nearest AGENTS.md.
- Use docs/DATA_MODEL.md for the MVP's encrypted template storage and review status. The interaction label is “Needs review” for new events.

## Demo mode
Follow the demo-mode ADRs in [docs/DECISIONS](docs/DECISIONS/) and the [demo architecture](docs/ARCHITECTURE.md#demo-mode) for the 20-day plan. The original stack remains the target production design. Keep the architecture, security, and privacy safeguards in force.

## Where to find things
docs/PRD.md scope | docs/ARCHITECTURE.md design | docs/DATA_MODEL.md schema | docs/API.md endpoints
docs/SECURITY.md threats+controls | docs/PRIVACY.md consent+retention | docs/EVALUATION.md metrics
docs/TASKS.md current sprint | docs/PROMPTS.md build order
