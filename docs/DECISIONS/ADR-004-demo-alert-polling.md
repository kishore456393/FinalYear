# ADR-004 — Poll for new alerts every two seconds

**Status** — Accepted for demo mode.

**Decision** — The authenticated manager dashboard polls the API every 2 seconds for committed events.

**Consequences** — Deduplicate by event ID and catch up across pages after interruptions. Stop polling when the page closes or the session can no longer be renewed. Measure the time from the rule firing to the alert appearing in the browser.

**Target production design** — Deliver committed alerts over SSE and add approved notification channels. See [Architecture](../ARCHITECTURE.md#target-production-design).
