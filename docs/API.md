# API (v1)

## Demo mode

### Manager sign-in design

Managers can delete one report event with `DELETE /events/{id}`. A successful request returns 204, audits the deletion and invalidates access through previously issued snapshot links.

The Alerts page uses `DELETE /events` to delete every alert in the manager’s accessible departments, including alerts outside the current filters. It returns `{"deleted": 24}` with the number deleted, or zero if there are no alerts in scope. It records a bulk deletion audit entry and revokes access to the deleted alerts and their snapshot links.

In the demo, managers can edit employees with `PATCH /employees/{id}` and delete them with `DELETE /employees/{id}`. Delete returns 204, removes the employee, consent history and face templates, and clears employee references on events so reports show Unidentified. Both routes enforce organization scope and browser write checks.

Employee responses include saved capture poses and quality scores. `DELETE /employees/{id}/enroll/{pose}` removes one capture and requests an inference refresh. Use the existing enrollment POST to capture that pose again. The browser displays pose placeholders because enrollment photos are discarded.

First-run setup uses `GET /auth/setup` to indicate availability and `POST /auth/setup` to create the first demo manager. Setup requires a configured setup token, browser origin and CSRF checks, and is rate limited. It returns 404 once permanently closed. The token and password are accepted only in the request body and are never returned or logged.

For the local single-organization demo, the API uses `AUTH_ORG_ID` from server configuration and looks up the manager within that organization. Send `POST /auth/login` with JSON fields `email` and `password`, the configured `FRONTEND_ORIGIN` in the `Origin` header, and `X-CSRF-Protection: 1`. A frontend on another port uses a credentialed request. Login normalizes the email the same way as the bootstrap command. Invalid credentials, an inactive account, a wrong role, and a wrong organization all receive the same generic `401`. Invalid request fields receive a generic `422`.

Successful login returns `204 No Content` and issues a 10-minute access JWT and an eight-hour refresh JWT by default. Both cookies are host-only, HttpOnly, Secure by default, and SameSite=Lax. The `access_token` cookie uses path `/` and `refresh_token` uses `/auth`. Store the signing key in the environment with at least 32 bytes of randomly generated secret material. Login is unavailable until an organization is configured.

The single demo process limits all login attempts per account, per client IP, and across the service. When a limit is reached, the API returns `429` with `Retry-After` in seconds. These counters reset on restart. Use HTTPS and `COOKIE_SECURE=true` in production. Test the same setting in the demo browser on `http://localhost` and use local HTTPS if the browser requires it.

| Method | Path | Session behavior |
|---|---|---|
| GET | /auth/session | Return the current manager's `user_id`, `org_id`, and `role` after validating the access cookie and checking the active session and current account in PostgreSQL. |
| POST | /auth/refresh | Use only the refresh cookie. Rotation replaces both cookies, keeps the original session expiry, and invalidates the prior refresh token. Reusing a rotated token revokes the entire session. |
| POST | /auth/logout | Use a valid access cookie to revoke the session in PostgreSQL and clear both cookies. |

Refresh, logout, and authenticated browser writes require the configured `Origin` and `X-CSRF-Protection: 1`. The session endpoints have a separate per-IP and service-wide rate limit. The frontend should send one refresh request at a time. Sign in again if the session is revoked or expired.

Use the session, pagination, and authorization rules below. Managers can list and add employees, record or withdraw consent, enroll faces, view alerts and reports, review events, export CSV, and open approved media within their organization. Browser responses contain enrollment status and identity results. Keep photos, readable embeddings, camera source values, and credentials out of responses and logs.

| Contract | Demo behavior |
|---|---|
| Employees and enrollment | `GET/POST /employees`, `POST /employees/{id}/consent`, enrollment and enrollment status, and consent withdrawal are manager routes in demo mode. Accept bounded camera captures or uploads and check consent before processing and saving. |
| Inference templates | An authenticated internal REST route returns encrypted templates plus version, expiry, and required metadata for active, consenting employees in the assigned organization. It checks camera assignment. Only inference can read the feed. Decryption and matching happen in inference memory. |
| Event ingest and evidence | Inference uses authenticated internal REST to post events and attach an annotated snapshot. The API scopes the credential to the assigned organization and camera, checks that any employee link is still eligible, and saves one row per stable event ID. Objects on private disk use opaque keys. |
| Events and alerts | The Live Alerts page polls `GET /events` every 2 seconds for committed events. Use an addition cursor that can catch late-arriving events and page through a backlog. Keep date, employee, activity, and status filters for reports. The report CSV uses the same filters and escapes formula-like values. |
| Event review | A manager can confirm or reject through `PATCH /events/{id}`. Record the actor, time, and change. New extended-interaction events display **Needs review**. |
| Live view | The existing live URL flow issues an audited, signed API URL. The API authorizes the manager and forwards private, annotated MJPEG bytes from inference to the dashboard `<img>`. End access by expiry and stop playback if renewal fails. The closed-area demo shows visible faces. |
| Evidence playback | The existing evidence URL flow checks the signature, expiry, current manager session, organization, and availability. Serve snapshots from private disk with private, no-store caching. |
| Readiness | `GET /ready` checks PostgreSQL in demo mode. Redis readiness, MinIO storage, and SSE alerts belong to the target production design. |

See the [demo architecture and decisions](ARCHITECTURE.md#demo-mode).

## Target production contract

Except for login, refresh, and the two health probes, browser routes require a valid access cookie. The API enforces roles and organization scope on the server.

| Method | Path | Role | Purpose |
|---|---|---|---|
| POST | /auth/login | public (rate-limited) | Verify credentials and set access and refresh cookies |
| POST | /auth/refresh | valid refresh cookie (rate-limited) | Rotate the refresh cookie and issue a new access cookie |
| POST | /auth/logout | valid session | Revoke the session and clear its cookies |
| GET/POST | /employees | admin | List / create employee |
| POST | /employees/{id}/enroll | admin | Upload face images for background enrollment with active consent and return a job ID |
| GET | /employees/{id}/enroll/{job_id} | admin | Check the enrollment job status |
| POST | /employees/{id}/consent/withdraw | admin | Stop matching immediately and start privacy cleanup |
| DELETE | /employees/{id} | admin | Start employee deletion and privacy cleanup |
| GET/POST | /cameras, /cameras/{id}/zones | admin | Manage cameras and zones |
| GET | /events?from&to&activity&employee&status | manager | List events (paginated) |
| GET | /events/{id} | manager | Event detail and evidence availability |
| POST | /events/{id}/evidence-url | manager | Issue one audited API URL for a redacted clip or snapshot |
| POST | /cameras/{id}/live-url | manager | Issue one audited API URL for live video |
| GET | /media/{resource} | manager with valid signed URL | Serve approved media through the API |
| PATCH | /events/{id} | manager | Confirm / reject / reassign identity |
| GET | /analytics/summary | manager | Counts, idle time per shift/zone |
| GET | /stream/alerts | manager | SSE live alerts |
| GET | /health | public | Liveness returns 200 with `{"status":"ok"}` while the API is running |
| GET | /ready | public | Readiness returns 200 with `{"status":"ready"}` if PostgreSQL and Redis respond, or 503 with `{"status":"unavailable"}` otherwise |
Errors use RFC 7807-style JSON. Pagination: `limit`, `cursor`.
The `/health` and `/ready` probes use the status responses shown above, including the readiness 503 response, as an exception to the general error format.

### Session and media access

- Login and refresh work without an access token. Refresh requires a valid refresh cookie. Both tokens travel only in HttpOnly cookies and never appear in response bodies. Use Secure cookies over HTTPS, SameSite, and CSRF checks on state-changing routes.
- Record the audit entry before returning each signed media URL, including renewals. Media URLs expire within five minutes. On each request, the API checks the signed resource, expiry, current manager session, organization, and whether the media is still available. The live player uses short segments and stops if renewal fails.
- Serve media through the API without redirecting the client to MinIO, MediaMTX, or the camera. Keep signed URLs out of logs. Media responses use private, no-store caching.

### Face enrollment and inference

Enrollment accepts a bounded upload, checks consent, and hands it to an API background worker. The worker uses the shared `ml/face` module and checks consent again before saving. The public API returns enrollment status and never returns photos or embeddings.

An authenticated internal inference endpoint supplies encrypted templates for active, consenting employees in the worker's assigned organization. It includes each employee's internal ID, registered employee code, name, and department assignment so the worker can match and label live tracks. Inference decrypts and matches locally in memory. The internal endpoint is unavailable to browser users.

## Multi-camera manager routes

| Method and path | Behavior |
|---|---|
| GET /departments | Visible current departments with nested areas. Reports can request `?include_archived=true` under the same department access rules. |
| POST /departments, PATCH or DELETE /departments/{id} | Create, rename or archive a department. DELETE accepts an optional `move_to` department UUID to transfer its stopped cameras and employees before archiving. Both departments must be accessible. Archived names remain reserved and their history remains available. |
| POST /departments/{id}/areas, PATCH or DELETE /areas/{id} | Manage rooms |
| PATCH /cameras/{id}/area | Move a stopped camera to an accessible area |
| DELETE /cameras/{id} | Remove a stopped camera from setup and revoke its live access. Keep its historical records. Returns 409 while running. |
| POST /departments/{id}/start or /stop | Per-camera results for a department command |
| GET or POST /departments/{id}/roster, DELETE /departments/{id}/roster/{shift} | List, add or remove shift hints |
| POST /events/views/{id}/evidence-url | Issue a session-bound link to an available individual view |
| GET /reports/coverage | Per-camera, per-recording-area durations and uncovered ranges; optional start/end timestamps with UTC offsets |

Camera create/edit accepts mode, station_id and regions. Regions specify station_id, left, top, right and bottom in fractional image coordinates. GET /events includes ordered views with the primary first. Reports filter and export these views in the browser. GET/PATCH /settings includes shared_fps, minimum_camera_fps, active_camera_cap, fusion_window_seconds and retention_days. The maintenance poll applies the saved budget to the worker. Signed live grants also support tile=true on the media request.

### Worker event body budget

Authenticated POST /internal/events accepts one event field and one JPEG. The API
checks the declared and streamed request size before multipart parsing. The total
budget is MAX_IMAGE_BYTES plus EVENT_OVERHEAD_BYTES (defaults 4 MiB plus 64 KiB).
The image itself remains limited to MAX_IMAGE_BYTES. Oversized requests get HTTP
413. Configure an equivalent limit at the ingress layer and allow for concurrent
requests when sizing memory. The existing worker treats 413 as a permanent error.

## Monitoring and review (0016)

- GET /cameras adds face_quality counts, references_ready, frame_age_seconds,
  reconnects, stale, cpu_percent and ram_percent. Existing FPS, latency and
  reserved GPU memory remain available. Quality is a rolling aggregate of
  QUALITY_WINDOW_SAMPLES face attempts (default 60).
- POST /internal/events accepts optional threshold_seconds and partner_id.
  The latter is restricted to extended_interaction. The employee must be
  eligible and in the camera department or permitted site pool. Withdrawal
  clears both employee and partner links. GET /events includes partner_identity,
  threshold_seconds and rejection_reason. Missing historical values are null.
- PATCH /events/{key} accepts rejection_reason with rejected status. Supported
  values are wrong_activity, wrong_person, duplicate and insufficient_evidence.
- GET and PATCH /settings include primary_retention_days (0 through 3650).
  Zero disables primary cleanup. Preserve the full settings object on save.
  Primary media grants and retrieval check the availability of the primary view.
- GET /settings/audit returns up to 100 recent organization actions to site-wide
  managers only. Each row includes at, action, user_id and target_id.
