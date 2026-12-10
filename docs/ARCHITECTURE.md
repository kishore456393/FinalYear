# Architecture

The [20-day plan](TASKS.md) defines the final-year demo and its task order. The existing stack in [ADR-001](DECISIONS/ADR-001-stack.md), the MVP in [PRD](PRD.md), the original build order in [Prompts](PROMPTS.md), and the target production design below guide work after the demo. Apply [Security](SECURITY.md) and [Privacy and consent](PRIVACY.md) in both modes.

## Demo mode

1. **Run inference on Windows.** Use a Python 3.11 virtual environment so inference can access the GPU and webcam. PostgreSQL and the API run in Docker. Each camera has an encrypted private source for a video file, a webcam index, HTTP/MJPEG or RTSP. The worker shares the pose and phone models on one GPU execution thread. Active cameras take turns and maintain separate ByteTrack, rule and identity state. Department start and stop commands operate on all active camera records in that department. YOLO11 detects people and the tracker follows them within the current stream session. Omit source URLs from logs and API responses. [ADR-002](DECISIONS/ADR-002-demo-windows-inference.md)
2. **Generate annotated MJPEG in inference.** The dashboard displays it in an `<img>` through an API route that forwards bytes from the private inference service. Issuance is audited and the API checks the manager session, organization, signature, and expiry. End the stream by the URL expiry and stop the player if renewal fails. Use synthetic frames for tests and follow the closed-area consent policy for live use. [ADR-003](DECISIONS/ADR-003-demo-mjpeg.md)
3. **Poll for alerts every two seconds.** The manager dashboard fetches committed events through REST, catches up across pages, and deduplicates by event ID. [ADR-004](DECISIONS/ADR-004-demo-alert-polling.md)
4. **Post events through authenticated REST.** Inference retries with the original event ID and rule-firing timestamp. The API checks the worker's organization and camera, validates any employee link, and saves the event and its evidence status in one transaction. Redis Streams are part of the target production design and are optional for the demo profile. [ADR-005](DECISIONS/ADR-005-demo-event-ingest.md)
5. **Keep evidence on private disk.** Inference sends an annotated snapshot with visible faces and omits identity labels. The closed-area demo policy requires consent from everyone in view. The API stores them under organization-scoped keys and serves them through authenticated, signed, audited access. MinIO is part of the target production design. [ADR-006](DECISIONS/ADR-006-demo-disk-evidence.md)
6. **Match faces in inference memory.** A manager enrolls consenting volunteers. Keep the encrypted-template contract described below. The authenticated internal API supplies encrypted records only. Inference decrypts them in memory and expires stale sets. Refresh eligibility through authenticated REST and clear withdrawn identities. If eligibility cannot be confirmed, use **Unidentified**. [ADR-007](DECISIONS/ADR-007-demo-face-matching.md)

All manager routes require server-side role and organization checks. Store password hashes and send session tokens only in HttpOnly cookies. Keep secrets out of Git. Apply `org_id` to all organization-owned tables and queries, with tenant-scoped foreign keys.

## Target production design

```
IP cameras (RTSP) -> private MediaMTX -> API live video -> manager dashboard
        |
   Inference workers (GPU): sample 5-10 FPS -> YOLO -> tracker -> pose -> rules -> identity
        |  (Redis Stream: events)
   API worker -> PostgreSQL, private MinIO (redacted clips and snapshots)
        |
   FastAPI (REST + SSE) -> Next.js manager dashboard -> push/Telegram/email
```
### Services
- inference: samples video, tracks people, matches faces locally, and publishes events. Track state and decrypted templates live in memory.
- api: auth, roles, employee/camera/zone management, events, analytics, audit log, and signed media delivery. Background workers handle enrollment and event persistence.
- web: manager UI.
### Data flow for one event
1. When a rule fires, inference assigns a stable event ID. The publisher keeps that ID and the original rule-firing timestamp across retries.
2. The API worker inserts the event by organization and event ID. In the same database transaction, it records any pending evidence work. It acknowledges the Redis message only after that transaction commits. Replaying the message finds the same event and cannot create a duplicate.
3. Evidence work uses a deterministic object key based on the organization and event ID. Upload retries reuse that key. A cleanup job removes unreferenced objects after a grace period. The dashboard can show a committed alert while its evidence is pending or unavailable.
4. Notify the manager after the event commits. A manager can confirm or reject it. Extended interaction enters the normal review queue with status `new` and is displayed as “Needs review”. Review data is for human review. Any reuse for model training requires separate approval.

Measure the alert latency from the original rule-firing timestamp in inference to the first display of that committed alert in the manager's browser. The one-camera target is under five seconds at the 95th percentile, meaning at least 95% of alerts should arrive within the target. Use synchronized clocks and report the activity waiting time and clip readiness separately.

### Activity timing profiles

In Settings, choose Demo for short recordings (10 seconds of inactivity, 8 seconds of rest) or Shift for normal monitoring (60 and 30 seconds). Both presets use 3 seconds of sustained phone evidence. Save thresholds to apply the windows to the organization. Extended interaction keeps its configured duration. Editing individual windows can produce a custom configuration.

Activity timers use media time for files and monotonic time for live streams. A returning track ID retains its timers for up to 3 seconds. The worker checks enlarged upper-body crops for phones every 0.3 seconds and measures the duration of overlap near a wrist or nose.

Stillness and resting posture use time-based smoothing of the visible body points on each track. The worker setting `POSE_SMOOTHING_SECONDS` defaults to 0.35 seconds. Missing points stay missing, and a track reset clears the smoothed pose.

The motion rule normalizes keypoint displacement by the longer side of the person's box so a horizontal pose is measured on the person's full image extent. Live focus diagnostics show the worker's current motion limit, inactivity and resting timers, and resting posture status.

### Face enrollment and matching

- The API background worker uses the shared `ml/face` module to enroll employees after checking consent. It encrypts templates before storage and deletes temporary enrollment images. API request handlers hand off work without running face processing.
- Inference uses the same module to make face samples and match them in memory. It loads encrypted templates for active, consenting employees through authenticated internal REST, scoped to the worker's assigned organization and cameras. Only enrollment and inference workers decrypt templates, and they do so only in memory. The MVP compares vectors in memory and needs no database vector search.
- Scope track state to the organization, camera, and stream session. Cache a match once a bounded set of samples supports it. Clear the cached identity on track loss, stream reconnect, a later conflicting face match, or withdrawal. Run later checks at bounded intervals. After a confident match, retain the name on the same track until the organization setting **Unverified after (seconds)** expires (default 15). A confident match refreshes the timer. An inconclusive sample prompts an earlier retry. Brief tracking gaps up to the configured maximum preserve the cached match. Leave the track “Unidentified” after a conflict until fresh, consistent evidence supports a new match. A workstation roster is a review hint and never proves identity.
- Send a revocation notice after a withdrawal or deletion commits. Inference evicts the affected template and track matches and refreshes its versioned snapshot. Use a short configured validity window and fall back to “Unidentified” if the snapshot is stale. Check eligibility in the same transaction that saves an identity link, including manager corrections. Coordinate with withdrawal so an alert or correction in flight cannot restore a revoked match.

### Video access

Only the API exposes video, clips, or snapshots to the browser. It issues and audits short-lived, signed media URLs and checks the manager session and organization on use. Keep MediaMTX, cameras, and MinIO private. For the demo, follow the visible-face evidence policy in [Privacy and consent](PRIVACY.md).
### Scalability
Stateless API (scale horizontally); Redis queue decouples ingest from persistence; one inference worker per camera group; ONNX/TensorRT; event-only storage with retention; event indexes by organization and time.
### Failure handling
Camera drop -> backoff reconnect + health flag; Redis down -> workers retry; low confidence identity -> Unidentified; DB down -> events buffered in stream.
### Observability
/health endpoints, structured JSON logs, Prometheus metrics (fps, latency, queue depth), Grafana dashboard.
### Later deployment options
Compose -> Kubernetes, multi-GPU, cross-camera Re-ID.

## Multi-camera demo

Site records own departments, areas and cameras. The shared budget defaults to 10 FPS, with a minimum target of 2 FPS for each of two or more active cameras. Six active cameras therefore target 12 FPS. Further starts enter a FIFO waiting queue. Signed tile streams default to 320 pixels wide and 2 FPS. Focus mode uses the full annotated image.

Camera mode determines station evidence. A single-workstation camera can have one station ID. For several workstations, the bottom centre of a track box must select an unambiguous marked station. Direct observations can support another camera in the same department when both see the same configured station at overlapping times. Expired observations, conflicts, multiple occupants in one view and withdrawn eligibility limit propagation. A manual shift assignment is available for manager review. It never establishes identity.

Live video labels use the registered employee code and name for both direct matches and identities supported by another camera. A box without a confirmed identity shows its temporary camera track number and **Unidentified**. Evidence images omit the employee code and name.

The API maintenance task polls frame freshness every five seconds by default. The reporting denominator is observed camera time, summed across cameras for a department. A delayed observation following a live period records the unverified interval as uncovered. Each evidence view retains its recording area. See [browser checks and benchmark conditions](MULTI_CAMERA_DEMO.md).
