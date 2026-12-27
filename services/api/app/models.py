from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    Text,
    UniqueConstraint,
    event,
    false,
    func,
    text,
    true,
)
from sqlalchemy.engine import Connection
from sqlalchemy.orm import DeclarativeBase, Mapped, Mapper, mapped_column


class Base(DeclarativeBase):
    pass


class Organization(Base):
    __tablename__ = "orgs"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("org_id", "name"),)

    org_id: Mapped[UUID] = mapped_column(ForeignKey("orgs.id"), primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(Text)
    archived: Mapped[bool] = mapped_column(Boolean, server_default=false())


class Area(Base):
    __tablename__ = "areas"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "department_id"], ["departments.org_id", "departments.id"]
        ),
        UniqueConstraint("org_id", "department_id", "name"),
    )

    org_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    department_id: Mapped[UUID]
    name: Mapped[str] = mapped_column(Text)


@event.listens_for(Organization, "after_insert")
def initialize_department(
    mapper: Mapper, connection: Connection, org: Organization
) -> None:
    defaults = {"org_id": org.id, "id": org.id, "name": "Unassigned"}
    connection.execute(Department.__table__.insert(), defaults)
    connection.execute(Area.__table__.insert(), {**defaults, "department_id": org.id})


class ManagerDepartment(Base):
    __tablename__ = "manager_departments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "user_id"], ["users.org_id", "users.id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["org_id", "department_id"],
            ["departments.org_id", "departments.id"],
            ondelete="CASCADE",
        ),
    )

    org_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    department_id: Mapped[UUID] = mapped_column(primary_key=True)


class DepartmentAccessChange(Base):
    __tablename__ = "department_access_changes"
    __table_args__ = (
        ForeignKeyConstraint(["org_id", "manager_id"], ["users.org_id", "users.id"]),
    )

    org_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    manager_id: Mapped[UUID]
    restricted: Mapped[bool]
    department_count: Mapped[int]
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Camera(Base):
    __tablename__ = "cameras"
    regions: Mapped[list[dict]] = mapped_column(JSON, server_default="[]")
    mode: Mapped[str] = mapped_column(Text, server_default="single")
    station_id: Mapped[UUID | None]
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_cameras_org_id_id"),
        ForeignKeyConstraint(["org_id", "area_id"], ["areas.org_id", "areas.id"]),
        CheckConstraint("mode IN ('single','several')"),
        CheckConstraint("mode='single' OR station_id IS NULL"),
        Index("ix_cameras_org_area", "org_id", "area_id"),
    )
    area_id: Mapped[UUID]

    id: Mapped[UUID] = mapped_column(primary_key=True)
    org_id: Mapped[UUID] = mapped_column(
        ForeignKey("orgs.id", name="fk_cameras_org_id")
    )
    name: Mapped[str] = mapped_column(Text)
    rtsp_url_encrypted: Mapped[str] = mapped_column(Text)
    source_type: Mapped[str] = mapped_column(server_default="rtsp")
    source_label: Mapped[str] = mapped_column(server_default="RTSP camera")
    last_status: Mapped[str] = mapped_column(server_default="offline")
    location: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool | None] = mapped_column(Boolean, server_default=true())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        UniqueConstraint("org_id", "id", name="uq_users_org_id_id"),
        CheckConstraint("role IN ('admin', 'manager')", name="ck_users_role"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("orgs.id", name="fk_users_org_id"))
    email: Mapped[str] = mapped_column(Text)
    department_restricted: Mapped[bool] = mapped_column(server_default=false())
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool | None] = mapped_column(Boolean, server_default=true())
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class SetupState(Base):
    __tablename__ = "setup_state"
    __table_args__ = (CheckConstraint("id = 1", name="ck_setup_state_singleton"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    org_id: Mapped[UUID | None] = mapped_column(ForeignKey("orgs.id"))


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "user_id"],
            ["users.org_id", "users.id"],
            name="fk_auth_sessions_org_user",
            ondelete="CASCADE",
        ),
    )

    org_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID]
    refresh_digest: Mapped[bytes] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (
        UniqueConstraint("org_id", "code"),
        ForeignKeyConstraint(
            ["org_id", "department_id"], ["departments.org_id", "departments.id"]
        ),
        Index("ix_employees_org_department", "org_id", "department_id"),
    )
    department_id: Mapped[UUID]
    org_id: Mapped[UUID] = mapped_column(ForeignKey("orgs.id"), primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str]
    name: Mapped[str]
    department: Mapped[str]
    is_active: Mapped[bool] = mapped_column(default=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Consent(Base):
    __tablename__ = "consents"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "employee_id"], ["employees.org_id", "employees.id"]
        ),
    )
    org_id: Mapped[UUID] = mapped_column(ForeignKey("orgs.id"), primary_key=True)
    employee_id: Mapped[UUID] = mapped_column(primary_key=True)
    given_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True
    )
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    purpose: Mapped[str]


class FaceEmbedding(Base):
    __tablename__ = "face_embeddings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "employee_id"], ["employees.org_id", "employees.id"]
        ),
    )
    org_id: Mapped[UUID] = mapped_column(ForeignKey("orgs.id"), primary_key=True)
    employee_id: Mapped[UUID] = mapped_column(primary_key=True)
    pose: Mapped[str] = mapped_column(primary_key=True)
    ciphertext: Mapped[bytes]
    quality: Mapped[float]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        ForeignKeyConstraint(["org_id", "user_id"], ["users.org_id", "users.id"]),
    )
    org_id: Mapped[UUID] = mapped_column(ForeignKey("orgs.id"), primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID]
    action: Mapped[str]
    target_id: Mapped[UUID | None]
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ActivityEvent(Base):
    __tablename__ = "events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "recorded_area_id"], ["areas.org_id", "areas.id"]
        ),
        Index("ix_events_org_area_time", "org_id", "recorded_area_id", "rule_fired_at"),
        ForeignKeyConstraint(["org_id", "camera_id"], ["cameras.org_id", "cameras.id"]),
        ForeignKeyConstraint(
            ["org_id", "employee_id"], ["employees.org_id", "employees.id"]
        ),
        ForeignKeyConstraint(
            ["org_id", "partner_id"],
            ["employees.org_id", "employees.id"],
            name="fk_event_partner",
        ),
        CheckConstraint(
            "activity IN ('phone_use','inactivity','resting','extended_interaction')"
        ),
        CheckConstraint("status IN ('new','confirmed','rejected')"),
        CheckConstraint("severity IN ('alert','needs_review')"),
        Index("ix_events_org_time", "org_id", "rule_fired_at"),
    )
    org_id: Mapped[UUID] = mapped_column(ForeignKey("orgs.id"), primary_key=True)
    event_id: Mapped[UUID] = mapped_column(primary_key=True)
    recorded_area_id: Mapped[UUID]
    camera_id: Mapped[UUID]
    employee_id: Mapped[UUID | None]
    partner_id: Mapped[UUID | None]
    threshold_seconds: Mapped[float | None]
    rejection_reason: Mapped[str | None]
    identity_confidence: Mapped[float | None]
    activity: Mapped[str]
    severity: Mapped[str]
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    rule_fired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confidence: Mapped[float]
    status: Mapped[str] = mapped_column(default="new")
    snapshot_key: Mapped[str]
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    synthetic: Mapped[bool] = mapped_column(default=False)


class RuleSettings(Base):
    __tablename__ = "rule_settings"
    org_id: Mapped[UUID] = mapped_column(ForeignKey("orgs.id"), primary_key=True)
    thresholds: Mapped[dict] = mapped_column(JSON)


class EventCameraView(Base):
    __tablename__ = "event_views"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "event_id"], ["events.org_id", "events.event_id"]
        ),
        ForeignKeyConstraint(["org_id", "camera_id"], ["cameras.org_id", "cameras.id"]),
        ForeignKeyConstraint(["org_id", "area_id"], ["areas.org_id", "areas.id"]),
        UniqueConstraint("org_id", "event_id", "camera_id"),
        CheckConstraint("clarity_score BETWEEN 0 AND 1"),
        Index(
            "uq_event_primary",
            "org_id",
            "event_id",
            unique=True,
            sqlite_where=text("is_primary"),
            postgresql_where=text("is_primary"),
        ),
    )

    org_id: Mapped[UUID] = mapped_column(primary_key=True)
    view_id: Mapped[UUID] = mapped_column(primary_key=True)
    event_id: Mapped[UUID]
    camera_id: Mapped[UUID]
    area_id: Mapped[UUID]
    station_id: Mapped[UUID | None]
    snapshot_key: Mapped[str | None]
    clarity_score: Mapped[float]
    is_primary: Mapped[bool]
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ShiftAssignment(Base):
    __tablename__ = "shift_assignments"
    __table_args__ = (
        CheckConstraint("ends_at>starts_at"),
        ForeignKeyConstraint(
            ["org_id", "employee_id"],
            ["employees.org_id", "employees.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "department_id"], ["departments.org_id", "departments.id"]
        ),
        UniqueConstraint("org_id", "department_id", "station_id", "starts_at"),
    )
    org_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    department_id: Mapped[UUID]
    station_id: Mapped[UUID]
    employee_id: Mapped[UUID]
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CoveragePeriod(Base):
    __tablename__ = "coverage_periods"
    __table_args__ = (
        ForeignKeyConstraint(["org_id", "camera_id"], ["cameras.org_id", "cameras.id"]),
        ForeignKeyConstraint(["org_id", "area_id"], ["areas.org_id", "areas.id"]),
        CheckConstraint("ends_at>=starts_at"),
    )
    org_id: Mapped[UUID] = mapped_column(primary_key=True)
    camera_id: Mapped[UUID] = mapped_column(primary_key=True)
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True
    )
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    area_id: Mapped[UUID]
    live: Mapped[bool]


class RetentionRun(Base):
    __tablename__ = "retention_runs"
    org_id: Mapped[UUID] = mapped_column(ForeignKey("orgs.id"), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    removed: Mapped[int]
    failed: Mapped[int]
