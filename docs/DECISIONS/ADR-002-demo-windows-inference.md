# ADR-002 — Run demo inference on Windows

**Status** — Accepted for demo mode.

**Decision** — Run inference directly on Windows in a Python 3.11 virtual environment for GPU and webcam access. Run PostgreSQL and the API in Docker. Select one active source using a private `source` setting that accepts a video file, webcam index `0`, phone HTTP/MJPEG URL, or CCTV RTSP URL.

**Consequences** — Keep camera URLs in private local configuration. Use safe source labels and error codes in logs and responses. Check Windows-to-API connectivity and measure memory with one active feed.

**Target production design** — Deploy managed inference workers and use private MediaMTX for approved RTSP feeds. See [Architecture](../ARCHITECTURE.md#target-production-design).
