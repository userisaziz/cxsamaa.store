"""Pipeline state management service.

Provides centralized functions for managing pipeline state transitions
with idempotency checks for granular stage tracking and recovery.
"""
import logging
from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from src.models.recording import Recording

logger = logging.getLogger(__name__)

# Ordered list of all pipeline stages
STAGE_ORDER = [
    "preprocess",
    "stt",
    "diarization",
    "turns",
    "roles",
    "segmentation",
    "extract-audio",  # must match the worker path /stage/extract-audio
    "analyze",
    "scoring",
]


def create_initial_state(current_stage: str = "UPLOADED") -> dict:
    """Create a default pipeline state object."""
    return {
        "current_stage": current_stage,
        "completed_stages": [],
        "failed_stage": None,
        "error_message": None,
        "last_updated_by": "system",
        "retry_count": {},
        "stage_timestamps": {},
    }


async def get_state(db: AsyncSession, recording_id: str) -> dict:
    """Get the current pipeline state for a recording."""
    stmt = select(Recording).where(Recording.id == recording_id)
    result = await db.execute(stmt)
    recording = result.scalar_one_or_none()
    
    if not recording:
        raise ValueError(f"Recording {recording_id} not found")
    
    return recording.get_pipeline_state()


async def update_state(db: AsyncSession, recording_id: str, updates: dict, updated_by: str = "system") -> dict:
    """Update pipeline state with merged updates."""
    stmt = select(Recording).where(Recording.id == recording_id)
    result = await db.execute(stmt)
    recording = result.scalar_one_or_none()
    
    if not recording:
        raise ValueError(f"Recording {recording_id} not found")
    
    updates["last_updated_by"] = updated_by
    recording.update_pipeline_state(updates)
    await db.flush()
    await db.refresh(recording)
    
    return recording.get_pipeline_state()


async def mark_stage_complete(db: AsyncSession, recording_id: str, stage_name: str, updated_by: str = "system") -> dict:
    """Mark a pipeline stage as completed."""
    stmt = select(Recording).where(Recording.id == recording_id)
    result = await db.execute(stmt)
    recording = result.scalar_one_or_none()
    
    if not recording:
        raise ValueError(f"Recording {recording_id} not found")
    
    recording.mark_stage_complete(stage_name)
    recording.pipeline_state["last_updated_by"] = updated_by
    flag_modified(recording, "pipeline_state")
    await db.flush()
    await db.refresh(recording)
    
    logger.info("[%s] Marked stage '%s' as completed", recording_id, stage_name)
    return recording.get_pipeline_state()


async def mark_stage_failed(db: AsyncSession, recording_id: str, stage_name: str, error: str, updated_by: str = "system") -> dict:
    """Mark a pipeline stage as failed."""
    stmt = select(Recording).where(Recording.id == recording_id)
    result = await db.execute(stmt)
    recording = result.scalar_one_or_none()
    
    if not recording:
        raise ValueError(f"Recording {recording_id} not found")
    
    recording.mark_stage_failed(stage_name, error)
    recording.pipeline_state["last_updated_by"] = updated_by
    flag_modified(recording, "pipeline_state")
    
    # Increment retry count for this stage
    retry_count = recording.pipeline_state.get("retry_count", {})
    retry_count[stage_name] = retry_count.get(stage_name, 0) + 1
    recording.pipeline_state["retry_count"] = retry_count
    flag_modified(recording, "pipeline_state")
    
    await db.flush()
    await db.refresh(recording)
    
    logger.error("[%s] Stage '%s' failed: %s", recording_id, stage_name, error)
    return recording.get_pipeline_state()


async def can_skip_stage(db: AsyncSession, stage_name: str, recording_id: str) -> bool:
    """Check if a stage can be skipped (already completed)."""
    stmt = select(Recording).where(Recording.id == recording_id)
    result = await db.execute(stmt)
    recording = result.scalar_one_or_none()
    
    if not recording:
        raise ValueError(f"Recording {recording_id} not found")
    
    return recording.is_stage_completed(stage_name)


async def reset_stage_and_downstream(db: AsyncSession, recording_id: str, from_stage: str, updated_by: str = "system") -> dict:
    """Reset a stage and all downstream stages from completed_stages.
    
    Used when restarting from a specific stage - clears that stage
    and all subsequent stages so they will be re-executed.
    """
    stmt = select(Recording).where(Recording.id == recording_id)
    result = await db.execute(stmt)
    recording = result.scalar_one_or_none()
    
    if not recording:
        raise ValueError(f"Recording {recording_id} not found")
    
    if from_stage not in STAGE_ORDER:
        raise ValueError(f"Invalid stage '{from_stage}'. Must be one of {STAGE_ORDER}")
    
    state = recording.get_pipeline_state()
    completed = state.get("completed_stages", [])
    
    # Find the index of the stage to reset from
    from_index = STAGE_ORDER.index(from_stage)
    
    # Keep only stages before the reset point
    stages_to_keep = STAGE_ORDER[:from_index]
    new_completed = [s for s in completed if s in stages_to_keep]
    
    # Remove timestamps for reset stages
    timestamps = state.get("stage_timestamps", {})
    for stage in STAGE_ORDER[from_index:]:
        timestamps.pop(stage, None)
    
    # Update state
    state["completed_stages"] = new_completed
    state["stage_timestamps"] = timestamps
    state["current_stage"] = from_stage
    state["failed_stage"] = None
    state["error_message"] = None
    state["last_updated_by"] = updated_by
    
    recording.pipeline_state = state
    await db.flush()
    await db.refresh(recording)
    
    logger.info(
        "[%s] Reset stage '%s' and all downstream stages. Remaining completed: %s",
        recording_id,
        from_stage,
        new_completed,
    )
    
    return recording.get_pipeline_state()


# ---------------------------------------------------------------------------
# Synchronous versions for use in workers (which use sync DB connections)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _sync_session_factory():
    """One engine and connection pool per process (was one per call, never disposed)."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from src.config import settings

    engine = create_engine(settings.database_url_sync, pool_pre_ping=True)
    return sessionmaker(bind=engine)


def _sync_session() -> Session:
    return _sync_session_factory()()


# A stage claim is a short lease renewed by a heartbeat while the stage runs
# (StageHeartbeat). If the worker is killed (OOM, preemption) the heartbeat
# stops and the claim expires within one lease, so Cloud Tasks' retries can
# take the stage over instead of being dropped as duplicates forever.
STAGE_CLAIM_LEASE_SECONDS = 120


def claim_stage_sync(
    recording_id: str,
    stage_name: str,
    token: str = "",
    lease_seconds: int = STAGE_CLAIM_LEASE_SECONDS,
) -> bool:
    """Atomically claim ``stage_name`` for this delivery.

    Returns False when another delivery of the same stage holds an unexpired
    claim (a duplicate task), True otherwise. The recording row is locked
    (SELECT ... FOR UPDATE) so two concurrent deliveries cannot both win.
    """
    now = datetime.now(timezone.utc)
    with _sync_session() as session:
        recording = (
            session.query(Recording)
            .filter(Recording.id == recording_id)
            .with_for_update()
            .first()
        )
        if not recording:
            raise ValueError(f"Recording {recording_id} not found")
        state = dict(recording.get_pipeline_state())
        running = state.get("running_stage") or {}
        if running.get("name") == stage_name and _claim_alive(running, now, lease_seconds):
            session.rollback()
            return False
        state["running_stage"] = {
            "name": stage_name,
            "token": token,
            "claimed_at": now.isoformat(),
        }
        recording.pipeline_state = state
        flag_modified(recording, "pipeline_state")
        session.commit()
        return True


def _claim_alive(running: dict, now: datetime, lease_seconds: int) -> bool:
    try:
        claimed = datetime.fromisoformat(running["claimed_at"])
    except (KeyError, TypeError, ValueError):
        return False
    return (now - claimed).total_seconds() < lease_seconds


def renew_stage_claim_sync(recording_id: str, stage_name: str, token: str) -> bool:
    """Extend our claim. Returns False if it was lost (expired and taken over)."""
    with _sync_session() as session:
        recording = (
            session.query(Recording)
            .filter(Recording.id == recording_id)
            .with_for_update()
            .first()
        )
        if not recording:
            return False
        state = dict(recording.get_pipeline_state())
        running = state.get("running_stage") or {}
        if running.get("name") != stage_name or running.get("token") != token:
            session.rollback()
            return False
        running = {**running, "claimed_at": datetime.now(timezone.utc).isoformat()}
        state["running_stage"] = running
        recording.pipeline_state = state
        flag_modified(recording, "pipeline_state")
        session.commit()
        return True


class StageHeartbeat:
    """Renews a stage claim every ``lease/3`` seconds on a daemon thread."""

    def __init__(self, recording_id: str, stage_name: str, token: str,
                 lease_seconds: int = STAGE_CLAIM_LEASE_SECONDS):
        import threading

        self._args = (recording_id, stage_name, token)
        self._interval = max(1.0, lease_seconds / 3)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"claim-{stage_name}")

    def _run(self) -> None:
        while not self._stop.wait(self._interval):
            try:
                if not renew_stage_claim_sync(*self._args):
                    logger.warning("[%s] Lost claim on stage %s", self._args[0], self._args[1])
                    return
            except Exception:
                logger.exception("[%s] Claim heartbeat failed", self._args[0])

    def __enter__(self) -> "StageHeartbeat":
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._thread.join(timeout=5)


def release_stage_sync(recording_id: str, stage_name: str, token: str = "") -> None:
    """Drop the claim taken by :func:`claim_stage_sync` (on success or failure)."""
    with _sync_session() as session:
        recording = (
            session.query(Recording)
            .filter(Recording.id == recording_id)
            .with_for_update()
            .first()
        )
        if not recording:
            return
        state = dict(recording.get_pipeline_state())
        running = state.get("running_stage") or {}
        if running.get("name") == stage_name and (not token or running.get("token") == token):
            state["running_stage"] = None
            recording.pipeline_state = state
            flag_modified(recording, "pipeline_state")
        session.commit()

def get_state_sync(recording_id: str) -> dict:
    """Synchronous version of get_state for workers (no db param)."""
    with _sync_session() as session:
        recording = session.query(Recording).filter(Recording.id == recording_id).first()
        if not recording:
            raise ValueError(f"Recording {recording_id} not found")
        
        return recording.get_pipeline_state()


def get_state_sync_with_db(db: Session, recording_id: str) -> dict:
    """Synchronous version of get_state for workers (with db param)."""
    recording = db.query(Recording).filter(Recording.id == recording_id).first()
    if not recording:
        raise ValueError(f"Recording {recording_id} not found")
    
    return recording.get_pipeline_state()


def mark_stage_complete_sync(recording_id: str, stage_name: str, updated_by: str = "system") -> None:
    """Synchronous version of mark_stage_complete for workers."""
    with _sync_session() as session:
        recording = session.query(Recording).filter(Recording.id == recording_id).first()
        if not recording:
            raise ValueError(f"Recording {recording_id} not found")
        
        recording.mark_stage_complete(stage_name)
        recording.pipeline_state["last_updated_by"] = updated_by
        flag_modified(recording, "pipeline_state")
        session.commit()
        
        logger.info("[%s] Marked stage '%s' as completed (sync)", recording_id, stage_name)


def mark_stage_failed_sync(recording_id: str, stage_name: str, error: str, updated_by: str = "system") -> None:
    """Synchronous version of mark_stage_failed for workers."""
    with _sync_session() as session:
        recording = session.query(Recording).filter(Recording.id == recording_id).first()
        if not recording:
            raise ValueError(f"Recording {recording_id} not found")
        
        recording.mark_stage_failed(stage_name, error)
        recording.pipeline_state["last_updated_by"] = updated_by
        flag_modified(recording, "pipeline_state")
        
        # Increment retry count
        retry_count = recording.pipeline_state.get("retry_count", {})
        retry_count[stage_name] = retry_count.get(stage_name, 0) + 1
        recording.pipeline_state["retry_count"] = retry_count
        flag_modified(recording, "pipeline_state")
        
        session.commit()
        
        logger.error("[%s] Stage '%s' failed (sync): %s", recording_id, stage_name, error)


def is_stage_completed_sync(recording_id: str, stage_name: str) -> bool:
    """Synchronous version of can_skip_stage for workers."""
    with _sync_session() as session:
        recording = session.query(Recording).filter(Recording.id == recording_id).first()
        if not recording:
            raise ValueError(f"Recording {recording_id} not found")
        
        return recording.is_stage_completed(stage_name)


def get_recording_and_state_sync(recording_id: str) -> dict | None:
    """Get recording data and state in single optimized query.
    
    Consolidates multiple DB calls into one to reduce load.
    Returns dict with 'id', 'file_url', 'format', 'status', 'pipeline_state' keys.
    """
    with _sync_session() as session:
        recording = session.query(Recording).filter(Recording.id == recording_id).first()
        if not recording:
            return None
        
        return {
            "id": str(recording.id),
            "file_url": recording.file_url,
            "format": recording.format,
            "status": recording.status.value if recording.status else None,
            "pipeline_state": recording.get_pipeline_state()
        }
