# ADR-003 — Show an annotated MJPEG stream

**Status** — Accepted for demo mode.

**Decision** — The private inference service generates and serves annotated MJPEG so the dashboard can render video in an HTML `<img>`. The API forwards the stream bytes after authorizing the manager. Issue and audit a signed API URL and end the stream by expiry.

**Consequences** — MJPEG is simple to display and can use substantial bandwidth. Cap the frame rate and frame size. Use synthetic frames while live redaction or institutional approval is pending. Keep inference and camera endpoints private.

**Target production design** — Serve approved, redacted live video from private MediaMTX through the API using short segments and signed access. See [Architecture](../ARCHITECTURE.md#target-production-design).
