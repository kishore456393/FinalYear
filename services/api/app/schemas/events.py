from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Activity = Literal["phone_use", "inactivity", "resting", "extended_interaction"]
Reason = Literal["wrong_activity", "wrong_person", "duplicate", "insufficient_evidence"]
Status = Literal["new", "confirmed", "rejected"]


class Thresholds(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    inactivity_seconds: float = Field(default=60, ge=1, le=3600)
    resting_seconds: float = Field(default=30, ge=1, le=3600)
    phone_seconds: float = Field(default=3, ge=3, le=120)
    interaction_seconds: float = Field(default=90, ge=1, le=3600)
    shared_fps: int = Field(default=10, ge=1, le=15)
    minimum_camera_fps: int = Field(default=2, ge=1, le=15)
    active_camera_cap: int = Field(default=6, ge=1, le=64)
    primary_retention_days: int = Field(default=0, ge=0, le=3650)
    retention_days: int = Field(default=30, ge=1, le=3650)
    fusion_window_seconds: float = Field(default=5, ge=0, le=60)
    motion_ratio: float = Field(default=0.045, ge=0.005, le=0.5)
    interaction_distance: float = Field(default=1.1, ge=0.1, le=4)
    phone_region_ratio: float = Field(default=0.12, ge=0.01, le=0.5)
    phone_k: int = Field(default=4, ge=1, le=30)
    phone_m: int = Field(default=6, ge=1, le=30)
    cooldown_seconds: float = Field(default=20, ge=1, le=3600)
    face_unverified_seconds: int = Field(default=15, ge=3, le=60)
    face_match_threshold: float = Field(default=0.35, ge=0.1, le=0.99)

    @model_validator(mode="after")
    def valid_votes(self) -> "Thresholds":
        if self.phone_k > self.phone_m:
            raise ValueError("Votes exceed window.")
        return self


class EncryptedTemplate(BaseModel):
    employee_id: UUID
    code: str
    name: str
    ciphertext: str


class TemplateFeed(BaseModel):
    departments: dict[UUID, UUID] = Field(default_factory=dict)
    org_id: UUID
    templates: list[EncryptedTemplate]
    thresholds: Thresholds


class EventInput(BaseModel):
    partner_id: UUID | None = None
    threshold_seconds: float | None = Field(default=None, gt=0, le=3600)
    needs_review: bool = False
    clarity_score: float = Field(default=0, ge=0, le=1)
    station_id: UUID | None = None
    model_config = ConfigDict(extra="forbid")
    event_id: UUID
    camera_id: UUID
    employee_id: UUID | None = None
    identity_confidence: float | None = Field(default=None, ge=0, le=1)
    activity: Activity
    started_at: AwareDatetime
    ended_at: AwareDatetime
    rule_fired_at: AwareDatetime
    confidence: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def time_order(self) -> "EventInput":
        if self.partner_id and self.activity != "extended_interaction":
            raise ValueError("Only interaction events have partners.")
        if self.started_at > self.ended_at or self.ended_at > self.rule_fired_at:
            raise ValueError("Invalid time range.")
        return self


class EvidenceView(BaseModel):
    area_id: UUID
    area: str
    department_id: UUID
    department: str
    view_id: UUID
    camera_id: UUID
    camera: str
    clarity_score: float
    is_primary: bool
    available: bool


class EventView(BaseModel):
    partner_identity: str | None = None
    threshold_seconds: float | None = None
    rejection_reason: Reason | None = None
    views: list[EvidenceView] = Field(default_factory=list)
    event_id: UUID
    camera_id: UUID
    camera: str
    employee_id: UUID | None
    identity: str
    identity_confidence: float | None
    activity: Activity
    severity: Literal["alert", "needs_review"]
    started_at: datetime
    ended_at: datetime
    rule_fired_at: datetime
    confidence: float
    status: Status
    synthetic: bool


class DeletedEvents(BaseModel):
    deleted: int


class AuditEntry(BaseModel):
    at: datetime
    action: str
    user_id: UUID
    target_id: UUID | None


class Review(BaseModel):
    rejection_reason: Reason | None = None
    model_config = ConfigDict(extra="forbid")
    status: Literal["confirmed", "rejected"] | None = None
    employee_id: UUID | None = None

    @model_validator(mode="after")
    def has_action(self) -> "Review":
        if self.rejection_reason and self.status != "rejected":
            raise ValueError("Reason requires rejection.")
        if self.status is None and "employee_id" not in self.model_fields_set:
            raise ValueError("No review action supplied.")
        return self
