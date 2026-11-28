# ADR-007 — Match faces in inference memory

**Status** — Accepted for demo mode.

**Decision** — Keep encrypted templates in PostgreSQL. The authenticated, organization- and camera-scoped internal API sends encrypted records to inference. Inference decrypts eligible templates in memory and matches InsightFace embeddings locally.

**Consequences** — Keep readable embeddings and enrollment photos out of responses and logs. Require current written consent, refresh and expire template sets, and clear affected matches on withdrawal. Display **Unidentified** on weak or conflicting evidence or stale templates.

**Target production design** — Keep in-memory matching and encrypted storage. Add independent worker scaling and managed key rotation. See [Architecture](../ARCHITECTURE.md#target-production-design).
