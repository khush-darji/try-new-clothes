import uuid

from fastapi import Depends
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.session import get_session
from app.db.tables import User

_dev_user_ready: set[uuid.UUID] = set()


async def current_user_id(
    session: AsyncSession = Depends(get_session), settings: Settings = Depends(get_settings)
) -> uuid.UUID:
    """The acting user. TODO(TNC-11): replace with the authenticated user from the JWT."""
    user_id = uuid.UUID(settings.dev_user_id)
    if user_id not in _dev_user_ready:
        await session.execute(
            insert(User).values(id=user_id, display_name="Local dev user").on_conflict_do_nothing()
        )
        await session.commit()
        _dev_user_ready.add(user_id)
    return user_id
