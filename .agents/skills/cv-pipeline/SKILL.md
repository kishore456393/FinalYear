---
name: cv-pipeline
description: Add or modify a detector, tracker step, or activity rule (phone use, idle, rest, interaction) in the inference service, with temporal smoothing, zone logic, and fixture-based tests.
---
# Adding an activity rule
1. Read docs/ARCHITECTURE.md (inference section) and docs/EVALUATION.md.
2. Define the rule as a pure function in services/inference/rules/<name>.py: input = track history window + zone config, output = Event | None.
3. Use temporal smoothing: fire only if condition holds in N of last M frames AND duration >= T seconds; add a cooldown to prevent repeat alerts.
4. Make thresholds configurable (env or DB); add defaults in config.
5. Add unit tests using recorded track fixtures in tests/fixtures/ (positive, negative, edge cases).
6. Evaluate on labelled clips via the evaluate-model skill; record precision/recall in docs/EVALUATION.md.
7. Phone rule note: phones are tiny; use person/hand crop and temporal voting, not single-frame boxes.
8. Interaction rule note: collaboration can be legitimate; emit as "needs_review" severity.
