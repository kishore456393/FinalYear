# Monitoring and review walkthrough

## Upgrade on Windows

Back up PostgreSQL, the evidence volume and the matching protected keys before
upgrading. Stop live cameras and the old worker first. Keep your local .env.
From the project folder, check that your work is saved before switching.

```powershell
git status -sb
git fetch origin
git switch feat/monitoring-and-review
git pull --ff-only origin feat/monitoring-and-review
.\start.bat
```

Start Docker Desktop before running the launcher. It builds the API and web app,
runs Alembic and starts the Windows worker when the inference environment exists.
For a new installation follow the [setup guide](../README.md) on this branch.
Verify the database revision with the following command.

```powershell
docker compose run --rm api alembic current
```

Expect 0016. Upgrade all three services together. This migration adds three
nullable event columns. Old events have no measured rule threshold or second
identity. Reverting the migration removes these new fields. Back up first.
Use a disposable demo site and the [workplace fixture](../demo/workplace/README.md).

## Eight checks for the team

1. **Camera quality.** In Live open a single feed or focus a tile. Expand
   Camera quality. After eligible enrollment, the last 60 face checks per
   session show usable, small, blurred, missing, multiple, uncertain and error
   counts with suggestions. A check is a scheduled face sample, not a frame
   or a person. The window resets on a new session. No additional photos are stored.
2. **Alert explanations.** Open an alert. Compare the measured interval with
   its saved firing threshold. The text describes the rule, not a claim about
   intent. Synthetic alerts have no measured evidence.
3. **Camera health.** Watch last-frame age, status and reconnects. Stalled means
   the online worker has not reported a recent frame within twice the coverage
   polling interval. A repeated static image with fresh timestamps is not detected.
4. **Interaction review.** The second participant can be identified independently
   of the first. Check the demo around 90 seconds. Unknown identities remain
   unidentified. The detector still measures proximity and stillness, not speech.
5. **False-positive feedback.** Choose a rejection reason in the alert drawer,
   reject it and filter the review queue by reason. Confirming clears the reason.
   CSV exports include feedback, threshold and second participant. This does
   not automatically train a model.
6. **Performance.** Live shows per-camera processing latency and FPS, worker
   host CPU and RAM percentages and PyTorch reserved GPU memory in MiB.
   The first CPU reading can be zero. GPU memory is not GPU utilization.
7. **Evidence retention.** Settings separates supporting images (30 days by
   default) from primary images (0 disables expiry). A positive value applies
   to existing images by capture time. The dashboard asks for confirmation.
   Test only with disposable images. The scheduled job runs about once daily
   by default, retries file failures on later runs and keeps event metadata.
   Deletion is irreversible. Exports and backups need their own policy.
8. **Security audit history.** Site-wide managers can filter the latest 100
   logged actions in Settings by action, manager ID or target ID. Refresh
   manually or wait 30 seconds. This is a recent activity view, not a full
   incident archive. Restricted managers cannot retrieve the site log.

## Release checks

Run make lint test and the web production build. In staging verify migration,
camera controls, alert persistence, sign-in, department restrictions and review.
Keep primary expiry disabled until the organization approves a retention period.
See [deployment review](DEPLOYMENT_REVIEW.md) for outstanding operational work.
