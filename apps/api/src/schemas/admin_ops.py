"""Schemas for the admin operations API."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AuditEntryOut(BaseModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    action: str
    entity: str
    entity_id: str | None
    payload: dict[str, Any]
    created_at: datetime


class ReviewItemOut(BaseModel):
    id: uuid.UUID
    kind: str
    recording_id: uuid.UUID | None
    payload: dict[str, Any]
    status: str
    resolution: str | None
    note: str | None
    created_at: datetime
    resolved_at: datetime | None


class ResolveIn(BaseModel):
    resolution: str = Field(pattern="^(confirmed|rejected|dismissed)$")
    note: str | None = Field(default=None, max_length=1000)


class ThresholdsIn(BaseModel):
    thresholds: dict[str, float]


class ThresholdsOut(BaseModel):
    store_id: uuid.UUID
    thresholds: dict[str, float]


class ScheduleIn(BaseModel):
    cron_expr: str = Field(min_length=9, max_length=100)
    enabled: bool = True


class ScheduleOut(BaseModel):
    cron_expr: str | None
    enabled: bool
    next_run_at: datetime | None
    last_run_at: datetime | None


class TickOut(BaseModel):
    due: bool
    started: int
    next_run_at: datetime | None
