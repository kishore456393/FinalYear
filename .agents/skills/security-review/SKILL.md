---
name: security-review
description: Review a diff or feature against the project's security checklist (auth, RBAC, tenancy, secrets, biometric data handling, dependencies, Docker) and report findings by severity.
---
# Checklist
- AuthN/Z: every endpoint has RBAC; no client-only checks; JWT expiry and refresh correct; login rate-limited.
- Tenancy: every query filtered by org_id; add a cross-tenant test.
- Input: Pydantic validation; no string-built SQL; file/URL inputs sanitized.
- Biometrics: embeddings never in responses/logs; stored separately; consent exists; delete path works.
- Secrets: none in code/logs/Docker images; .env.example updated.
- Evidence: signed URLs only, short TTL; bucket not public.
- Transport: HTTPS, secure cookies, CORS limited, security headers set.
- Dependencies: run `pip-audit` and `npm audit`; flag new/unpinned packages.
- Docker: non-root user, no exposed DB/Redis ports, minimal images.
- Output: list findings as Critical/High/Medium/Low with file:line and a fix.
