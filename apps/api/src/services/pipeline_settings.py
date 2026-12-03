"""Read and write the versioned pipeline settings (decision D25).

Every save creates a new version and makes it the only active one. The old
row is kept, so a run can keep using the version it started with, and history
is never rewritten. Each save also writes an audit entry.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.pipeline_settings import AdminAuditLog, PipelineSettingsVersion
from src.models.recording import Recording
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


class SettingsError(Exception):
    """A change that is not allowed; the message says why."""


async def delete_version(
    db: AsyncSession, version: int, actor_id: uuid.UUID | None
) -> None:
    """Delete an inactive version that no recording ran with.

    The active version is never deleted. A version that a recording pinned is
    kept, because that run's settings must stay reproducible. The delete is
    audited.
    """
    row = (
        await db.execute(
            select(PipelineSettingsVersion).where(
                PipelineSettingsVersion.version == version
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise LookupError(f"Settings version {version} not found")
    if row.is_active:
        raise SettingsError(
            "The active version cannot be deleted. Save a newer version first."
        )
    used = (
        await db.execute(
            select(func.count())
            .select_from(Recording)
            .where(Recording.pipeline_state["settings_version"].astext == str(version))
        )
    ).scalar_one()
    if used:
        raise SettingsError(
            f"{used} recording(s) ran with version {version}. Keep its settings."
        )
    db.add(
        AdminAuditLog(
            id=uuid.uuid4(),
            actor_id=actor_id,
            action="delete",
            entity="pipeline_settings",
            entity_id=str(version),
            payload={"settings": row.settings},
        )
    )
    await db.delete(row)
    await db.flush()


# ---------------------------------------------------------------------------
# Sync access for worker code
#
# Settings rows never change after they are written, so a version's settings
# can be cached forever. One engine is shared per process.
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _sync_session_factory():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from src.config import settings as app_settings

    engine = create_engine(app_settings.database_url_sync, pool_pre_ping=True)
    return sessionmaker(bind=engine)


def get_active_snapshot_sync() -> tuple[int, PipelineSettings]:
    """Return ``(version, settings)`` of the active version. Defaults if none saved."""
    with _sync_session_factory()() as session:
        row = session.execute(
            select(PipelineSettingsVersion).where(
                PipelineSettingsVersion.is_active.is_(True)
            )
        ).scalar_one_or_none()
        if row is None:
            return 0, PipelineSettings()
        return row.version, PipelineSettings(**row.settings)


def get_active_version_sync() -> int:
    """Return the active settings version (sync). 0 if none saved."""
    return get_active_snapshot_sync()[0]


@lru_cache(maxsize=64)
def get_settings_by_version_sync(version: int) -> PipelineSettings:
    """Return the settings saved as ``version``. Cached: rows never change."""
    if version == 0:
        return PipelineSettings()
    with _sync_session_factory()() as session:
        row = session.execute(
            select(PipelineSettingsVersion).where(
                PipelineSettingsVersion.version == version
            )
        ).scalar_one_or_none()
    if row is None:
        raise LookupError(f"Pipeline settings version {version} does not exist")
    return PipelineSettings(**row.settings)


def pin_settings_version_sync(recording_id: str, repin: bool = False) -> int:
    """Record the settings version a recording runs with, and return it.

    The version is stored in ``recording.pipeline_state["settings_version"]``.
    It is written once, when the run starts, and kept for the run's life. Pass
    ``repin=True`` for a fresh run (a forced restart from the first stage).
    """
    from src.models.recording import Recording

    with _sync_session_factory()() as session:
        recording = session.get(Recording, recording_id)
        if recording is None:
            raise LookupError(f"Recording {recording_id} not found")
        state = dict(recording.pipeline_state or {})
        if not repin and "settings_version" in state:
            return int(state["settings_version"])
        version = get_active_version_sync()
        state["settings_version"] = version
        recording.pipeline_state = state
        session.commit()
        return version


def get_pinned_version_sync(recording_id: str) -> int:
    """Return the version pinned to a recording, pinning the active one if none."""
    return pin_settings_version_sync(recording_id, repin=False)


def diarization_enabled_sync(recording_id: str | None = None) -> bool:
    """Whether the diarization stage runs, from settings and not an environment flag.

    With a recording id this is the version pinned to that run; without one it is
    the active version. Diarization is on whenever its provider is not "none".
    """
    settings = (
        get_run_settings_sync(recording_id)
        if recording_id
        else get_active_snapshot_sync()[1]
    )
    return settings.diarization_provider != "none"


def get_run_settings_sync(recording_id: str) -> PipelineSettings:
    """Settings a recording's stages must use: the version pinned to its run."""
    return get_settings_by_version_sync(get_pinned_version_sync(recording_id))
