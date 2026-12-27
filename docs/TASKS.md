# 20-day demo plan

## In progress

- Replace the [temporary patched Pillow source build](DEPENDENCIES.md#temporary-pillow-source-pin-after-run-55) with a fixed stable wheel when available.
- [Monitoring and review](MONITORING.md) adds face quality, camera health, worker performance, rule explanations, second participants, rejection feedback, optional primary image expiry and recent audit history. Verify migration 0016 in staging.

- Added an event request size limit before form parsing and dashboard browser policies. Verify the [deployment checklist](DEPLOYMENT_REVIEW.md) in staging before a shared rollout.

- Cameras now sets up one department at a time. Managers can add a new camera or move a stopped camera, then start detection for the department and watch its feeds in Live.
- Cameras supports confirmed deletion of stopped cameras and archives departments after their cameras and employees are removed or reassigned. Live shows active departments. Employees uses the original registration and enrollment screen.
- Camera identity matching uses the camera department and Unassigned employees. Department deletion can transfer stopped cameras and employees to a selected department before archiving.
- The inference worker smooths brief keypoint jumps before measuring stillness and resting posture. Sustained movement, missing pose evidence, and expired tracks still interrupt the rules.
- Stillness uses the longer side of the person’s box, including when they are lying down. The Live rule overlay shows active inactivity and resting timers for each track.
- Live boxes show the registered employee code and name on direct matches and on unambiguous same-department, same-station views that borrow the match.
- The README documents fresh Windows setup from GitHub. The browser checklist covers schema revision 0015, department setup and deletion, and department-scoped employee enrollment.

- Multi-camera M1?M7 implemented on feat/multi-camera. Disposable migration and synthetic checks passed. The browser walkthrough and real-world evaluation are pending. See [Multi-camera demo](MULTI_CAMERA_DEMO.md).

- Employee deletion releases the code and unlinks retained events. The edit drawer manages individual captures by pose and quality. Removal and profile edits request an inference refresh.

- The closed-site build shows clear media to authorized managers and audits live stream starts and snapshot requests. See [the site policy](PRIVACY.md#closed-site-video-policy).

- Reports show signed snapshot thumbnails and support audited deletion of individual events. Apply migration 0009 before testing report deletion.

- Live can show motion, phone overlap and nearest-track distance. Settings explains each threshold with an example.

- Manager fixes add employee deletion and face match diagnostics. Apply migration 0008 before testing the employee directory. Live identity uses the best score from consistent samples.

- P5 checkpoint, 2 December 2026. Steps 1 and 2 passed the GPU benchmark, dependency audits and local security checks. Step 3 resumes clip evaluation. See [security review and remaining risks](SECURITY.md#demo-security-review-2-december-2026).

**Progress — 7 of 27 tasks complete (26%).** The 20 remaining tasks take **82.5 hours** across Days 4–18. **Days 19 and 20 are buffers** of 5–6 hours each for fixes and rehearsal. The whole plan fits 109–111 hours.

The demo shares inference across up to six active cameras by default on the RTX 3050 laptop (4 GB VRAM, 8 GB RAM). Run inference on Windows in a Python 3.11 virtual environment. Keep PostgreSQL and the API in Docker. See [demo mode and the future production design](ARCHITECTURE.md).

Complete one task and make one commit at a time on the phase or milestone branch. Run `make lint test` for future implementation tasks in addition to the checks below. Get approval before adding dependencies. With ChatGPT Plus, keep each prompt focused on one task and share synthetic fixtures only. For **Plan-first**, ask for a short design and test plan before requesting implementation. For **Single prompt**, give the acceptance check and test in the same request. Use **Terra** for small fixes within a task.

Keep secrets out of Git and prompts. Hash passwords, protect manager endpoints on the server, and use `org_id` on every organization-owned table. The organization record itself supplies that ID. Keep readable embeddings out of all API responses and keep camera credentials out of logs and API responses. Show **Unidentified** whenever face evidence is weak, missing, or conflicting. Use consenting volunteers and controlled test scenes. Store redacted evidence only and keep real live feeds off until redaction and institutional approval are in place.

## Completed foundation

The original plan did not record hours or prompt choices for these tasks.

- [x] **1.1 Scaffold the API** · Hours unrecorded · Workflow and model unrecorded. **Accept** when FastAPI starts with environment settings, structured logs, and a health response free of secrets. **Test** health and invalid configuration with pytest.
- [x] **1.2 Start the minimum local stack** · Hours unrecorded · Workflow and model unrecorded. **Accept** when the existing Compose profile starts the non-root API, PostgreSQL, and Redis on a private network. **Test** startup, health, and that host ports cannot reach PostgreSQL or Redis. Redis was part of this completed setup and is optional for the demo profile.
- [x] **1.3 Add organizations and cameras** · Hours unrecorded · Workflow and model unrecorded. **Accept** when the migration creates both tables and cameras reference valid organizations. **Test** upgrade, downgrade, upgrade, and a missing organization reference on a disposable database.

## Phase A — Manager sign-in and website shell

- [x] First-run setup creates the initial manager and closes permanently. Configured organization IDs are created or reused, and existing manager sign-in was verified after rebuilding.

| Day | Task | Hours | Workflow and model | Acceptance criteria | How to test |
|---|---|---:|---|---|---|
| 1 | ✓ 2.1 Design sign-in and add manager accounts | 5.5 | Plan-first · Sol Medium | Define the session and organization checks. A manager account can be created with a hash and a role. | Verify the hash and test duplicate accounts, disabled accounts, and organization scope. |
| 2 | ✓ 2.2 Implement manager login | 3 | Plan-first · Sol Medium | Valid managers receive HttpOnly access and refresh cookies. Failed attempts are rate-limited. Responses and logs omit passwords and tokens. | Try valid and invalid credentials, a disabled account, a wrong role, and repeated failures. Inspect cookie flags and response fields. |
| 2 | ✓ 2.3 Protect and end manager sessions | 2.5 | Plan-first · Sol Medium | Routes enforce the manager role and session organization. Refresh rotates the token, logout revokes the session, and browser writes check CSRF. | Try expired and reused cookies, logout, missing CSRF, a wrong role, and access from a second organization. |
| 3 | ✓ 2.4 Build the Next.js website shell | 5.5 | Single prompt · Sol Medium | A manager can sign in, navigate to Employees, Live, Alerts, and Reports, and sign out. | Verified login, route access, refresh, and logout over HTTP on the running Docker stack. Web tests passed. The live browser walkthrough remains pending. |

## Phase B — Employee entry and face matching

| Day | Task | Hours | Workflow and model | Acceptance criteria | How to test |
|---|---|---:|---|---|---|
| 4 | 3.1 Design enrollment and add the employee and consent form | 5.5 | Plan-first · Astra Low for face design, Sol Medium for building | A manager can add a minimal employee record and record written consent. Document image limits, model licensing, and how withdrawal stops matches. | Try duplicate employee codes, missing or withdrawn consent, and cross-organization access. Check the exact model weights with the institution before using them. |
| 5 | 3.2 Capture or upload photos and enroll a face | 5.5 | Plan-first · Sol Medium | A manager can capture or upload photos. InsightFace produces embeddings linked to the employee. Store encrypted templates and delete temporary photos. | Use approved fixtures to test capture and upload, poor images, invalid files, and consent withdrawal during enrollment. Check responses and logs for leaks. |
| 6 | 3.3 Run the “Who is this?” test | 5.5 | Plan-first · Sol Medium | Inference loads organization-scoped encrypted templates from the internal API, decrypts in memory, and gives a name only when the match is reliable. Withdrawal clears affected cached matches. | Try an enrolled volunteer, an unknown face, conflicting matches, a stale template set, and a withdrawn employee. Verify the **Unidentified** fallback and deny browser access to the template feed. |

## Phase C — Connect cameras and show annotated video

| Day | Task | Hours | Workflow and model | Acceptance criteria | How to test |
|---|---|---:|---|---|---|
| 7 | 4.1 Add the Windows runner and one source setting | 5.5 | Plan-first · Sol Medium | One local private setting selects a file path, webcam index `0`, a phone HTTP/MJPEG URL, or a CCTV RTSP URL. API readiness needs PostgreSQL only in demo mode. | Open the sample file and webcam. Test PostgreSQL-only readiness, invalid sources, and that a fake password in a failed source URL is absent from logs and API output. |
| 8 | 4.2 Connect the phone and CCTV | 5.5 | Plan-first · Sol Medium | The phone MJPEG feed and real CCTV RTSP feed connect one at a time. Disconnects use bounded retry and announce only a safe source label or error code. | Open both real feeds in a controlled scene. Unplug or interrupt each feed, reconnect, and check startup, failure, and reconnect logs for fake credentials. |
| 9 | 4.3 Add YOLO11 person detection and tracking | 5.5 | Single prompt · Sol Medium | A small YOLO11 model draws person boxes and the tracker maintains IDs within one stream session. Device, frame rate, and input size are configurable. | Try a clip with crossings and an empty scene. Check track reset after reconnect and record sampled FPS, VRAM, and RAM. Start with one worker and batch size one. |
| 10 | 4.4 Show annotated MJPEG in the dashboard | 5.5 | Plan-first · Sol Medium | The Windows service generates annotated MJPEG. A manager-only, audited API URL delivers it to the dashboard `<img>`. Gate real live viewing on face redaction and institutional approval. | Smoke-test all four sources. Verify that failed redaction or missing approval blocks real footage. Use synthetic frames to test anonymous access, a wrong organization, URL expiry, and disconnect. |

## Phase D — Track employees and show live alerts

| Day | Task | Hours | Workflow and model | Acceptance criteria | How to test |
|---|---|---:|---|---|---|
| 11 | 5.1 Link tracks to employees and save authenticated events | 5.5 | Plan-first · Sol Medium | Show each track's employee name or **Unidentified** in the live view. Inference uses bounded face samples and clears identity on track loss, reconnect, conflict, or withdrawal. Save events by stable ID through authenticated API ingest with organization, camera, and consent checks. | Watch tracks cross and check identity labels. Replay one event twice and check for one row. Try an ineligible employee, a wrong organization, reused track IDs, and a revoked worker credential. |
| 12 | 5.2 Detect prolonged inactivity | 2.5 | Single prompt · Sol Medium | Sustained stillness across a configurable time window triggers one alert per cooldown. | Replay short pauses, jitter, missing samples, and sustained stillness with a fake clock. |
| 12 | 5.3 Detect prolonged rest | 3 | Single prompt · Sol Medium | A sustained, visible resting posture triggers an alert distinct from seated stillness. | Replay resting, ordinary seated work, and frames with insufficient posture information. |
| 13 | 5.4 Detect phone use | 3 | Single prompt · Sol Medium | Repeated visible phone-use evidence triggers an alert. | Try brief appearances, lookalike objects, and sustained use. Measure the added latency and memory on the laptop. |
| 13 | 5.5 Detect extended interaction | 2.5 | Single prompt · Sol Medium | Sustained proximity between distinct tracks creates a new event labelled **Needs review**. | Try brief crossings, sustained proximity, and track switches. |
| 14 | 5.6 Save and serve event evidence | 3.5 | Plan-first · Sol Medium | Save a redacted snapshot and, when available, a short clip on private disk. Serve evidence only through authenticated, audited API access. Missing or failed redaction leaves evidence unavailable. | Trigger an event, open its snapshot, try a short clip, and check wrong-organization access, expired URLs, and failed redaction. |
| 14 | 5.7 Build the Live Alerts page | 2 | Single prompt · Sol Medium | The browser requests committed events every 2 seconds and adds new alerts once, with identity and snapshot status. | Delay a response, replay the same page, expire the session, and verify that a new alert appears once. |

## Phase E — Reports and review

| Day | Task | Hours | Workflow and model | Acceptance criteria | How to test |
|---|---|---:|---|---|---|
| 15 | 6.1 Build the filtered event table | 3.5 | Single prompt · Sol Medium | The manager can filter by date, employee, and activity. Rows include time, camera, activity, identity, review status, and evidence availability. | Use known events to check combined filters, date boundaries, empty results, and pagination. |
| 15 | 6.2 Add charts for filtered activity counts | 2 | Single prompt · Sol Medium | Charts use the same filters and review-status rules as the table. | Compare plotted totals with a small set of known events and check the empty state. |
| 16 | 6.3 Add confirm, reject, and CSV export | 5.5 | Plan-first · Sol Medium | Reviews record the manager, time, and status change. CSV applies the current filters and escapes values that spreadsheet apps could treat as formulas. | Confirm and reject events, test competing reviews and cross-organization access, and compare CSV rows to the table. Try a name beginning with `=`. |

## Evaluation and demo handoff

| Day | Task | Hours | Workflow and model | Acceptance criteria | How to test |
|---|---|---:|---|---|---|
| 17 | 7.1 Evaluate the demo on your clips | 5.5 | Single prompt · Sol Medium | Freeze settings and targets before opening held-out clips. Record per-activity precision, recall, F1, false alarms per hour, and detection delay. Record identity accuracy, false accepts, unidentified rate, sample counts, FPS, peak VRAM/RAM, and alert delay. | Check scores by hand on a short clip. Measure rule-fire-to-browser delay separately from the rule waiting window and evidence readiness. Aim for a 95th-percentile alert delay under 5 seconds and report misses. |
| 18 | 7.2 Review demo security and write the README | 3 | Plan-first · Astra Low for security review, Terra for README edits | The README explains startup, all four source settings with placeholder URLs, repeatable demo steps, and known limits. Review role checks, tenant scope, secret handling, consent, and media access. | Walk through the README and check sign-in, organization isolation, redaction, and fake-secret handling. |
| 18 | 7.3 Record the demo video | 2.5 | Single prompt · Terra | The video shows login, enrollment and matching, source selection, tracking and alerts for the four actions, reports, review, CSV, and measured limits. | Watch the recording end to end and check that it contains approved footage and no secrets. |

## Buffer days

- **Day 19 · 5–6 hours.** Fix the highest-impact issue from the full walkthrough and repeat the affected tests. Recheck all four sources and the laptop's memory use after camera or inference fixes.
- **Day 20 · 5–6 hours.** Rehearse from a fresh start. Verify the fallback clip and the demo video, and fix or document any remaining limits.

After the demo, use the [target production design](ARCHITECTURE.md#target-production-design) to plan durable event delivery, private object storage, approved live video, deployment, and operational checks.

## Hardening list (deferred)

- **Before any shared or network-accessible demo** — Request-body size limits at the web proxy and API (413).
- **Before any shared or network-accessible demo** — Proxy trust and real client IP for rate limiting.
- **Before production** — Shared rate-limit counters before multiple API workers.
- **Before production** — Rehash-on-login using `check_needs_rehash`.
- **Before production** — Warm the dummy hash at startup.
- **Before production** — Pin container images (including MediaMTX) to reviewed versions or digests.
- **Before production** — Larger compromised-password list.

- Activity timing presets, short-gap retention and upper-body phone detection implemented. Verify alerts on labelled recordings.

- Added a configurable face re-verification timeout for stable track labels.

- Redesigned the nine dashboard and access screens with shared light and dark themes. Added contrast checks for action, status and body text.

- Added an audited Delete all alerts action with confirmation on the Alerts page. The action uses the manager's department access and applies across alert filters.

- Removed the coverage gaps panel from Live. Camera uptime and gaps are available in Reports.

- Reviewed the multi-camera branch security controls and reconciled the demo documentation. Outstanding evidence lifecycle work is listed in the [security review](SECURITY.md#security-audit-of-c79d340).
