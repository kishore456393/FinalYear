# Vision Monitor deployment review

Base revision 7649491. This is a defensive engineering review of documented
controls and local regression tests. No live host, production database, network
policy or external infrastructure was assessed. Keep the build limited to a
controlled demo with fictional data until the following decisions are verified.

## Changes in this branch

- The API bounds the event body before multipart processing, including requests
  without a declared length. This uses bounded memory per upload. Valid requests
  can still use temporary files. Set upstream concurrency and body limits too.
- Next.js sets a framing ban, disables object embeds, restricts base URLs and form
  targets to the same origin, disables content sniffing and referrer disclosure,
  and permits camera access from the same origin only. Microphone and location
  permissions are disabled. This policy does not restrict script execution.
- Rebuild API and web in a disposable environment. Use a normal demonstration
  event to check delivery and review. Verify webcam capture and file upload,
  signed snapshots, live renewal, reports and sign-out in the target browser.
  Review any reverse proxy overrides with the deployment owner.

## Decisions before real employee use

| Owner | Action | Evidence for approval |
|---|---|---|
| Privacy lead | Define lifetimes for primary images, events, secondary views, exports and backups. Primary image expiry is opt-in. Event metadata, backups and exports still need a retention policy. | Approved policy and a disposable expiry and restore test. |
| Infrastructure | Separate cameras and worker from public traffic. Limit worker access to required hosts and use authenticated TLS across network boundaries. | Approved network diagram, firewall configuration and certificate renewal plan. |
| API team | Plan versioned encryption with record context for stored face templates. Preserve authorized access to existing records during migration. | Tested migration, rollback and key recovery using synthetic records. |
| Inference team | Confirm removal of withdrawn identities on every active camera, including when a refresh fails. | Timed evidence for removal from overlays and future events. |
| Operations | Protect secrets, restrict access by department, review access grants and keep credentials and face data out of logs. | Signed access review, redacted logs and rotation procedure. |
| Release owner | Review dependency and secret checks, update approved images, verify backups and prepare incident contacts. | Current CI results, restore rehearsal and escalation contact list. |

## Follow-up measurements for the monitoring release

1. Camera setup feedback. Show aggregate counts of small, blurred or missing
   faces. Store no extra crops. Compare the share of usable samples before
   and after repositioning a camera.
2. Explain alerts. Show the rule, measured duration and threshold at trigger
   time. Flag overlapping phone and inactivity events for human review.
3. Interaction review. Represent both participants separately, with independent
   unknown states, eligibility checks and removal on consent withdrawal.
4. Delivery monitoring. Show queue drops, last successful event and frame age
   together so an operator can distinguish a quiet room from missing data.

Use the README under demo/workplace for the historical replay. Repeat on
independent, consented footage before reporting accuracy or real-time performance.
