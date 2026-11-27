---
name: evaluate-model
description: Evaluate activity detection and face identification on labelled clips, computing precision, recall, F1, false alarms per hour, and identity accuracy, then record results in docs/EVALUATION.md.
---
# Steps
1. Use the labelled test set in data/eval/ (never train on it). Labels: activity, start/end time, identity.
2. Run the pipeline offline on each clip; collect emitted events.
3. Match events to labels by time overlap (IoU >= 0.5 on time interval).
4. Compute per-activity precision, recall, F1; false alarms/hour; median detection delay; identity top-1 accuracy and "unidentified" rate; FPS and latency.
5. Write results with date, model version, thresholds, and dataset size into docs/EVALUATION.md.
6. Report honestly; do not tune on the test set.
