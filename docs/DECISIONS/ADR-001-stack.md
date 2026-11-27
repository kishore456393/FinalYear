# ADR-001: Core stack
Status: accepted
Decision: Python (YOLO11, InsightFace), FastAPI, PostgreSQL, Redis Streams, MinIO, Next.js, Docker Compose. Store encrypted face templates in PostgreSQL and match them in inference memory for the MVP.
Why: one language for ML and API, open source, production-proven, simple to demo.
Consequences: Record the source, version, and license of the exact packages and model weights. Confirm with the institution that the licenses allow the intended demo, workplace pilot, and any distribution before proceeding. Academic use alone does not settle what a particular model license permits.
