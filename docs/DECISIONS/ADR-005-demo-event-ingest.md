# ADR-005 — Send events through authenticated REST

**Status** — Accepted for demo mode.

**Decision** — Inference posts events directly to an authenticated internal API endpoint. Scope the worker credential to its organization and camera. Persist the event and its evidence status together, using the organization and stable event ID to make retries safe.

**Consequences** — Use bounded retries and preserve the original rule-firing time. Events can be lost during a long outage or worker restart. Demo readiness checks PostgreSQL. Redis Streams are optional for the demo profile.

**Target production design** — Use Redis Streams for durable buffering and acknowledge events after the database commits. See [Architecture](../ARCHITECTURE.md#target-production-design).
