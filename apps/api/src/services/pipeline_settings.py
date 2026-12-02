"""Read and write the versioned pipeline settings (decision D25).

Every save creates a new version and makes it the only active one. The old
row is kept, so a run can keep using the version it started with, and history
is never rewritten. Each save also writes an audit entry.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.pipeline_settings import AdminAuditLog, PipelineSettingsVersion
from src.pipeline_config.settings import PipelineSettings


@dataclass(frozen=True)
class ActiveSettings:
    version: int
    settings: PipelineSettings


async def get_active_settings(db: AsyncSession) -> ActiveSettings:
    """Return the active version. Falls back to code defaults if no row exists."""
    result = await db.execute(
        select(PipelineSettingsVersion).where(
            PipelineSettingsVersion.is_active.is_(True)
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        return ActiveSettings(version=0, settings=PipelineSettings())
    return ActiveSettings(
        version=row.version,
        settings=PipelineSettings(**row.settings),
    )


async def list_history(
    db: AsyncSession, limit: int = 50
) -> list[PipelineSettingsVersion]:
    result = await db.execute(
        select(PipelineSettingsVersion)
        .order_by(desc(PipelineSettingsVersion.version))
        .limit(limit)
    )
    return list(result.scalars().all())


async def save_settings(
    db: AsyncSession,
    settings: PipelineSettings,
    actor_id: uuid.UUID | None,
) -> ActiveSettings:
    """Save a new active version and audit the change.

    The old active row is deactivated before the new one is inserted, because
    the database allows only one active row.
    """
    latest = await db.execute(
        select(PipelineSettingsVersion.version)
        .order_by(desc(PipelineSettingsVersion.version))
        .limit(1)
    )
    next_version = (latest.scalar_one_or_none() or 0) + 1

    await db.execute(
        update(PipelineSettingsVersion)
        .where(PipelineSettingsVersion.is_active.is_(True))
        .values(is_active=False)
    )
    payload = settings.model_dump(mode="json")
    db.add(
        PipelineSettingsVersion(
            id=uuid.uuid4(),
            version=next_version,
            settings=payload,
            created_by=actor_id,
            is_active=True,
        )
    )
    db.add(
        AdminAuditLog(
            id=uuid.uuid4(),
            actor_id=actor_id,
            action="update",
            entity="pipeline_settings",
            entity_id=str(next_version),
            payload={"settings": payload},
        )
    )
    await db.flush()
    return ActiveSettings(version=next_version, settings=settings)


def get_active_snapshot_sync() -> tuple[int, PipelineSettings]:
    """Return ``(version, settings)`` of the active version, for worker code (sync).

    Falls back to code defaults (version 0) if no row is saved.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from src.config import settings as app_settings

    engine = create_engine(app_settings.database_url_sync)
    try:
        session_factory = sessionmaker(bind=engine)
        with session_factory() as session:
            row = session.execute(
                select(PipelineSettingsVersion).where(
                    PipelineSettingsVersion.is_active.is_(True)
                )
            ).scalar_one_or_none()
            if row is None:
                return 0, PipelineSettings()
            return row.version, PipelineSettings(**row.settings)
    finally:
        engine.dispose()


def get_active_version_sync() -> int:
    """Return the active settings version for worker code (sync). 0 if none saved."""
    return get_active_snapshot_sync()[0]
