# Evaluation log
| Date | Model/version | Activity | Precision | Recall | F1 | False alarms/hr | Notes |
|---|---|---|---|---|---|---|---|
| | | | | | | | |
## System metrics
| Date | Cameras | FPS/stream | Alert latency (s) | GPU | Notes |
|---|---|---|---|---|---|
## Identity
Top-1 accuracy, unidentified rate, false-accept rate at chosen threshold.

## Draft pass thresholds

All values below are placeholders **to be confirmed before testing**. Agree on a separate target for each activity and freeze the thresholds before opening the held-out test set.

| Metric | Placeholder pass threshold |
|---|---|
| Precision and recall, for each activity | At least 80% each |
| F1, for each activity | At least 80% |
| False alarms, for each activity | At most 1 per hour of evaluated video |
| Top-1 identity accuracy for enrolled people with usable face samples | At least 90% |
| Identity false-accept rate on unknown or incorrect matches | At most 1% |
| Unidentified rate for enrolled people with usable face samples | At most 20% |
| Alert latency for the one-camera demo | Below 5 seconds at the 95th percentile |

Measure the alert latency from the original rule-firing timestamp to the first time that alert appears in the manager's browser. Record the activity waiting period and time to playable evidence separately. Report sample counts alongside identity rates so readers can see when the data is too small to support a reliable estimate.
## Method
See .agents/skills/evaluate-model/SKILL.md. Test set is never used for training or tuning.
