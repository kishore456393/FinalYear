# Demo evaluation

Run on 2026-12-02 with Ultralytics 8.4.223, YOLO11n-pose, ByteTrack and YOLO11n COCO. Test windows use the shipped rule defaults. Phone checks run every third sampled frame.

An event matches one label of the same activity in the same clip when temporal intersection over union is at least 0.5. Matching takes the highest overlap first. Delay runs from labelled onset to rule firing. A zero denominator is shown as n/a.

## Synthetic fallback

No labelled clips were supplied. The following scores exercise the temporal rules using 100 seconds of generated pose tracks and phone boxes. The fixture contains five expected events across two people. It supplies no biometric identity labels.

| Activity | Labels | Predictions | TP | Precision | Recall | F1 | False alarms/hour | Median delay (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| inactivity | 2 | 2 | 2 | 1.000 | 1.000 | 1.000 | 0.000 | 60.0 |
| resting | 1 | 1 | 1 | 1.000 | 1.000 | 1.000 | 0.000 | 30.0 |
| phone_use | 1 | 1 | 1 | 1.000 | 1.000 | 1.000 | 0.000 | 3.0 |
| extended_interaction | 1 | 1 | 1 | 1.000 | 1.000 | 1.000 | 0.000 | 90.0 |

Identity accuracy among 0 matched alerts labelled with an enrolled identity: n/a. Unidentified rate on those alerts: n/a. False accepts on 0 labelled unknowns: n/a.

A worker test with synthetic vectors verifies that a camera in a named department compares its own department and Unassigned templates. It also verifies that moving an employee to a different department clears their displayed identity on the next template refresh. This test measures template selection and cache behavior.

A separate generated empty-room video ran through the real detector and tracker for 4.0 seconds (20 frames) and produced 0 alerts. Workplace accuracy and face identification accuracy require held-out labelled volunteer footage.

Phone use is the weakest CCTV rule. Small phones and occluded wrists can prevent a positive check. Extended interaction requires human review.

## Recorded-video system benchmark

On 2026-12-01 the RTX 3050 served 60 consecutive frame intervals at **9.28 FPS** through the signed manager API. Peak sampled PyTorch-reserved CUDA memory was **98.0 MiB**. This measures the model allocator. The driver, desktop and other processes also use VRAM.

The Windows worker used CUDA 12.6, 640-pixel inference, a 10 FPS target and a 480 × 640 generated video repeating the Ultralytics bus test image. Four people were tracked. A one-second inactivity threshold produced a real event in disposable PostgreSQL 16. A manager obtained a signed URL and retrieved the JPEG. The final sampled processing time was 31 ms. Browser display latency, live hardware performance and real-world identity accuracy still require a manual run.

## Synthetic worker-to-API verification, 2026-12-03

The scripted integration tests use the worker session and HTTP publisher, organization settings, API ingestion, and a disposable SQLite database. At 10 FPS, 5 seconds of wrist overlap produced one phone event, 12 seconds of stillness produced one Demo inactivity event, and 10 seconds of still head-down posture produced one Demo resting event. Two still tracks 0.8 body heights apart for 95 seconds in Shift produced one extended-interaction event with severity `needs_review`, plus one inactivity event per track. Moving tracks, a one-second phone hold, and a stationary pair three body heights apart produced no target alerts.

The opt-in model replay builds a 16-second OpenCV video from the generated phone-holder fixture. An empty interval is followed by translation and a sustained stationary hold. YOLO, ByteTrack, the camera worker, and the API produced one phone-use row and one inactivity row. This scene exercises those two activities on synthetic pixels. Rest and interaction were tested with scripted tracks. Workplace precision and recall require labelled recordings.

To include the replay on Windows with the inference weights installed, set `$env:RUN_SYNTHETIC_VIDEO = "1"` in PowerShell and run `make test`. Only aggregate overlay values and event metadata are printed when pytest capture is disabled.
