# ADR-006 — Store demo evidence on private disk

**Status** — Accepted for demo mode.

**Decision** — Store redacted snapshots and short clips on private disk using opaque, organization-scoped keys. Serve them only through an authenticated API endpoint using signed, short-lived, audited URLs.

**Consequences** — Disk keeps the laptop setup small. Enforce retention and withdrawal cleanup. Treat failed redaction as unavailable evidence and keep continuous video out of storage.

**Target production design** — Store redacted evidence in private MinIO with the same API access checks. See [Architecture](../ARCHITECTURE.md#target-production-design).
