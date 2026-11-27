# Product Requirements
## Goal
Reduce manual CCTV monitoring by detecting predefined workplace activities and reporting them, with evidence, to managers.
## Users
Manager (only dashboard user). Admin (manages cameras/employees). Employees are enrolled subjects, not users.
## In scope (MVP)
- Employee enrollment (face embeddings) with recorded consent
- Detect/track people on 1-3 RTSP cameras
- Events: phone use, prolonged inactivity, prolonged rest, extended interaction
- Identity linking with an “Unidentified” fallback. Show roster assignments only as review hints.
- Evidence clip + snapshot per event; manager dashboard (live alerts, log, review queue, analytics)
- Notifications: Telegram/email/web push
## Out of scope (stretch)
Cross-camera re-identification, wearable/badge integration, mobile native app, Kubernetes.
## Success criteria
Measure each activity against the pass thresholds in [Evaluation](EVALUATION.md). For the one-camera demo, aim for at least 95% of alerts to appear in the manager's browser less than five seconds after the rule fires in inference. Report the rule's waiting window and the time until the clip can play separately. The system runs with `docker compose up`.
## Constraints
6 months, team of 3, free/open-source stack, privacy-by-design.
