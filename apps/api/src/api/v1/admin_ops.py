"""Admin operations: audit log, review queue, store thresholds, pipeline schedule."""

import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import require_operator_up
from src.api.v1.admin_runs import _start_recording
from src.config import settings
from src.database import get_db
from src.models.recording import Recording, RecordingStatus
from src.models.user import User
from src.schemas.admin_ops import (
    AuditEntryOut,
    ResolveIn,
    ReviewItemOut,
    ScheduleIn,
    ScheduleOut,
    ThresholdsIn,
    ThresholdsOut,
    TickOut,
)
from src.services import schedule as schedule_svc
from src.services import store_thresholds as thresholds_svc
from src.services.audit import list_audit
from src.services.review_queue import ReviewError, list_items, resolve_item

router = APIRouter(prefix="/admin", tags=["Admin operations"])

TICK_BATCH_LIMIT = 200


def _bad(detail: str, code: int = status.HTTP_400_BAD_REQUEST) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


@router.get("/audit-log", response_model=list[AuditEntryOut])
async def get_audit_log(
    entity: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    rows = await list_audit(
        db, entity=entity, limit=min(max(limit, 1), 200), offset=max(offset, 0)
    )
    return [
        AuditEntryOut(
            id=r.id,
            actor_id=r.actor_id,
            action=r.action,
            entity=r.entity,
            entity_id=r.entity_id,
            payload=r.payload,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/review-queue", response_model=list[ReviewItemOut])
async def get_review_queue(
    status_filter: str = "open",
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    if status_filter not in ("open", "resolved"):
        raise _bad("status must be 'open' or 'resolved'")
    return await list_items(db, status=status_filter)


@router.post("/review-queue/{item_id}/resolve", response_model=ReviewItemOut)
async def post_resolve(
    item_id: uuid.UUID,
    body: ResolveIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_operator_up),
):
    try:
        return await resolve_item(db, item_id, body.resolution, user.id, body.note)
    except LookupError as exc:
        raise _bad(str(exc), status.HTTP_404_NOT_FOUND) from exc
    except ReviewError as exc:
        raise _bad(str(exc), status.HTTP_409_CONFLICT) from exc


@router.get("/stores/{store_id}/thresholds", response_model=ThresholdsOut)
async def get_store_thresholds(
    store_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    try:
        values = await thresholds_svc.get_thresholds(db, store_id)
    except LookupError as exc:
        raise _bad(str(exc), status.HTTP_404_NOT_FOUND) from exc
    return ThresholdsOut(store_id=store_id, thresholds=values)


@router.put("/stores/{store_id}/thresholds", response_model=ThresholdsOut)
async def put_store_thresholds(
    store_id: uuid.UUID,
    body: ThresholdsIn,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    try:
        values = await thresholds_svc.put_thresholds(db, store_id, body.thresholds)
    except LookupError as exc:
        raise _bad(str(exc), status.HTTP_404_NOT_FOUND) from exc
    except thresholds_svc.ThresholdError as exc:
        raise _bad(str(exc), status.HTTP_422_UNPROCESSABLE_ENTITY) from exc
    return ThresholdsOut(store_id=store_id, thresholds=values)


@router.get("/schedule", response_model=ScheduleOut)
async def get_schedule(
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    row = await schedule_svc.get_schedule(db)
    if row is None:
        return ScheduleOut(
            cron_expr=None, enabled=False, next_run_at=None, last_run_at=None
        )
    return ScheduleOut(
        cron_expr=row.cron_expr,
        enabled=row.enabled,
        next_run_at=row.next_run_at,
        last_run_at=row.last_run_at,
    )


@router.put("/schedule", response_model=ScheduleOut)
async def put_schedule(
    body: ScheduleIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_operator_up),
):
    try:
        row = await schedule_svc.put_schedule(db, body.cron_expr, body.enabled, user.id)
    except schedule_svc.ScheduleError as exc:
        raise _bad(str(exc), status.HTTP_422_UNPROCESSABLE_ENTITY) from exc
    return ScheduleOut(
        cron_expr=row.cron_expr,
        enabled=row.enabled,
        next_run_at=row.next_run_at,
        last_run_at=row.last_run_at,
    )


@router.post("/schedule/tick", response_model=TickOut)
async def schedule_tick(
    db: AsyncSession = Depends(get_db),
    x_schedule_token: str | None = Header(default=None),
):
    """Called by Cloud Scheduler. Uses a shared token, not a user session."""
    from datetime import datetime, timezone

    try:
        schedule_svc.verify_tick_token(x_schedule_token, settings.schedule_tick_token)
    except PermissionError as exc:
        raise _bad(str(exc), status.HTTP_403_FORBIDDEN) from exc
    except schedule_svc.ScheduleError as exc:
        raise _bad(str(exc), status.HTTP_503_SERVICE_UNAVAILABLE) from exc

    now = datetime.now(timezone.utc)
    row = await schedule_svc.get_schedule(db)
    if row is None or not schedule_svc.is_due(row, now):
        return TickOut(
            due=False,
            started=0,
            next_run_at=row.next_run_at if row else None,
        )

    uploaded = (
        (
            await db.execute(
                select(Recording.id)
                .where(Recording.status == RecordingStatus.UPLOADED)
                .limit(TICK_BATCH_LIMIT)
            )
        )
        .scalars()
        .all()
    )
    for rec_id in uploaded:
        await run_in_threadpool(_start_recording, str(rec_id))

    schedule_svc.advance(row, now)
    await db.flush()
    return TickOut(due=True, started=len(uploaded), next_run_at=row.next_run_at)
