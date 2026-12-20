"""Per-user rate limits and usage tracking for the paid calls (try-on, stylist) (TNC-42).

Only counts and timings are stored: no photos, URLs or prompts.
"""

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.tables import UsageEvent
from app.services import stylist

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
    stylist.last_call_cached.set(False)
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
                cost_usd=0 if status != "ok" or (kind == "suggestions" and stylist.last_call_cached.get()) else cost_for(settings, kind),
            )
        )
        await session.commit()


async def summary(session: AsyncSession, user_id: uuid.UUID, settings: Settings) -> dict[str, dict[str, Any]]:
    now = datetime.now(UTC)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    out: dict[str, dict[str, Any]] = {}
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


async def daily_report(session: AsyncSession, days: int) -> list[dict[str, Any]]:
    """Cross-user calls, failure rate, average latency and cost per day and kind (operators only)."""
    since = (datetime.now(UTC) - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    day = func.date_trunc("day", UsageEvent.created_at)
    rows = (
        await session.execute(
            select(
                day,
                UsageEvent.kind,
                func.count(),
                func.count().filter(UsageEvent.status == "error"),
                func.coalesce(func.avg(UsageEvent.latency_ms), 0),
                func.coalesce(func.sum(UsageEvent.cost_usd), 0),
                func.coalesce(func.percentile_cont(0.95).within_group(UsageEvent.latency_ms), 0),
            )
            .where(UsageEvent.created_at >= since)
            .group_by(day, UsageEvent.kind)
            .order_by(day.desc(), UsageEvent.kind)
        )
    ).all()
    return [
        {
            "date": r[0].date().isoformat(),
            "kind": r[1],
            "calls": r[2],
            "failures": r[3],
            "failureRate": round(r[3] / r[2], 4) if r[2] else 0.0,
            "avgLatencyMs": int(r[4]),
            "p95LatencyMs": int(r[6]),
            "costUsd": round(float(r[5]), 4),
        }
        for r in rows
    ]
