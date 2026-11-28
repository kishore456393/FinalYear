# API (v1)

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

## Session and media access

- Login and refresh work without an access token. Refresh requires a valid refresh cookie. Both tokens travel only in HttpOnly cookies and never appear in response bodies. Use Secure cookies over HTTPS, SameSite, and CSRF checks on state-changing routes.
- Record the audit entry before returning each signed media URL, including renewals. Media URLs expire within five minutes. On each request, the API checks the signed resource, expiry, current manager session, organization, and whether the media is still available. The live player uses short segments and stops if renewal fails.
- Serve media through the API without redirecting the client to MinIO, MediaMTX, or the camera. Keep signed URLs out of logs. Media responses use private, no-store caching.

## Face enrollment and inference

Enrollment accepts a bounded upload, checks consent, and hands it to an API background worker. The worker uses the shared `ml/face` module and checks consent again before saving. The public API returns enrollment status and never returns photos or embeddings.

An authenticated internal inference endpoint supplies a versioned set of encrypted templates for active, consenting employees in the worker's assigned organization. It checks the worker's camera assignment. The response contains the encrypted templates and only the metadata needed to decrypt and match them. Inference decrypts and matches locally in memory. The internal endpoint is unavailable to browser users.
