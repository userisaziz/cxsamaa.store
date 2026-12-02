"""Schemas for the admin run-control API."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class RawObjectOut(BaseModel):
    key: str
    etag: str
    size: int
    last_modified: datetime
    recording_id: uuid.UUID | None = None  # set when a recording uses this key
    # True when no recording has this key with this ETag (new, or re-uploaded).
    is_new: bool = True


class StartRunsIn(BaseModel):
    recording_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


class SkippedRun(BaseModel):
    recording_id: uuid.UUID
    reason: str


class StartRunsOut(BaseModel):
    started: list[uuid.UUID]
    skipped: list[SkippedRun]


class RunStatusOut(BaseModel):
    recording_id: str
    control: str
    next_stage: str | None
    completed_stages: list[str]
