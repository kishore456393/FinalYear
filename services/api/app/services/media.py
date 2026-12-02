import time
from uuid import UUID

import jwt
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.workspace import audit
from app.schemas.cameras import MediaGrant
from app.services.auth import ManagerIdentity


def issue(
    db: AsyncSession, m: ManagerIdentity, c: Settings, kind: str, key: UUID
) -> MediaGrant:
    if not c.jwt_secret:
        raise HTTPException(503, "Media signing unavailable.")
    if m.session_id is None:
        raise HTTPException(403, "A manager session is required.")
    exp = int(time.time()) + c.media_ttl_seconds
    token = jwt.encode(
        {
            "aud": "private-media",
            "sub": str(m.id),
            "sid": str(m.session_id),
            "org": str(m.org_id),
            "kind": kind,
            "key": str(key),
            "exp": exp,
        },
        c.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    audit(db, m, f"media.issue.{kind}.{exp}", key)
    return MediaGrant(url=f"/api/media/{kind}/{key}?ticket={token}", expires_at=exp)


def verify(m: ManagerIdentity, c: Settings, kind: str, key: UUID, ticket: str) -> int:
    try:
        claims = jwt.decode(
            ticket,
            c.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            audience="private-media",
            options={"require": ["exp", "sub", "sid", "org", "kind", "key"]},
        )
        if (
            claims["sub"],
            claims["sid"],
            claims["org"],
            claims["kind"],
            claims["key"],
        ) == (
            str(m.id),
            str(m.session_id),
            str(m.org_id),
            kind,
            str(key),
        ):
            return int(claims["exp"])
    except (jwt.InvalidTokenError, AttributeError, ValueError):
        pass
    raise HTTPException(403, "Media access expired or denied.")
