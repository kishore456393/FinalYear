# Architecture
```
IP cameras (RTSP) -> private MediaMTX -> API live video -> manager dashboard
        |
   Inference workers (GPU): sample 5-10 FPS -> YOLO -> tracker -> pose -> rules -> identity
        |  (Redis Stream: events)
   API worker -> PostgreSQL, private MinIO (redacted clips and snapshots)
        |
   FastAPI (REST + SSE) -> Next.js manager dashboard -> push/Telegram/email
```
## Services
- inference: samples video, tracks people, matches faces locally, and publishes events. Track state and decrypted templates live in memory.
- api: auth, roles, employee/camera/zone management, events, analytics, audit log, and signed media delivery. Background workers handle enrollment and event persistence.
- web: manager UI.
## Data flow for one event
1. When a rule fires, inference assigns a stable event ID. The publisher keeps that ID and the original rule-firing timestamp across retries.
2. The API worker inserts the event by organization and event ID. In the same database transaction, it records any pending evidence work. It acknowledges the Redis message only after that transaction commits. Replaying the message finds the same event and cannot create a duplicate.
3. Evidence work uses a deterministic object key based on the organization and event ID. Upload retries reuse that key. A cleanup job removes unreferenced objects after a grace period. The dashboard can show a committed alert while its evidence is pending or unavailable.
4. Notify the manager after the event commits. A manager can confirm or reject it. Extended interaction enters the normal review queue with status `new` and is displayed as “Needs review”. Review data is for human review. Any reuse for model training requires separate approval.

Measure the alert latency from the original rule-firing timestamp in inference to the first display of that committed alert in the manager's browser. The one-camera target is under five seconds at the 95th percentile, meaning at least 95% of alerts should arrive within the target. Use synchronized clocks and report the activity waiting time and clip readiness separately.

## Face enrollment and matching

- The API background worker uses the shared `ml/face` module to enroll employees after checking consent. It encrypts templates before storage and deletes temporary enrollment images. API request handlers hand off work without running face processing.
- Inference uses the same module to make face samples and match them in memory. It loads encrypted templates for active, consenting employees through authenticated internal REST, scoped to the worker's assigned organization and cameras. Only enrollment and inference workers decrypt templates, and they do so only in memory. The MVP compares vectors in memory and needs no database vector search.
- Scope track state to the organization, camera, and stream session. Cache a match once a bounded set of samples supports it. Clear the cached identity on track loss, stream reconnect, a later conflicting face match, or withdrawal. Run later checks only on configured triggers or intervals. Leave the track “Unidentified” after a conflict until fresh, consistent evidence supports a new match. A workstation roster is a review hint and never proves identity.
- Send a revocation notice after a withdrawal or deletion commits. Inference evicts the affected template and track matches and refreshes its versioned snapshot. Use a short configured validity window and fall back to “Unidentified” if the snapshot is stale. Check eligibility in the same transaction that saves an identity link, including manager corrections. Coordinate with withdrawal so an alert or correction in flight cannot restore a revoked match.

## Video access

Only the API exposes video, clips, or snapshots to the browser. It issues and audits short-lived, signed media URLs and checks the manager session and organization on use. Keep MediaMTX, cameras, and MinIO private. Redact stored evidence before upload as described in [Privacy and consent](PRIVACY.md).
## Scalability
Stateless API (scale horizontally); Redis queue decouples ingest from persistence; one inference worker per camera group; ONNX/TensorRT; event-only storage with retention; event indexes by organization and time.
## Failure handling
Camera drop -> backoff reconnect + health flag; Redis down -> workers retry; low confidence identity -> Unidentified; DB down -> events buffered in stream.
## Observability
/health endpoints, structured JSON logs, Prometheus metrics (fps, latency, queue depth), Grafana dashboard.
## Future
Compose -> Kubernetes, multi-GPU, cross-camera Re-ID.
