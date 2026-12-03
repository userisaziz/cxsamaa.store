"""Schemas for admin user invites (onboarding managers, operators and salespeople)."""

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from src.models.user import UserRole


class UserInviteIn(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    full_name: str = Field(min_length=2, max_length=255)
    role: UserRole
    brand_id: uuid.UUID | None = None
    store_id: uuid.UUID | None = None
    salesperson_id: uuid.UUID | None = None

    @field_validator("email")
    @classmethod
    def _email_shape(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("email is not valid")
        return value


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: UserRole
    brand_id: uuid.UUID | None
    store_id: uuid.UUID | None
    salesperson_id: uuid.UUID | None
    is_active: bool
    created_at: datetime | None = None


class UserInviteOut(BaseModel):
    user: UserOut
    temporary_password: str  # shown once; no email is sent yet
