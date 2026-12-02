"""Evaluate labelled video intervals, or run a separately identified synthetic fallback."""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from importlib.metadata import version
from pathlib import Path
from secrets import token_urlsafe
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "services/inference"), str(ROOT / "services/api")]
import cv2
import numpy as np
from app.schemas.events import Thresholds
from worker.config import Settings
from worker.events import Session
from worker.rules import Rules
from worker.vision import Detector, Faces, Track, decode_image

ACTIVITIES = ("inactivity", "resting", "phone_use", "extended_interaction")


@dataclass(frozen=True)
class Interval:
    clip: str
    activity: str
    start: float
    end: float
    identity: str = ""


def overlap(a: Interval, b: Interval) -> float:
    union = max(a.end, b.end) - min(a.start, b.start)
    return (
        max(0.0, min(a.end, b.end) - max(a.start, b.start)) / union
        if union > 0
        else 0.0
    )


def pair(
    expected: list[Interval], observed: list[Interval]
) -> list[tuple[Interval, Interval]]:
    candidates = sorted(
        (
            (overlap(a, b), i, j)
            for i, a in enumerate(expected)
            for j, b in enumerate(observed)
            if a.clip == b.clip and a.activity == b.activity
        ),
        reverse=True,
    )
    matched = []
    used_labels = set()
    used_predictions = set()
    for score, i, j in candidates:
        if score < 0.5:
            break
        if i not in used_labels and j not in used_predictions:
            matched.append((expected[i], observed[j]))
            used_labels.add(i)
            used_predictions.add(j)
    return matched


def ratio(n: float, d: float) -> str:
    return f"{n / d:.3f}" if d else "n/a"


def score(expected: list[Interval], observed: list[Interval], duration: float) -> str:
    matches = pair(expected, observed)
    lines = [
        "| Activity | Labels | Predictions | TP | Precision | Recall | F1 | False alarms/hour | Median delay (s) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for activity in ACTIVITIES:
        m = [(a, b) for a, b in matches if a.activity == activity]
        n = sum(a.activity == activity for a in expected)
        p = sum(b.activity == activity for b in observed)
        t = len(m)
        delay = f"{median(b.end - a.start for a, b in m):.1f}" if m else "n/a"
        lines.append(
            f"| {activity} | {n} | {p} | {t} | {ratio(t, p)} | {ratio(t, n)} | {ratio(2 * t, n + p)} | {ratio(p - t, duration / 3600)} | {delay} |"
        )
    identities = [(a.identity, b.identity) for a, b in matches if a.identity]
    known = [(a, b) for a, b in identities if a != "Unidentified"]
    unknown = [b for a, b in identities if a == "Unidentified"]
    lines += [
        "",
        f"Identity accuracy among {len(known)} matched alerts labelled with an enrolled identity: {ratio(sum(a == b for a, b in known), len(known))}. Unidentified rate on those alerts: {ratio(sum(b == 'Unidentified' for _, b in known), len(known))}. False accepts on {len(unknown)} labelled unknowns: {ratio(sum(b != 'Unidentified' for b in unknown), len(unknown))}.",
    ]
    return "\n".join(lines)


def read_labels(path: Path) -> dict[str, list[Interval]]:
    grouped: dict[str, list[Interval]] = defaultdict(list)
    if not path.exists():
        return grouped
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not {"clip", "activity", "start_s", "end_s", "identity"}.issubset(
            reader.fieldnames or []
        ):
            raise ValueError("Invalid label columns.")
        for row in reader:
            clip = row["clip"].strip()
            if not clip:
                raise ValueError("Missing clip name.")
            labels = grouped[clip]
            if row["activity"] == "none":
                continue
            label = Interval(
                clip,
                row["activity"],
                float(row["start_s"]),
                float(row["end_s"]),
                row["identity"].strip(),
            )
            if label.activity not in ACTIVITIES or not 0 <= label.start < label.end:
                raise ValueError("Invalid activity or interval.")
            labels.append(label)
    return grouped


def reference_templates(
    manifest: Path | None, faces: Faces, config: Settings
) -> list[dict]:
    result = []
    if manifest is None:
        return result
    with manifest.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            image = (manifest.parent / row["image"]).resolve()
            if not image.is_relative_to(manifest.parent.resolve()):
                raise ValueError("Reference lies outside manifest folder.")
            vector, _ = faces.embed(decode_image(image.read_bytes(), config))
            result.append(
                {
                    "employee_id": row["identity"],
                    "name": row["identity"],
                    "embedding": vector,
                }
            )
    return result


def replay(
    path: Path,
    label: str,
    config: Settings,
    thresholds: dict,
    faces: Faces,
    templates: list[dict],
) -> tuple[list[Interval], float, int]:
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not cap.isOpened() or not np.isfinite(fps) or fps <= 0:
            raise ValueError("Unreadable labelled clip or invalid frame rate.")
        detector = Detector(config)
        session = Session(config, uuid4(), faces)
        session.refresh_at = float("inf")
        session.thresholds = thresholds
        session.templates = templates
        index = processed = 0
        next_sample = 0.0
        events = []
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            timestamp = index / fps
            index += 1
            if timestamp + 1e-8 < next_sample:
                continue
            next_sample += 1 / config.target_fps
            if next_sample < timestamp:
                next_sample = timestamp + 1 / config.target_fps
            tracks, phones = detector.detect(frame, timestamp)
            names, hits = session.analyze(timestamp, frame, tracks, phones)
            processed += 1
            events.extend(
                Interval(
                    label,
                    h.activity,
                    timestamp - h.duration,
                    timestamp,
                    names.get(h.track.key, "Unidentified"),
                )
                for h in hits
            )
        if not index:
            raise ValueError("Empty video.")
        return events, index / fps, processed
    finally:
        cap.release()


def synthetic(thresholds: dict) -> tuple[list[Interval], list[Interval], float]:
    rules = Rules()
    observed = []

    # Two stationary people. One has a lowered head and a phone at their wrist.
    def subject(key: int, x: int, down: bool) -> Track:
        p = [(x + 10.0, 45.0)] * 17
        p[0] = (x + 10.0, 50.0 if down else 20.0)
        p[11] = p[12] = (x + 10.0, 80.0)
        return Track(key, (x, 0, x + 30, 100), p, 0.9)

    a, b = subject(1, 10, True), subject(2, 75, False)
    total = 100.0
    for tick in range(int(total * 10)):
        now = tick / 10
        phones = [[18.0, 41.0, 23.0, 48.0]] if tick % 3 == 0 else None
        for h in rules.step(now, [a, b], phones, thresholds, 2):
            observed.append(Interval("synthetic", h.activity, now - h.duration, now))
    expected = [
        Interval("synthetic", "inactivity", 0, 60),
        Interval("synthetic", "inactivity", 0, 60),
        Interval("synthetic", "resting", 0, 30),
        Interval("synthetic", "phone_use", 1.5, 4.5),
        Interval("synthetic", "extended_interaction", 0, 90),
    ]
    return expected, observed, total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clips", type=Path, default=Path("D:/dev/data/clips"))
    parser.add_argument("--labels", type=Path)
    parser.add_argument(
        "--references",
        type=Path,
        help="Optional consented evaluation references CSV with identity,image columns",
    )
    parser.add_argument("--output", type=Path, default=ROOT / "docs/EVALUATION.md")
    args = parser.parse_args()
    config = Settings(
        inference_service_token=token_urlsafe(32), api_service_token=token_urlsafe(32)
    )
    thresholds = Thresholds().model_dump()
    faces = Faces(config)
    grouped = read_labels(args.labels or args.clips / "labels.csv")
    output = [
        "# Demo evaluation",
        "",
        f"Run on {date.today().isoformat()} with Ultralytics {version('ultralytics')}, YOLO11n-pose, ByteTrack and YOLO11n COCO. Test windows use the shipped rule defaults. Phone checks run every third sampled frame.",
        "",
        "An event matches one label of the same activity in the same clip when temporal intersection over union is at least 0.5. Matching takes the highest overlap first. Delay runs from labelled onset to rule firing. A zero denominator is shown as n/a.",
        "",
    ]
    if grouped:
        expected = []
        observed = []
        duration = 0.0
        frames = 0
        templates = reference_templates(args.references, faces, config)
        start = perf_counter()
        for filename, labels in grouped.items():
            path = (args.clips / filename).resolve()
            if not path.is_relative_to(args.clips.resolve()):
                raise ValueError("Clip lies outside evaluation directory.")
            events, seconds, n = replay(
                path, filename, config, thresholds, faces, templates
            )
            if any(a.end > seconds + 1e-5 for a in labels):
                raise ValueError("Label extends beyond clip duration.")
            expected.extend(labels)
            observed.extend(events)
            duration += seconds
            frames += n
        output += [
            "## Labelled clips",
            "",
            f"{len(grouped)} clips, {duration:.1f} seconds, {frames} processed frames. Offline throughput including model startup was {frames / (perf_counter() - start):.2f} FPS.",
            "",
            score(expected, observed, duration),
        ]
    else:
        expected, observed, duration = synthetic(thresholds)
        output += [
            "## Synthetic fallback",
            "",
            "No labelled clips were supplied. The following scores exercise the temporal rules using 100 seconds of generated pose tracks and phone boxes. The fixture contains five expected events across two people. It supplies no biometric identity labels.",
            "",
            score(expected, observed, duration),
        ]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.avi"
            video = cv2.VideoWriter(
                str(path), cv2.VideoWriter_fourcc(*"MJPG"), 5, (320, 240)
            )
            for _ in range(20):
                video.write(np.zeros((240, 320, 3), np.uint8))
            video.release()
            hits, seconds, n = replay(path, "empty", config, thresholds, faces, [])
            output += [
                "",
                f"A separate generated empty-room video ran through the real detector and tracker for {seconds:.1f} seconds ({n} frames) and produced {len(hits)} alerts. Workplace accuracy and face identification accuracy require held-out labelled volunteer footage.",
            ]
    output += [
        "",
        "Phone use is the weakest CCTV rule. Small phones and occluded wrists can prevent a positive check. Extended interaction requires human review.",
    ]
    previous = args.output.read_text(encoding="utf-8") if args.output.exists() else ""
    marker = "## Recorded-video system benchmark"
    if marker in previous:
        output += ["", marker + previous.split(marker, 1)[1].rstrip()]
    args.output.write_text("\n".join(output) + "\n", encoding="utf-8")
    print(f"Evaluation written to {args.output}")


if __name__ == "__main__":
    main()
