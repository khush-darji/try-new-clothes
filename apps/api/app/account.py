"""Account deletion and photo-processing consent (TNC-14)."""

import logging
import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import deps
from app.config import Settings
from app.db.tables import User

log = logging.getLogger(__name__)


async def set_photo_consent(session: AsyncSession, user_id: uuid.UUID, given: bool) -> User:
    await session.execute(
        update(User).where(User.id == user_id).values(photo_consent_at=datetime.now(UTC) if given else None)
    )
    await session.commit()
    return await deps.get_user(session, user_id)


async def delete_account(session: AsyncSession, user_id: uuid.UUID, settings: Settings) -> None:
    """Delete the user and everything they own.

    Every user-owned table cascades on users.id (photos, body profile, garments, try-ons, looks,
    AR/VR exports), so one DELETE removes it all. Stored files: none yet; photo/render storage
    arrives with TNC-12 and must add its cleanup here.
    """
    user = await deps.get_user(session, user_id)
    subject = user.auth_subject
    await session.execute(delete(User).where(User.id == user_id))
    await session.commit()
    deps.forget_user(user_id, subject)
    if subject and settings.auth_mode == "clerk" and settings.clerk_secret_key:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                res = await client.delete(
                    f"https://api.clerk.com/v1/users/{subject}",
                    headers={"Authorization": f"Bearer {settings.clerk_secret_key}"},
                )
            if res.status_code >= 400 and res.status_code != 404:
                log.warning("Clerk user deletion failed with HTTP %s", res.status_code)
        except httpx.HTTPError as e:  # data is already gone; the Clerk login can be removed later
            log.warning("Clerk user deletion failed: %s", type(e).__name__)
