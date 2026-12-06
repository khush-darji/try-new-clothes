import uuid

from fastapi import Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import AuthError, verify_token
from app.config import Settings, get_settings
from app.db.session import get_session
from app.db.tables import User

_dev_user_ready: set[uuid.UUID] = set()
# Clerk subject -> our user id. Small in-process cache to avoid an upsert on every request.
_subject_to_user: dict[str, uuid.UUID] = {}


async def _dev_user(session: AsyncSession, settings: Settings) -> uuid.UUID:
    user_id = uuid.UUID(settings.dev_user_id)
    if user_id not in _dev_user_ready:
        await session.execute(
            insert(User).values(id=user_id, display_name="Local dev user").on_conflict_do_nothing()
        )
        await session.commit()
        _dev_user_ready.add(user_id)
    return user_id


async def _user_for_subject(session: AsyncSession, subject: str, email: str | None) -> uuid.UUID:
    if subject in _subject_to_user:
        return _subject_to_user[subject]
    ins = insert(User).values(auth_subject=subject, email=email)
    stmt = ins.on_conflict_do_update(
        constraint="users_auth_subject_key",
        set_={"email": func.coalesce(ins.excluded.email, User.email)},
    ).returning(User.id)
    user_id = (await session.execute(stmt)).scalar_one()
    await session.commit()
    _subject_to_user[subject] = user_id
    return user_id


async def current_user_id(
    request: Request,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> uuid.UUID:
    """The signed-in user (auth_mode=clerk) or the local dev user (auth_mode=dev)."""
    if settings.auth_mode == "dev":
        return await _dev_user(session, settings)

    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Sign in required", headers={"WWW-Authenticate": "Bearer"})
    try:
        identity = await verify_token(token, settings)
    except AuthError as e:
        raise HTTPException(401, str(e), headers={"WWW-Authenticate": "Bearer"}) from e
    return await _user_for_subject(session, identity.subject, identity.email)


async def get_user(session: AsyncSession, user_id: uuid.UUID) -> User:
    return (await session.scalars(select(User).where(User.id == user_id))).one()


def forget_user(user_id: uuid.UUID, subject: str | None) -> None:
    """Drop cached ids after account deletion, so the next request starts fresh."""
    _dev_user_ready.discard(user_id)
    if subject:
        _subject_to_user.pop(subject, None)
