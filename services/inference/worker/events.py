import json
import struct
from collections import deque
from datetime import UTC, datetime, timedelta
from queue import Empty, Full, Queue
from threading import Event, Thread
from uuid import UUID, uuid4

import httpx
from cryptography.fernet import Fernet, InvalidToken

from .config import Settings
from .identity import Identity, TrackIdentities, match
from .proof import Proof, clarity, intersection
from .rules import Rules, Trigger
from .vision import FaceRejected, Faces, Frame, Track


def headers(config: Settings) -> dict[str, str]:
    return {"X-Service-Token": config.api_service_token.get_secret_value()}


def fetch_feed(config: Settings, org: UUID) -> dict:
    with httpx.Client(
        base_url=config.api_url, headers=headers(config), timeout=3, trust_env=False
    ) as client:
        response = client.get("/internal/embeddings")
        response.raise_for_status()
        data = response.json()
        if data["org_id"] != str(org):
            raise ValueError("Organization mismatch.")
        templates = data["templates"]
        if templates:
            if not config.embedding_encryption_key:
                raise ValueError("Template key unavailable.")
            codec = Fernet(config.embedding_encryption_key.get_secret_value())
            try:
                for item in templates:
                    if item.get("employee_id") in data.get("departments", {}):
                        item["department_id"] = data["departments"][item["employee_id"]]
                    item["embedding"] = struct.unpack(
                        "<512f", codec.decrypt(item.pop("ciphertext"))
                    )
            except (InvalidToken, KeyError, TypeError, struct.error) as exc:
                raise ValueError("Invalid encrypted template.") from exc
        return data


class Publisher:
    def __init__(self, config: Settings) -> None:
        self.config = config
        self.queue: Queue[tuple[dict, bytes]] = Queue(config.event_queue_size)
        self.stop = Event()
        self.thread = Thread(target=self.run, daemon=True)
        self.dropped = 0

    def offer(self, data: dict, frame: bytes) -> None:
        try:
            self.queue.put_nowait((data, frame))
        except Full:
            self.dropped += 1

    def run(self) -> None:
        with httpx.Client(
            base_url=self.config.api_url,
            headers=headers(self.config),
            timeout=4,
            trust_env=False,
        ) as client:
            while not self.stop.is_set():
                try:
                    data, image = self.queue.get(timeout=0.25)
                except Empty:
                    continue
                delay = 0.25
                while not self.stop.is_set():
                    try:
                        response = client.post(
                            "/internal/events",
                            data={"event": json.dumps(data)},
                            files={"snapshot": ("snapshot.jpg", image, "image/jpeg")},
                        )
                        if response.is_success:
                            break
                        if response.status_code in (404, 409, 413, 422):
                            self.dropped += 1
                            break
                    except httpx.HTTPError:
                        pass
                    self.stop.wait(delay)
                    delay = min(self.config.reconnect_max_seconds, delay * 2)


class Session:
    def __init__(
        self, config: Settings, org: UUID, faces: Faces, department: UUID | None = None
    ) -> None:
        self.config = config
        self.org = org
        self.faces = faces
        self.department = department
        self.rules = Rules(config.pose_smoothing_seconds)
        self.ids = TrackIdentities()
        self.templates = []
        self.thresholds = {}
        self.quality: deque[str] = deque(maxlen=config.quality_window_samples)
        self.refresh_at = 0.0

    def identity_labels(self) -> dict[str, str]:
        labels = {}
        for item in self.templates:
            code = item.get("code")
            name = item["name"]
            labels[item["employee_id"]] = f"{code} - {name}" if code else name
        return labels

    def analyze(
        self,
        now: float,
        frame: Frame,
        tracks: list[Track],
        phones: list | None,
        *,
        rule_time: float | None = None,
    ) -> tuple[dict[int, str], list[Trigger]]:
        if now >= self.refresh_at:
            try:
                data = fetch_feed(self.config, self.org)
                templates = data["templates"]
                if self.department is not None and self.department != self.org:
                    allowed = {str(self.org), str(self.department)}
                    templates = [
                        item
                        for item in templates
                        if item.get("department_id") in allowed
                    ]
                if self.thresholds != data["thresholds"]:
                    self.rules = Rules(self.config.pose_smoothing_seconds)
                if (
                    self.thresholds.get("face_match_threshold")
                    != data["thresholds"].get("face_match_threshold")
                    or self.templates != templates
                ):
                    self.ids = TrackIdentities()
                self.templates, self.thresholds = templates, data["thresholds"]
                self.refresh_at = now + self.config.template_refresh_seconds
            except (httpx.HTTPError, ValueError, KeyError):
                self.templates = []
                self.refresh_at = now + self.config.retry_feed_seconds
        if not self.templates:
            self.quality.clear()
        names = self.identity_labels()
        unverified_after = self.thresholds.get("face_unverified_seconds", 15)
        self.ids.retain(
            {t.key for t in tracks},
            set(names),
            now=now,
            max_gap=self.config.max_frame_gap,
        )
        labels = {}
        for track in tracks:
            state = self.ids.tracks.setdefault(track.key, Identity(last_seen=now))
            if state.employee and now - state.last_confirmed >= unverified_after:
                state = self.ids.tracks[track.key] = Identity(last_seen=now)
            if self.templates and now >= state.next_sample:
                key, score = None, 0.0
                outcome = "missing"
                x, y, r, b = track.box
                try:
                    crop = frame[max(y, 0) : max(b, 0), max(x, 0) : max(r, 0)]
                    if crop.size:
                        vector, _ = self.faces.embed(crop)
                        outcome = "usable"
                        key, score = match(
                            vector,
                            self.templates,
                            self.thresholds["face_match_threshold"],
                            self.config.match_margin,
                        )
                except FaceRejected as exc:
                    outcome = exc.reason
                except (ValueError, RuntimeError, OSError):
                    outcome = "error"
                self.quality.append(outcome)
                state.observe(key, score, self.config.identity_votes)
                if key and state.employee == key:
                    state.last_confirmed = now
                    state.next_sample = now + min(
                        self.config.recheck_seconds, unverified_after / 2
                    )
                else:
                    state.next_sample = now + self.config.sample_seconds
            if state.employee:
                labels[track.key] = names[state.employee]
        hits = (
            self.rules.step(
                now if rule_time is None else rule_time,
                tracks,
                phones,
                self.thresholds,
                self.config.max_frame_gap,
            )
            if self.thresholds
            else []
        )
        if hits:
            height, width = frame.shape[:2]
            visible = {
                t.key: sum(p is not None for p in t.points) / max(1, len(t.points))
                for t in tracks
            }
            for hit in hits:
                track = hit.track
                x, y, r, b = track.box
                size = max(1, (r - x) * (b - y))

                phone_size = max(
                    (intersection(track.box, box) / size for box in phones or []),
                    default=0,
                )
                occlusion = (
                    sum(
                        intersection(track.box, t.box)
                        for t in tracks
                        if t.key != track.key
                    )
                    / size
                )
                proof = Proof(
                    keypoints=visible[track.key],
                    body_size=min(1, size / (width * height)),
                    hands=sum(p is not None for p in track.points[9:11]) / 2,
                    phone_size=phone_size,
                    phone_overlap=float(
                        bool(self.rules.diagnostics[track.key]["phone_overlap"])
                    ),
                    unobstructed=max(0, 1 - occlusion),
                    second_person=visible.get(hit.partner_id, 0),
                )
                hit.clarity_score = clarity(hit.activity, proof)
        return labels, hits

    def event(self, camera: UUID, hit: Trigger) -> dict:
        fired = datetime.now(UTC)
        partner = (
            self.ids.tracks.get(hit.partner_id) if hit.partner_id is not None else None
        )
        timer = {
            "phone_use": "phone_seconds",
            "extended_interaction": "interaction_seconds",
        }.get(hit.activity, hit.activity + "_seconds")
        identity = self.ids.tracks[hit.track.key]
        return {
            "partner_id": partner.employee if partner else None,
            "threshold_seconds": self.thresholds.get(timer),
            "event_id": str(uuid4()),
            "camera_id": str(camera),
            "employee_id": identity.employee,
            "identity_confidence": identity.score if identity.employee else None,
            "activity": hit.activity,
            "clarity_score": hit.clarity_score,
            "started_at": (fired - timedelta(seconds=hit.duration)).isoformat(),
            "ended_at": fired.isoformat(),
            "rule_fired_at": fired.isoformat(),
            "confidence": hit.track.confidence,
        }
