"""Per-store, per-microphone voiceprint match thresholds (diagram: per store mic)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.store import Store

MAX_MICS = 50


class ThresholdError(Exception):
    pass


def validate_thresholds(thresholds: dict[str, float]) -> dict[str, float]:
    if len(thresholds) > MAX_MICS:
        raise ThresholdError(f"At most {MAX_MICS} microphones per store")
    clean: dict[str, float] = {}
    for mic, value in thresholds.items():
        name = mic.strip()
        if not name or len(name) > 64:
            raise ThresholdError(f"Microphone id '{mic}' must be 1 to 64 characters")
        if not 0.0 <= float(value) <= 1.0:
            raise ThresholdError(f"Threshold for '{name}' must be between 0 and 1")
        clean[name] = round(float(value), 4)
    return clean


async def get_thresholds(db: AsyncSession, store_id: uuid.UUID) -> dict[str, float]:
    store = (
        await db.execute(select(Store).where(Store.id == store_id))
    ).scalar_one_or_none()
    if store is None:
        raise LookupError(f"Store {store_id} not found")
    return dict(store.audio_thresholds or {})


async def put_thresholds(
    db: AsyncSession, store_id: uuid.UUID, thresholds: dict[str, float]
) -> dict[str, float]:
    store = (
        await db.execute(select(Store).where(Store.id == store_id))
    ).scalar_one_or_none()
    if store is None:
        raise LookupError(f"Store {store_id} not found")
    store.audio_thresholds = validate_thresholds(thresholds)
    await db.flush()
    return dict(store.audio_thresholds)
