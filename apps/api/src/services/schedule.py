"""Pipeline schedule: a stored cron expression, and a tick that Cloud Scheduler calls.

The tick starts processing for every UPLOADED recording when the schedule is
due. Schedule times are UTC.
"""

from __future__ import annotations

import hmac
import uuid
from datetime import datetime, timezone

from croniter import croniter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.admin_ops import PipelineSchedule

MAX_CRON_LENGTH = 100


class ScheduleError(Exception):
    pass


def validate_cron(expr: str) -> str:
    expr = " ".join(expr.split())
    if len(expr) > MAX_CRON_LENGTH or not croniter.is_valid(expr):
        raise ScheduleError(f"'{expr}' is not a valid cron expression (5 fields, UTC)")
    return expr


def next_run_after(expr: str, after: datetime) -> datetime:
    return croniter(expr, after).get_next(datetime)


async def get_schedule(db: AsyncSession) -> PipelineSchedule | None:
    return (await db.execute(select(PipelineSchedule).limit(1))).scalar_one_or_none()


async def put_schedule(
    db: AsyncSession,
    cron_expr: str,
    enabled: bool,
    actor_id: uuid.UUID | None,
    now: datetime | None = None,
) -> PipelineSchedule:
    now = now or datetime.now(timezone.utc)
    expr = validate_cron(cron_expr)
    row = await get_schedule(db)
    if row is None:
        row = PipelineSchedule(id=uuid.uuid4())
        db.add(row)
    row.cron_expr = expr
    row.enabled = enabled
    row.next_run_at = next_run_after(expr, now) if enabled else None
    row.updated_by = actor_id
    row.updated_at = now
    await db.flush()
    return row


def verify_tick_token(presented: str | None, expected: str) -> None:
    if not expected:
        raise ScheduleError("Schedule tick is disabled: SCHEDULE_TICK_TOKEN is not set")
    if not presented or not hmac.compare_digest(presented, expected):
        raise PermissionError("Invalid tick token")


def is_due(row: PipelineSchedule, now: datetime) -> bool:
    return bool(row.enabled and row.next_run_at and row.next_run_at <= now)


def advance(row: PipelineSchedule, now: datetime) -> None:
    row.last_run_at = now
    row.next_run_at = next_run_after(row.cron_expr, now)
