"""Run the workplace fixture through the worker without writing to a live site."""

from collections import Counter
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

import cv2

from scripts.evaluate import (
    Detector,
    Faces,
    Session,
    Settings,
    Thresholds,
    reference_templates,
)

ROOT = Path(__file__).resolve().parent


def load_session(config: Settings) -> Session:
    faces = Faces(config)
    session = Session(config, uuid4(), faces)
    session.refresh_at = float("inf")  # Use only the local roster.
    session.thresholds = Thresholds().model_dump()
    session.templates = reference_templates(ROOT / "references.csv", faces, config)
    counts = Counter(item["name"] for item in session.templates)
    folders = sorted((ROOT / "faces").glob("?-*"))
    if len(folders) != 6 or counts != {p.name[2:]: 5 for p in folders}:
        raise ValueError("Expected five usable portraits per demo subject.")
    roster = {p.name[2:]: (p.name[0], str(uuid4())) for p in folders}
    for item in session.templates:
        item["code"], item["employee_id"] = roster[item["name"]]
    return session


def replay(config: Settings) -> None:
    session = load_session(config)
    print("Accepted all 30 references.", flush=True)
    video = cv2.VideoCapture(str(ROOT / "workplace-1080p.mp4"), cv2.CAP_FFMPEG)
    camera = uuid4()
    counts: Counter[tuple[int, str]] = Counter()
    samples = 0
    try:
        fps = video.get(cv2.CAP_PROP_FPS)
        frames = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
        if not video.isOpened() or fps < config.target_fps or not frames:
            raise ValueError("Invalid file camera or frame rate.")
        detector = Detector(config)
        for index in range(frames):
            if not video.grab():
                raise ValueError(f"Video ended at frame {index} of {frames}.")
            if index != round(samples * fps / config.target_fps):
                continue
            ok, frame = video.retrieve()
            if not ok:
                raise ValueError(f"Cannot decode frame {index}.")
            t = samples / config.target_fps
            tracks, phones = detector.detect(frame, t)
            labels, hits = session.analyze(t, frame, tracks, phones, rule_time=t)
            for track in tracks:
                counts[track.key, labels.get(track.key, "Unidentified")] += 1
            for hit in hits:
                event = session.event(camera, hit)
                name = session.identity_labels().get(
                    event["employee_id"], "Unidentified"
                )
                print(
                    f"{t:5.1f}s  {event['activity']}  #{hit.track.key} {name}",
                    flush=True,
                )
                if hit.partner_id is not None:
                    other = labels.get(hit.partner_id, "Unidentified")
                    print(f"  Partner track #{hit.partner_id} {other}", flush=True)
            samples += 1
    finally:
        video.release()
    print(f"Processed {samples} samples.")
    for (key, name), total in sorted(counts.items()):
        print(f"#{key} {name}  {total} samples")


if __name__ == "__main__":
    replay(
        Settings(
            inference_service_token=token_urlsafe(32),
            api_service_token=token_urlsafe(32),
        )
    )
