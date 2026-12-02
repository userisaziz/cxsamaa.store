"""Review queue: items a person must decide.

The pipeline writes REVIEW outcomes here and keeps going. Nothing in the
pipeline waits for a decision (diagram: "REVIEW never blocks").
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.admin_ops import ReviewItem

OPEN = "open"
RESOLVED = "resolved"
ALLOWED_RESOLUTIONS = {
    "confirmed",  # the match is right
    "rejected",  # the match is wrong
    "dismissed",  # no action needed
}


class ReviewError(Exception):
    pass


async def list_items(
    db: AsyncSession, status: str = OPEN, limit: int = 100
) -> list[ReviewItem]:
    result = await db.execute(
        select(ReviewItem)
        .where(ReviewItem.status == status)
        .order_by(ReviewItem.created_at)
        .limit(limit)
    )
    return list(result.scalars().all())


async def resolve_item(
    db: AsyncSession,
    item_id: uuid.UUID,
    resolution: str,
    actor_id: uuid.UUID | None,
    note: str | None = None,
) -> ReviewItem:
    if resolution not in ALLOWED_RESOLUTIONS:
        raise ReviewError(f"resolution must be one of {sorted(ALLOWED_RESOLUTIONS)}")
    item = (
        await db.execute(select(ReviewItem).where(ReviewItem.id == item_id))
    ).scalar_one_or_none()
    if item is None:
        raise LookupError(f"Review item {item_id} not found")
    if item.status == RESOLVED:
        raise ReviewError("Review item is already resolved")
    item.status = RESOLVED
    item.resolution = resolution
    item.note = note
    item.resolved_by = actor_id
    item.resolved_at = datetime.now(timezone.utc)
    await db.flush()
    return item


def open_review_item_sync(
    kind: str, payload: dict, recording_id: str | None = None
) -> None:
    """Write an open item from worker code. Used for REVIEW outcomes."""
    from src.services.pipeline_settings import _sync_session_factory

    with _sync_session_factory()() as session:
        session.add(
            ReviewItem(
                id=uuid.uuid4(),
                kind=kind,
                recording_id=uuid.UUID(recording_id) if recording_id else None,
                payload=payload,
                status=OPEN,
            )
        )
        session.commit()
