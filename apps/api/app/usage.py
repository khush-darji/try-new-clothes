"""Per-user rate limits and usage tracking for the paid calls (try-on, stylist) (TNC-42).

Only counts and timings are stored: no photos, URLs or prompts.
"""

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.tables import UsageEvent

Kind = Literal["try_on", "suggestions"]
WINDOW = timedelta(hours=1)


def limit_for(settings: Settings, kind: Kind) -> int:
    return settings.try_on_per_hour if kind == "try_on" else settings.suggestions_per_hour


def cost_for(settings: Settings, kind: Kind) -> float:
    """Estimated provider cost of one call; the mock provider and the offline stylist are free."""
    if kind == "try_on":
        return settings.tryon_cost_usd if settings.tryon_provider != "mock" else 0.0
    return settings.stylist_cost_usd if settings.anthropic_api_key else 0.0


async def check_limit(session: AsyncSession, user_id: uuid.UUID, kind: Kind, settings: Settings) -> None:
    """Raise 429 (with Retry-After) when the user used up their calls for the last hour."""
    since = datetime.now(UTC) - WINDOW
    rows = (
        await session.scalars(
            select(UsageEvent.created_at)
            .where(UsageEvent.user_id == user_id, UsageEvent.kind == kind, UsageEvent.created_at > since)
            .order_by(UsageEvent.created_at)
        )
    ).all()
    limit = limit_for(settings, kind)
    if len(rows) >= limit:
        wait = max(1, int((rows[len(rows) - limit] + WINDOW - datetime.now(UTC)).total_seconds()) + 1)
        what = "try-ons" if kind == "try_on" else "suggestion requests"
        raise HTTPException(
            429,
            f"You've reached the limit of {limit} {what} per hour. Please try again in {max(1, wait // 60)} min.",
            headers={"Retry-After": str(wait)},
        )


@asynccontextmanager
async def track(session: AsyncSession, user_id: uuid.UUID, kind: Kind, settings: Settings) -> AsyncIterator[None]:
    """Record one call with its latency and outcome (ok / error), whatever happens inside."""
    started = time.perf_counter()
    status = "ok"
    try:
        yield
    except BaseException:
        status = "error"
        raise
    finally:
        if status == "error":
            await session.rollback()  # leave a clean transaction if the call failed halfway
        session.add(
            UsageEvent(
                user_id=user_id,
                kind=kind,
                status=status,
                latency_ms=int((time.perf_counter() - started) * 1000),
                cost_usd=cost_for(settings, kind) if status == "ok" else 0,
            )
        )
        await session.commit()


async def summary(session: AsyncSession, user_id: uuid.UUID, settings: Settings) -> dict[str, dict]:
    now = datetime.now(UTC)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    out: dict[str, dict] = {}
    for kind in ("try_on", "suggestions"):
        row = (
            await session.execute(
                select(
                    func.count(),
                    func.count().filter(UsageEvent.status == "error"),
                    func.coalesce(func.avg(UsageEvent.latency_ms), 0),
                    func.coalesce(func.sum(UsageEvent.cost_usd), 0),
                ).where(UsageEvent.user_id == user_id, UsageEvent.kind == kind, UsageEvent.created_at >= day_start)
            )
        ).one()
        in_window = (
            await session.scalar(
                select(func.count()).where(
                    UsageEvent.user_id == user_id, UsageEvent.kind == kind, UsageEvent.created_at > now - WINDOW
                )
            )
            or 0
        )
        out[kind] = {
            "usedLastHour": in_window,
            "limitPerHour": limit_for(settings, kind),
            "callsToday": row[0],
            "failuresToday": row[1],
            "avgLatencyMs": int(row[2]),
            "costTodayUsd": round(float(row[3]), 4),
        }
    return out
