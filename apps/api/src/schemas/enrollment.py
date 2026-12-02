"""Schemas for consent and voiceprint enrollment."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class SalespersonIn(BaseModel):
    salesperson_id: uuid.UUID


class UploadUrlIn(BaseModel):
    salesperson_id: uuid.UUID
    content_type: str = Field(default="audio/wav", pattern="^audio/")


class UploadUrlOut(BaseModel):
    key: str
    upload_url: str
    expires_in: int


class CompleteIn(BaseModel):
    salesperson_id: uuid.UUID
    keys: list[str] = Field(min_length=1, max_length=10)


class EnrollmentStatusOut(BaseModel):
    salesperson_id: uuid.UUID
    consent: str | None
    voiceprint_id: uuid.UUID | None
    voiceprint_status: str | None
    updated_at: datetime | None = None


class VoiceprintAdminOut(BaseModel):
    id: uuid.UUID
    salesperson_id: uuid.UUID
    status: str
    sample_count: int
    engine: str
    notes: str | None


class ConsentAdminOut(BaseModel):
    id: uuid.UUID
    salesperson_id: uuid.UUID
    status: str
    consent_text_version: str
    created_at: datetime
