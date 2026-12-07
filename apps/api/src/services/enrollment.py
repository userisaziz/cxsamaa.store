"""Voiceprint enrollment and consent (diagram: enroll voice once, consent first).

Rules:
- Nothing is enrolled without a granted consent.
- Withdrawing consent deletes the voiceprints and their sample audio.
- Samples live under enrollment/<salesperson_id>/ and are never reused for
  another salesperson.
"""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.enrollment import CONSENT_GRANTED, CONSENT_WITHDRAWN, VoiceprintConsent
from src.models.transcript import SpeakerVoiceprint

CONSENT_TEXT_VERSION = "voice-enrollment-v1"
MAX_SAMPLES = 10
ENROLLMENT_PREFIX = "enrollment"


class EnrollmentError(Exception):
    pass


def sample_key(salesperson_id: uuid.UUID) -> str:
    return f"{ENROLLMENT_PREFIX}/{salesperson_id}/{uuid.uuid4()}.wav"


def key_belongs_to(key: str, salesperson_id: uuid.UUID) -> bool:
    return key.startswith(f"{ENROLLMENT_PREFIX}/{salesperson_id}/") and ".." not in key


async def current_consent(db: AsyncSession, salesperson_id: uuid.UUID) -> str | None:
    row = (
        await db.execute(
            select(VoiceprintConsent)
            .where(VoiceprintConsent.salesperson_id == salesperson_id)
            .order_by(VoiceprintConsent.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return row.status if row else None


async def grant_consent(
    db: AsyncSession, salesperson_id: uuid.UUID, actor_id: uuid.UUID | None
) -> VoiceprintConsent:
    if await current_consent(db, salesperson_id) == CONSENT_GRANTED:
        raise EnrollmentError("Consent is already granted")
    row = VoiceprintConsent(
        id=uuid.uuid4(),
        salesperson_id=salesperson_id,
        status=CONSENT_GRANTED,
        consent_text_version=CONSENT_TEXT_VERSION,
        recorded_by=actor_id,
    )
    db.add(row)
    await db.flush()
    return row


async def withdraw_consent(
    db: AsyncSession, salesperson_id: uuid.UUID, actor_id: uuid.UUID | None
) -> int:
    """Record the withdrawal and delete their voiceprints. Returns rows deleted."""
    if await current_consent(db, salesperson_id) != CONSENT_GRANTED:
        raise EnrollmentError("No granted consent to withdraw")
    db.add(
        VoiceprintConsent(
            id=uuid.uuid4(),
            salesperson_id=salesperson_id,
            status=CONSENT_WITHDRAWN,
            consent_text_version=CONSENT_TEXT_VERSION,
            recorded_by=actor_id,
        )
    )
    result = await db.execute(
        delete(SpeakerVoiceprint).where(
            SpeakerVoiceprint.salesperson_id == salesperson_id
        )
    )
    await db.flush()
    return result.rowcount or 0


async def create_pending_voiceprint(
    db: AsyncSession, salesperson_id: uuid.UUID, keys: list[str]
) -> SpeakerVoiceprint:
    if not 1 <= len(keys) <= MAX_SAMPLES:
        raise EnrollmentError(f"Send between 1 and {MAX_SAMPLES} samples")
    if await current_consent(db, salesperson_id) != CONSENT_GRANTED:
        raise EnrollmentError("Consent must be granted before enrollment")
    if not all(key_belongs_to(k, salesperson_id) for k in keys):
        raise EnrollmentError("Sample keys must belong to this salesperson")
    from src.ai.voiceprint import engine_for_provider
    from src.services.pipeline_settings import get_active_settings

    cfg = (await get_active_settings(db)).settings
    if cfg.voiceprint_provider == "catalog_embedding":
        from src.ai.speaker_embedding import engine_for

        engine = engine_for(cfg.voiceprint_provider, cfg.voiceprint_model)
    else:
        engine = engine_for_provider(cfg.voiceprint_provider)
    row = SpeakerVoiceprint(
        id=uuid.uuid4(),
        salesperson_id=salesperson_id,
        engine=engine,
        status="pending",
        sample_count=len(keys),
        notes="\n".join(keys),
    )
    db.add(row)
    await db.flush()
    return row


def sample_keys_of(voiceprint: SpeakerVoiceprint) -> list[str]:
    """Sample file keys kept in ``notes``. Other lines (such as an error) are ignored."""
    prefix = f"{ENROLLMENT_PREFIX}/"
    return [k for k in (voiceprint.notes or "").split("\n") if k.startswith(prefix)]
