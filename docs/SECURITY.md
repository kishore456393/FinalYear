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

Authorize media requests in the API with both the signed URL and a current manager session in the same organization. Bind the signature to the resource and session. Record the manager, organization, resource, issue time, and expiry without recording the signed URL. Keep the bucket, MediaMTX, and RTSP private. See [Privacy and consent](PRIVACY.md) for redaction and deletion.
## Rules for AI-assisted development
Review every diff; no real secrets/face data in prompts; review any new dependency; no auto-approved destructive commands.
