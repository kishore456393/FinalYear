# Six-person workplace replay

[Play or download the 1080p MP4](workplace-1080p.mp4) · [Portrait folders](faces) · [Name-to-image CSV](references.csv)

The video is a 105-second, silent H.264 clip at 24 fps. The extra 15 seconds allow the default 90-second interaction rule to fire before the file ends. This edited demo uses repeated motion from a short source clip and two stationary subjects. It is unsuitable for estimating performance on real workplace footage.

All names are fictional. The 30 generated portraits are test references. Keep these identities separate from real employee records.

| Code | Name and five portraits | Where to look |
|---|---|---|
| A | [Arjun](faces/A-Arjun) | Navy shirt, front center, keyboard and phone |
| B | [Bhavya](faces/B-Bhavya) | Black top, reclining on the right |
| C | [Charu](faces/C-Charu) | Teal shirt, reading at the back left |
| D | [Dev](faces/D-Dev) | Light blue shirt, head down at the front left |
| E | [Eshan](faces/E-Eshan) | Gray polo, back center |
| F | [Farah](faces/F-Farah) | Beige blouse, back right |

## Replay without a dashboard

Run this from the project root using the [inference environment](../../README.md) with YOLO11n, YOLO11n-pose and the InsightFace buffalo_s models installed.

```powershell
.\services\inference\.venv\Scripts\python.exe -m demo.workplace.replay
```

The script loads the local references in memory and prints events and per-track label counts. It uses video time for both face checks and activity timers. It never writes to the dashboard or saves embeddings. A CPU replay can take considerably longer than the clip.

## Try it in a disposable demo dashboard

1. Create one demo department. Add the six fictional records using the codes above. For each, upload the matching JPEGs in the order **front, left, right, up, down**.
2. From the project root on the worker PC, run `(Resolve-Path .\demo\workplace\workplace-1080p.mp4).Path` in PowerShell. Copy the full path into a **File** camera in the same department.
3. Use the default activity thresholds. Start the camera, open Live and check the alerts. The live worker can skip frames under load, so exact timings and matches may vary.

## Observed results

Tested against `b15c7d5` on CPU at 10 samples per second with default rules, YOLO11n, YOLO11n-pose, ByteTrack and buffalo_s. The offline run used Python 3.12, PyTorch 2.8, OpenCV 4.11 and ONNX Runtime 1.23.2. Some versions differ from the Windows environment. An independent API test with a disposable SQLite database accepted all 30 portraits and returned the same 30 encrypted templates after decryption and comparison.

All 1,050 samples had six distinct tracks. The worker confirmed five names. Counts below include cached identities. The expected names came from manually mapped positions in this fixed scene. Positions were used only to check results, never to assign identities.

| Expected person | Track | First confirmed | Samples with correct name | Unidentified samples |
|---|---|---|---:|---:|
| Arjun | 1 | 10 s | 830 | 220 |
| Bhavya | 4 | 2 s | 1,030 | 20 |
| Charu | 5 | 2 s | 1,030 | 20 |
| Dev | 2 | 3 s | 1,020 | 30 |
| Eshan | 3 | Never | 0 | 1,050 |
| Farah | 6 | 7 s | 980 | 70 |

No incorrect name assignments were observed in this scene. In a separate check of Eshan's track every five seconds, 17 of 21 face crops fell below the 48-pixel size requirement. Four passed and matched. For another recording, place him closer to the camera with a clear view of his face.

| Activity | Video time in seconds | Worker output |
|---|---|---|
| Phone use | 11.7, 42.6, 71.7 | Arjun |
| Resting | 30.0 | Dev |
| Inactivity | 60.0 | Charu, Dev, Farah and an unidentified track at Eshan's position |
| Inactivity | 67.8 | Arjun |
| Extended interaction | 90.0 | Unidentified primary track at Eshan's position. The partner track was labeled Farah. |

The event payload stores one employee ID. The partner appears in the worker's track labels only. Inactivity is based on limited body movement, so it also fired for people talking or using a phone. The interaction rule tests proximity and stillness. Neither rule establishes what someone is doing. Review the footage before drawing conclusions. Typing and reading have no separate alert types.
