import struct
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.workspace import audit, cipher
from app.models import ActivityEvent, Consent, Employee, FaceEmbedding
from app.repositories.departments import employee_department
from app.repositories.employees import active_consent, directory, employee
from app.schemas.employees import (
    CaptureResult,
    Embedding,
    EmployeeCreate,
    EmployeeUpdate,
    EmployeeView,
    IdentityResult,
    Pose,
)
from app.services.auth import ManagerIdentity
from app.services.inference_client import call_worker


async def save_employee(
    db: AsyncSession,
    manager: ManagerIdentity,
    data: EmployeeCreate | EmployeeUpdate,
    key: UUID | None = None,
) -> EmployeeView:
    consent = None
    department = await employee_department(db, manager.org_id, data.department)
    if key:
        row = await employee(db, manager.org_id, key, lock=True)
        consent = await active_consent(db, manager.org_id, key)
    else:
        row = Employee(org_id=manager.org_id)
        db.add(row)
    row.code, row.name, row.department = data.code.upper(), data.name, data.department
    row.department_id = department.id
    row.is_active = data.is_active if isinstance(data, EmployeeUpdate) else True
    try:
        await db.flush()
    except IntegrityError:
        raise HTTPException(409, "Employee code is already in use.") from None
    now = datetime.now(UTC)
    if row.is_active and data.consent:
        if consent is None:
            db.add(
                Consent(
                    org_id=row.org_id,
                    employee_id=row.id,
                    given_at=now,
                    purpose="Workplace activity identification",
                )
            )
    elif consent is not None:
        await withdraw(db, row, now)
    audit(db, manager, "employee.update" if key else "employee.create", row.id)
    await db.flush()
    return (await directory(db, row.org_id, row.id))[0]


async def withdraw(db: AsyncSession, row: Employee, now: datetime) -> None:
    await db.execute(
        update(Consent)
        .where(
            Consent.org_id == row.org_id,
            Consent.employee_id == row.id,
            Consent.withdrawn_at.is_(None),
        )
        .values(withdrawn_at=now)
    )
    await db.execute(
        update(ActivityEvent)
        .where(ActivityEvent.org_id == row.org_id, ActivityEvent.employee_id == row.id)
        .values(employee_id=None, identity_confidence=None)
    )
    await db.execute(
        update(ActivityEvent)
        .where(ActivityEvent.org_id == row.org_id, ActivityEvent.partner_id == row.id)
        .values(partner_id=None)
    )
    await db.execute(
        delete(FaceEmbedding).where(
            FaceEmbedding.org_id == row.org_id, FaceEmbedding.employee_id == row.id
        )
    )


async def remove_employee(
    db: AsyncSession, manager: ManagerIdentity, key: UUID
) -> None:
    row = await employee(db, manager.org_id, key, lock=True)
    await withdraw(db, row, datetime.now(UTC))
    await db.execute(
        delete(Consent).where(Consent.org_id == row.org_id, Consent.employee_id == key)
    )
    await db.delete(row)
    audit(db, manager, "employee.delete", row.id)


async def eligible(
    db: AsyncSession, org: UUID, key: UUID, *, lock: bool = False
) -> Employee:
    row = await employee(db, org, key, lock=lock)
    if not row.is_active or await active_consent(db, org, key) is None:
        raise HTTPException(409, "Active consent is required.")
    return row


async def enroll(
    db: AsyncSession,
    manager: ManagerIdentity,
    config: Settings,
    key: UUID,
    pose: Pose,
    image: bytes,
) -> CaptureResult:
    await eligible(db, manager.org_id, key, lock=True)
    result = Embedding.model_validate(
        (await call_worker(config, "/embed", content=image)).json()
    )
    encrypted = cipher(config).encrypt(struct.pack("<512f", *result.embedding))
    await db.merge(
        FaceEmbedding(
            org_id=manager.org_id,
            employee_id=key,
            pose=pose,
            quality=result.quality,
            ciphertext=encrypted,
            created_at=datetime.now(UTC),
        )
    )
    audit(db, manager, "employee.enroll", key)
    return CaptureResult(pose=pose, quality=result.quality)


async def remove_capture(
    db: AsyncSession, manager: ManagerIdentity, key: UUID, pose: Pose
) -> None:
    await employee(db, manager.org_id, key, lock=True)
    template = await db.get(FaceEmbedding, (manager.org_id, key, pose))
    if template is None:
        raise HTTPException(404, "Enrollment capture not found.")
    await db.delete(template)
    audit(db, manager, "employee.capture.remove", key)


async def identify(
    db: AsyncSession, manager: ManagerIdentity, config: Settings, image: bytes
) -> IdentityResult:
    result = IdentityResult.model_validate(
        (await call_worker(config, f"/identify/{manager.org_id}", content=image)).json()
    )
    audit(db, manager, "employee.identify")
    if result.employee_id:
        try:
            row = await eligible(db, manager.org_id, result.employee_id, lock=True)
            result.name = row.name
            return result
        except HTTPException as exc:
            if exc.status_code not in (404, 409):
                raise
    return IdentityResult(
        employee_id=None, name="Unidentified", similarity=result.similarity
    )


async def refresh_worker_templates(config: Settings, org: UUID) -> None:
    try:
        await call_worker(config, f"/templates/refresh/{org}")
    except HTTPException:
        # The worker still refreshes periodically if this notification fails.
        return
