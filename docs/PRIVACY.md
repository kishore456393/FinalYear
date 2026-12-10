# Privacy & consent (verify against current Indian law, e.g. the DPDP Act 2023 and Rules, with your institution)
- Collect written consent from every enrolled person; record in `consents`.
- Purpose limitation: use only for stated activity analytics.
- Store encrypted templates, event records and short evidence. Keep the rolling video buffer in memory and do not store continuous video.
- Retention: delete events, clips, and snapshots after the configured period. Apply the withdrawal and deletion rules below.
- Access: managers use the API for live video, clips, and snapshots. Audit each signed URL issued and keep links short-lived.
- Transparency: notice displayed in monitored areas; employees can request their data.
- Human review: no automatic penalties; events are alerts for a manager to review.
- Testing: use only consenting volunteers for project data.

## Closed-site video policy

The site owner removed blur for this closed working area. Site policy permits only enrolled, consenting employees in the monitored area. Post signage at entrances, give employees notice before monitoring, and pause monitoring if anyone else enters or consent is withdrawn. Faces in previews, live video and snapshots are visible only to authorized managers.

Audit each signed media link issued, each successful live stream start and each successful snapshot request. Record the manager, organization, camera or event ID and timestamp.

## Withdrawal and employee deletion

Apply these rules from the time the request is recorded. Track cleanup as pending until its retries finish.

| Data | When consent is withdrawn | When the employee is deleted |
|---|---|---|
| Consent | Mark the consent withdrawn. Keep a minimal record of the purpose and relevant dates for a defined, approved period. | Remove the linked consent records. Retain a minimal, de-linked deletion record for the approved period. |
| Face templates and cached matches | Stop accepting matches, delete stored templates, and tell inference to remove templates and cached matches. Stale inference snapshots expire. | Apply the same stop and eviction rules. Remove the employee record after clearing references. |
| Events and workstation assignments | Clear the employee link and identity confidence from affected events. Keep the activity, time, and review status under normal retention. An existing roster assignment remains a hint only. | Apply the same event cleanup and remove workstation assignments that refer to the employee. |
| Clips and snapshots | Record affected object IDs before clearing the links, disable access immediately, then delete the objects and pending uploads linked to those events. | Apply the same cleanup and finish any cleanup already pending from a withdrawal. |
| Backups | Expire encrypted backups on a documented schedule. Keep a separate restricted cleanup record long enough to reapply the withdrawal if a backup is restored. | Apply the same backup rule for deletion. Reapply all pending and completed removals before opening a restored system or loading templates into inference. |

Keep cleanup records limited to the information needed to finish or replay the removal. Keep audit records under their own approved retention period. Give employees an institutional contact for access, withdrawal, and deletion requests. Before collecting workplace data, agree with the institution on notice, handling of bystanders, and any use of review feedback beyond manager review.

## Supporting evidence and coverage

Only enrolled, consenting employees may enter the monitored area. The same closed-site policy applies to every camera angle. Cross-camera evidence stays within the recording department. Keep station rectangles accurate and review conflicting names before making decisions. A roster records a planned shift only.

Supporting images expire after 30 days by default. The scheduled job clears their private files and snapshot references while retaining view IDs for replay safety. The primary image has a separate lifecycle. Coverage records contain camera identifiers, areas, timestamps and availability. An uncovered interval supplies no evidence about employee activity.

**Current implementation.** Withdrawal clears templates and event identity links. Previously captured faces can still be visible in historical snapshots accessible to managers. Immediate media blocking and durable file deletion in the table above are outstanding requirements. See the [security review](SECURITY.md#security-audit-of-c79d340).
