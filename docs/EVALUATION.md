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

## Alert regression check, 2026-12-08

The full suite passed with the synthetic video replay enabled. There were 73 API, 25 inference, and 17 web tests. The seven scripted worker-to-API scenarios verified all four alert types, including no alerts during the movement or brief-phone fixtures and no interaction alert for the far-apart pair. The API returned extended interaction with **Needs review**. Retries and eligible multi-camera fusion also passed their existing tests.

The 16-second synthetic clip replayed through YOLO11n-pose, ByteTrack, and YOLO11n COCO and produced one phone-use alert and one inactivity alert in the temporary API database. The replay used Demo windows of three seconds for phone evidence and ten seconds for inactivity. Resting and interaction were verified with scripted tracks. There were no labelled workplace recordings for estimating real-world precision, recall, or false alarms per hour, and the live dashboard was outside this run.

A separate replay measured both rules with the real pose and phone models at each frame rate. Times are seconds from the start of the clip.

| Sampled FPS | Phone use (s) | Inactivity (s) |
|---:|---:|---:|
| 10 | 4.8 | 10.0 |
| 5 | 4.8 | 10.0 |
| 2.5 | 5.2 | 10.0 |
| 2 | 5.0 | 10.0 |

## Pose smoothing regression

The stillness and resting rules now use visible keypoints smoothed over time. Synthetic tracks with alternating keypoint shifts of 5% of body height used to produce zero stillness alerts at 2, 5, and 10 FPS under a movement limit of 4.5%. With the default 0.35-second smoothing setting, each test produced one inactivity alert and one resting alert. Sustained movement and missing pose evidence produced neither alert at those rates. The full suite passed with the synthetic model replay enabled, and the separate YOLO replay reproduced the phone and inactivity timings above with smoothing enabled.

## Horizontal pose and 15-second holds

Synthetic lying-down tracks with six pixels of keypoint jitter in a 160 by 36 pixel box fired Resting at 8 seconds and Inactivity at 10 seconds at both 2 and 5 FPS after motion normalization switched to the longer side of the box. The worker-to-API tests exercise a 15-second horizontal hold at 2 FPS with the Demo timings and with the longer Shift timings. A separate YOLO11n-pose and ByteTrack run processed 30 frames of a rotated synthetic person at 2 FPS. All 30 frames produced a track and a resting pose, and the rules fired at 8 and 10 seconds. These fixtures exercise lateral orientation and timing under controlled conditions.
