---
name: fastapi-endpoint
description: Create a new FastAPI endpoint following the project's router-service-repository pattern with Pydantic schemas, RBAC, org scoping, audit logging, and tests.
---
# Steps
1. Check docs/API.md; update it first if the endpoint is new.
2. Schemas in app/schemas (request/response, no embeddings or secrets).
3. Repository: async SQLAlchemy queries, ALWAYS filtered by org_id.
4. Service: business rules; raise typed domain errors.
5. Router: thin; add `Depends(require_role(...))`; map errors to HTTP codes.
6. Write an audit_log entry for any read of sensitive data (events, clips, employees).
7. Tests: success, validation error, unauthorized, wrong-org access (must 404/403).
8. Run `make lint test`.
