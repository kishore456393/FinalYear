# Data model (PostgreSQL 16)

The organization is the root record. Each organization-owned table has an `org_id`. Foreign keys to another organization-owned row include `org_id` so the database rejects cross-organization links.

## Demo mode

- A singleton setup record stores whether first-run setup is permanently closed and the demo organization selected by successful setup. Creation of the record, organization, and first manager is transactional and serialized with the terminal bootstrap command. Existing databases with users are marked closed during migration.

- Keep the organization scope and foreign keys below. Demo manager accounts use Argon2id in `password_hash` and the `manager` role. The bootstrap command trims and lowercases email before saving. Email remains globally unique. Credential lookups also filter by `org_id`. Only `is_active = true` allows sign-in.
- PostgreSQL stores manager sessions by `(org_id, id)`. Each row references `(org_id, user_id)` in `users`. It holds the current refresh token ID's SHA-256 digest, the original expiry, and a nullable revocation timestamp. Refresh updates the digest in a transaction that locks the session row. Raw tokens live only in the cookies.
- A camera row identifies the organization-scoped camera used for events. Private camera sources use the existing encrypted source column. The browser receives a masked label. Keep source paths, URLs, and credentials out of responses and logs.
- Store only encrypted face templates with the employee and model version. The authenticated internal API sends encrypted records only. Inference decrypts and compares in memory. When identity is unreliable, store no employee link or identity confidence and show **Unidentified**.
- Insert events idempotently by `(org_id, id)` through authenticated REST, with evidence initially pending. Keep `snapshot_key` and `clip_key` as opaque references to private evidence files. The current demo stores annotated snapshots with visible faces. Mark evidence ready only after the file is saved. Apply the same evidence lifecycle, review states, and media audit rules below.

## Target production schema

```sql
CREATE TABLE orgs (id uuid PRIMARY KEY, name text NOT NULL, created_at timestamptz DEFAULT now());
CREATE TABLE users (id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs, email text UNIQUE NOT NULL,
  password_hash text NOT NULL, role text NOT NULL CHECK (role IN ('admin','manager')), is_active bool DEFAULT true,
  created_at timestamptz DEFAULT now(), UNIQUE (org_id, id));
CREATE TABLE employees (id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs, employee_code text NOT NULL,
  full_name text NOT NULL, department text, is_active bool DEFAULT true,
  UNIQUE (org_id, id), UNIQUE (org_id, employee_code));
CREATE TABLE consents (id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs, employee_id uuid NOT NULL,
  purpose text NOT NULL, given_at timestamptz NOT NULL, withdrawn_at timestamptz,
  FOREIGN KEY (org_id, employee_id) REFERENCES employees (org_id, id));
CREATE TABLE face_embeddings (id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs, employee_id uuid NOT NULL,
  ciphertext bytea NOT NULL, nonce bytea NOT NULL, key_id text NOT NULL, model_version text NOT NULL,
  created_at timestamptz DEFAULT now(),
  FOREIGN KEY (org_id, employee_id) REFERENCES employees (org_id, id) ON DELETE CASCADE);
CREATE TABLE cameras (id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs, name text NOT NULL,
  rtsp_url_encrypted text NOT NULL, location text, is_active bool DEFAULT true, UNIQUE (org_id, id));
CREATE TABLE zones (id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs, camera_id uuid NOT NULL,
  name text NOT NULL, polygon jsonb NOT NULL, assigned_employee_id uuid, shift text,
  UNIQUE (org_id, camera_id, id),
  FOREIGN KEY (org_id, camera_id) REFERENCES cameras (org_id, id),
  FOREIGN KEY (org_id, assigned_employee_id) REFERENCES employees (org_id, id));
CREATE TABLE events (id uuid NOT NULL, org_id uuid NOT NULL REFERENCES orgs, camera_id uuid NOT NULL, zone_id uuid,
  employee_id uuid, identity_confidence real, activity text NOT NULL
  CHECK (activity IN ('phone_use','inactivity','resting','extended_interaction')),
  started_at timestamptz NOT NULL, ended_at timestamptz, rule_fired_at timestamptz NOT NULL, confidence real,
  status text NOT NULL DEFAULT 'new' CHECK (status IN ('new','confirmed','rejected')),
  evidence_status text NOT NULL DEFAULT 'pending' CHECK (evidence_status IN ('pending','ready','unavailable')),
  clip_key text, snapshot_key text, created_at timestamptz DEFAULT now(),
  PRIMARY KEY (org_id, id),
  FOREIGN KEY (org_id, camera_id) REFERENCES cameras (org_id, id),
  FOREIGN KEY (org_id, camera_id, zone_id) REFERENCES zones (org_id, camera_id, id),
  FOREIGN KEY (org_id, employee_id) REFERENCES employees (org_id, id));
CREATE INDEX events_org_ts ON events (org_id, started_at DESC);
CREATE INDEX events_org_emp ON events (org_id, employee_id, started_at DESC);
CREATE TABLE audit_log (id bigserial PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs, user_id uuid NOT NULL,
  action text NOT NULL, target_type text, target_id uuid, at timestamptz DEFAULT now(), ip inet,
  media_url_expires_at timestamptz,
  FOREIGN KEY (org_id, user_id) REFERENCES users (org_id, id));
```
### Target production storage notes

- Store only encrypted templates in PostgreSQL. Inference loads encrypted records for its organization and decrypts and compares them in memory. There is no database vector index. See [Security](SECURITY.md) for keys and rotation.
- Use the same event ID on every retry. Insert the event and its pending evidence state together. Acknowledge the Redis message only after commit. Process evidence independently with deterministic object keys. Set it to unavailable if the clip cannot be recovered.
- Only a redacted object in the event's organization can be marked ready. Keep the object IDs needed for privacy cleanup in a restricted, durable record until cleanup and applicable backups expire. Clear links and remove objects and pending uploads under [Privacy and consent](PRIVACY.md).
- Use `new`, `confirmed`, and `rejected` for review status. Display a new extended-interaction alert as “Needs review”.
- Audit targets can refer to several resource types. Validate the target's organization when writing the record. Record each signed media URL's expiry and omit the URL itself.
## Demo deletion

Single-event and bulk alert deletion record `events.deleted_at` so a retried ingest cannot recreate the event. The event and its snapshot are inaccessible through the manager API after deletion. Scheduled expiry currently removes supporting images only. Primary files can persist after dashboard deletion.

Employee deletion clears event identity links and deletes the employee, consent records and face templates. Events and their snapshots are retained because snapshots do not record all people shown. Existing rows marked with `employees.deleted_at` still reserve their codes within their organization.

## Multi-camera schema through revision 0014

| Revision | Records and purpose |
|---|---|
| 0010 | Departments and areas use composite organization keys. Each camera has an area, each employee has a department, and each event stores its recording area. Manager grants and local operator changes are recorded separately. |
| 0011 | Event views map source event IDs to a stable event. A unique index permits one primary view per event. Each view records its camera, recording area, snapshot key, capture time and clarity score. Legacy events receive one primary view. |
| 0012 | Existing cameras default to single-workstation mode with a null station. Several-workstation cameras have no camera-wide station. |
| 0013 | Camera regions store normalized rectangle coordinates and station UUIDs. Shift assignments reference an organization-scoped department and employee, a station, and a start/end time. |
| 0015 | Departments have an archive flag. Archived departments retain their original names, access rules, and historical records. Camera setup, live controls, and new employee assignments use current departments. |
| 0014 | Coverage periods record live or uncovered time for a camera in its recording area. Retention runs record only the organization, time and removal/failure counts. |

The primary event ID survives selection of a clearer camera. Retained view IDs support replay even after a supporting snapshot expires. Empty locations can be deleted while referenced history prevents deletion. [Migration SQL](MULTI_CAMERA_DEMO.md#migration-sql)
