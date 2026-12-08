# Security
## Assets
Biometric embeddings, employee identities, evidence clips, camera credentials, manager accounts.
## Threats -> controls
- Account takeover -> argon2/bcrypt, rate limits and lockout, short-lived access tokens, refresh rotation and session revocation
- Privilege escalation -> server-side RBAC, tests for each role
- Cross-tenant leak -> scope queries by organization and use foreign keys that include `org_id`. Test that the database rejects cross-organization links.
- Biometric leak -> encrypt templates before writing them to the database, keep decrypted templates in memory, and keep photos and templates out of browser responses and logs.
- Media exposure -> keep storage and live sources private. Issue signed API URLs valid for at most five minutes and audit every issuance, including renewals.
- Camera credential theft -> encrypted storage, secrets via env/secret manager
- Injection/XSS/CSRF -> Pydantic validation, parameterized SQL, CSP, SameSite cookies, and CSRF checks for state-changing browser requests
- Supply chain -> pinned deps, pip-audit/npm audit in CI, Dependabot
- Network -> cameras on isolated VLAN, no public DB/Redis/RTSP, HTTPS via Caddy/Nginx

## Sessions

First-run setup requires a private generated environment token of at least 32 characters, origin and CSRF checks, and rate limiting. A weak configured token keeps setup unavailable and produces a log message that omits the token. Web and terminal manager creation use the same 15 to 128 character password rule and case-insensitive local blocklist. The database serializes setup with terminal manager creation and permanently records completion. Remove the setup token from local configuration after setup and use HTTPS outside local development.

Set access and refresh tokens only in HttpOnly cookies. Use Secure cookies over HTTPS and never include the tokens in response bodies or logs. Login and refresh do not require an access token. Refresh requires a valid refresh cookie, rotates it on use, and rejects reused or revoked sessions.

## Embedding keys

- Use authenticated encryption with a fresh nonce for each encrypted template. Bind the template to its organization and employee so moving ciphertext to another record fails.
- Store ciphertext, the nonce, and the key ID in PostgreSQL. Keep the keys in a secret manager or protected deployment secrets, separate from the database and its backups. Grant access only to the API worker and inference identities that need it for their assigned organizations. Keep keys out of source code, images, logs, and messages.
- Rotate keys by adding a new active key for writes, then re-encrypting existing records in small, retryable batches. Keep the previous key available only to authorized processes while records still use it. Refresh inference snapshots during rotation. Verify the batches and the backup restore process before retiring the old key. Keep any key needed to restore a retained backup in restricted recovery storage until that backup expires.
- Treat a suspected key leak as an incident. Revoke access, replace the key, clear affected in-memory templates and matches, and review the affected records and backups before restoring access.

## Media access

Authorize media requests in the API with a short-lived signed URL and a current manager session in the same organization. Bind the signature to the resource and session. Audit link issuance, live stream starts and snapshot requests with the manager ID, organization, resource ID and timestamp. Keep images, names and signed URLs out of audit records. Keep the bucket, MediaMTX and RTSP private.

The site owner removed blur under a closed-site policy. Faces are visible only to authorized managers. The site must restrict the monitored area to enrolled, consenting employees, post signage and give employees notice. [Privacy and consent](PRIVACY.md)
## Rules for AI-assisted development
Review every diff; no real secrets/face data in prompts; review any new dependency; no auto-approved destructive commands.

## Demo security review, 2 December 2026

The review covered manager authentication, organization isolation, the web proxy, worker authentication, biometric data, media grants, container exposure and dependency pins. The API and web containers run as unprivileged users. Their published ports use loopback. PostgreSQL and Redis have no published ports. The browser proxy allowlists manager resources and does not forward worker credentials.

| Severity | Finding and action |
|---|---|
| High, fixed | The internal template feed returned readable face vectors. The API now returns stored Fernet ciphertext and the worker decrypts in memory. The endpoint still requires a worker credential and filters by organization, active employee and current consent. Tests cover enrollment, withdrawal, wrong organization and an invalid encryption key. See `services/api/app/services/events.py:57` and `services/inference/worker/events.py:34`. |
| High, partially fixed | New snapshots display track numbers and visible faces. Older snapshots may contain names. Withdrawal removes templates and event identity links. Historical snapshots remain accessible to authorized managers pending implementation of withdrawal-based access blocking and retryable file deletion. |
| High, open | The scheduled job expires non-primary snapshots. Primary snapshots and events still lack scheduled expiry. Implement and verify expiry of evidence files and associated events, including retries and restoration from backups, before using real employee data. See `.env.example:29` and `docs/PRIVACY.md`. |
| Medium, fixed | A second session for the same manager could redeem the first session's media grant. Both issuance and redemption now require the issuing session ID alongside the manager, organization, resource and expiry. Existing grants must be reissued. See `services/api/app/services/media.py:19`. |
| Medium, open | The Windows worker listens on all interfaces for Docker access. The private HTTP connections carry bearer tokens, camera sources and enrollment traffic. Limit inbound access to the local Docker host and use authenticated TLS before extending the deployment to a shared network. See `scripts/start-inference.bat:4` and `services/api/app/core/config.py:21`. |
| Medium, open | Authenticated event uploads can spool to disk before the file-size check. Apply a streaming request-body limit before multipart parsing and test oversized uploads on a disposable service before a shared demo. See `services/api/app/routers/events.py:56`. |
| Medium, open | The encrypted vector does not authenticate its owning organization and employee as part of the payload. Add authenticated record context and a key-versioned migration before production use. See `services/api/app/services/employees.py:97`. |
| Low, open | A live identity overlay can briefly outlast withdrawal until the next feed refresh. The default interval is 30 seconds. Add active invalidation if immediate withdrawal from the live overlay is required. See `services/inference/worker/config.py:34`. |

The inference runtime now uses PyTorch 2.14.0 and torchvision 0.29.0 with the official CUDA 12.6 Windows wheels. To reproduce the GPU environment, install those two pins from `https://download.pytorch.org/whl/cu126` before installing the inference requirements. The API and inference requirement pins passed `pip-audit` and the web lockfile passed `npm audit`. The full-history Gitleaks scan uses a digest-pinned CLI image and an exception for one verified documentation fingerprint.

On the RTX 3050 Laptop GPU, the signed MJPEG endpoint delivered **9.36 FPS** across 60 frame intervals with **98.0 MiB** peak sampled PyTorch-reserved memory. The earlier run recorded 9.28 FPS and 98.0 MiB. The fixture repeated one test image in a video file, tracked four people, persisted an inactivity event in disposable PostgreSQL and retrieved its private snapshot through the API. These measurements cover the recorded-file path. Live hardware, browser rendering and identity accuracy require separate checks.

## Department access

A site operator can change a manager's department grants from the API environment using the local command below. Supply the actual organization, manager and allowed department UUIDs. An empty list following --departments grants access to zero departments. Use --all for site-wide access.

    python -m app.commands.manager_departments --org-id ORG --manager-id MANAGER --departments DEPARTMENT

Manager queries restrict rows by organization and assigned departments. Out-of-scope object lookups return 404. Evidence redemption also checks the issuing session and the recorded area. Moving a camera does not transfer old evidence. Review the counts-only retention audit separately from manager media access logs.

The scheduled supporting-snapshot cleanup introduced in revision 0014 addresses non-primary snapshots. General event expiry, primary evidence cleanup and the previously documented withdrawal-related media risks still require operational review.

## Security audit of c79d340

Reviewed the multi-camera branch on 8 December 2026 using source inspection and synthetic tests. The dashboard and inference controls have regression coverage. Real deployment settings, firewall rules, backups and employee records were outside the audit.

| Severity | Finding and corrective action |
| --- | --- |
| High | Consent withdrawal clears templates and identity links, but historical images can still show the person and remain accessible. Record affected evidence before clearing identity links, revoke media access immediately and queue retryable deletion. See `services/api/app/services/employees.py:67` and `services/api/app/routers/events.py`. |
| High | The retention job selects non-primary views. Bulk deletion hides scoped events and invalidates evidence access, but primary images and event rows can persist. Define expiry for primary evidence and preserve minimal replay records while purging expired content. See `services/api/app/services/monitor.py:80` and `services/api/app/repositories/events.py:106`. |
| Medium | The Windows worker binds to all interfaces over HTTP. Enforce a host firewall boundary and authenticated encrypted transport before shared-network use. See `scripts/start-inference.bat:4`. |
| Medium | The authenticated ingest route parses multipart data before checking the uploaded file length. Enforce a total request-size limit before parsing. See `services/api/app/routers/events.py:77`. |
| Medium | Encrypted templates lack authenticated organization and employee identifiers in their payload. Bind both identifiers and a key version to the encrypted record. See `services/api/app/services/employees.py:122`. |
| Medium | The web configuration defines no application Content Security Policy or anti-framing policy. Validate a policy against live feeds and evidence previews and verify headers at the serving edge. See `services/web/next.config.mjs:1`. |
| Medium | Manual face lookup compares against organization-wide templates. When the API suppresses an ineligible or out-of-scope identity, the response still carries the worker similarity score. Scope the comparison to authorized departments and suppress scores derived from inaccessible candidates. See `services/api/app/services/employees.py:148` and `services/inference/worker/main.py:116`. |
| Medium | Camera source validation checks scheme or file type, but allows manager-supplied destinations and video paths reachable by the worker. Restrict camera network destinations and permitted file roots at the worker and network boundary before shared use. See `services/inference/worker/vision.py:25`. |

**Checks performed.** Manager routes use a server-side role check, browser write requests check origin and CSRF headers, and evidence redemption checks the session and recorded department. Bulk alert deletion uses the same organization and area predicates as listing. The API and web image definitions select non-root runtime users. Compose binds published application ports to loopback. The production hardening items in the earlier review still apply.

Lint passed. The synthetic suite recorded 77 API, 34 inference and 19 web tests passing, with one skip. Gitleaks scanned 66 commits with the repository's existing fingerprint exception and reported zero leaks. npm audit reported zero known vulnerabilities in the web lockfile. pip-audit reported zero known vulnerabilities among the explicit API, API development and inference pins. The scan used --no-deps and did not resolve unlisted transitive packages. Container image CVEs and deployed HTTP headers were not assessed.
