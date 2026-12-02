"""Voiceprint consent: who agreed to enrollment, and who withdrew."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base

CONSENT_GRANTED = "granted"
CONSENT_WITHDRAWN = "withdrawn"


class VoiceprintConsent(Base):
    """Each grant or withdrawal is a row. The newest row is the current state."""

    __tablename__ = "voiceprint_consents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    salesperson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("salespeople.id"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    consent_text_version: Mapped[str] = mapped_column(String(40), nullable=False)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
