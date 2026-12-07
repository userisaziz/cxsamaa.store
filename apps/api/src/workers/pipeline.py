"""Pipeline orchestration — Dual-mode (Celery for Dev, Cloud Tasks for Prod).

Development: Uses Celery + Redis for process isolation and retry logic.
Production: Uses Cloud Tasks for serverless orchestration.

This ensures dev/prod parity and prevents threading-related bugs.
"""
import json
import logging
import os

from src.config import settings
from src.services.pipeline_progress import (
    log_stage_start,
    log_stage_complete,
    log_stage_error,
    log_pipeline_complete,
    log_pipeline_halted,
)
from src.workers.pipeline_control import PipelineHalted
from src.workers.preprocessing import (
    preprocess_audio,
    _update_recording_status_sync,
    _get_recording_sync,
)
from src.workers.transcription import dispatch_transcription
from src.workers.diarization import dispatch_diarization
from src.workers.turn_builder import build_conversation_turns
from src.workers.role_classification import classify_speaker_roles
from src.workers.segmentation import segment_conversations
from src.workers.audio_stitcher import extract_conversation_audio
from src.workers.analysis import analyze_conversations
from src.workers.scoring import score_salesperson

logger = logging.getLogger(__name__)

def enqueue_next_stage_celery(*args, **kwargs) -> None:
    """Dev-mode dispatch via Celery. Imported lazily: pipeline_worker imports
    this module, and production (Cloud Tasks) never needs Celery here."""
    from src.workers import pipeline_worker

    pipeline_worker.enqueue_next_stage_celery(*args, **kwargs)

# Ordered stage definitions: (endpoint_path, function, status_label)
# Status labels must match RecordingStatus enum in src/models/recording.py
# Note: Diarization stage is conditionally included based on settings.enable_diarization
STAGES = [
    ("/stage/preprocess", preprocess_audio, "TRANSCRIBING"),
    ("/stage/stt", dispatch_transcription, "DIARIZING"),
    ("/stage/diarization", dispatch_diarization, "RECONCILING"),  # Optional: skipped if enable_diarization=False
    ("/stage/turns", build_conversation_turns, "RECONCILING"),  # Next status after turns
    ("/stage/roles", classify_speaker_roles, "SEGMENTING"),
    ("/stage/segmentation", segment_conversations, "SEGMENTING"),  # Stays SEGMENTING until extraction
    ("/stage/extract-audio", extract_conversation_audio, "STITCHING"),
    ("/stage/analyze", analyze_conversations, "ANALYZING"),
    ("/stage/scoring", score_salesperson, "SCORING"),
]

# O(1) stage path lookup optimization
STAGE_PATH_TO_INDEX = {path: i for i, (path, _, _) in enumerate(STAGES)}


def get_active_stages(recording_id: str | None = None) -> list[tuple]:
    """Get pipeline stages, optionally excluding diarization.

    The diarization stage runs when the run's settings choose a diarization
    provider other than "none". Pass ``recording_id`` to use the settings pinned
    to that run; without it the active settings are used.
    """
    from src.services.pipeline_settings import diarization_enabled_sync

    if diarization_enabled_sync(recording_id):
        return STAGES
    
    # Skip diarization stage (index 2)
    return [stage for i, stage in enumerate(STAGES) if i != 2]


def langgraph_stages() -> list[tuple]:
    """Stage tuples in the LangGraph order (decision D24)."""
    from src.orchestration.stages import GRAPH_ORDER

    by_name = {path.rsplit("/", 1)[-1]: (path, func, label) for path, func, label in get_active_stages()}
    return [by_name[name] for name in GRAPH_ORDER if name in by_name]


def run_stage_by_name(recording_id: str, pipeline_version: str, stage_name: str, force_rerun: bool = False) -> None:
    """LangGraph worker entry point: run a stage by name, not by index."""
    from src.workers.langgraph_runner import run_stage_langgraph

    names = [path.rsplit("/", 1)[-1] for path, _, _ in langgraph_stages()]
    if stage_name not in names:
        raise ValueError(f"Unknown stage '{stage_name}' for this configuration")
    if stage_name == names[0]:
        from src.services.pipeline_settings import pin_settings_version_sync

        pin_settings_version_sync(recording_id, repin=force_rerun)
    run_stage_langgraph(
        recording_id,
        pipeline_version,
        names.index(stage_name),
        force_rerun,
        active_stages=langgraph_stages(),
        on_fail=_handle_stage_failure,
        enqueue_next=enqueue_stage_by_name,
    )


def enqueue_stage_by_name(recording_id: str, pipeline_version: str, stage_name: str, force_rerun: bool = False) -> None:
    """Queue a stage by name. Dev uses the graph index, prod uses the path."""
    stages = langgraph_stages()
    names = [path.rsplit("/", 1)[-1] for path, _, _ in stages]
    index = names.index(stage_name)
    if settings.app_env == "development":
        enqueue_next_stage_celery(recording_id, pipeline_version, index, force_rerun)
    else:
        enqueue_next_stage_cloud_tasks(recording_id, pipeline_version, stages[index][0], force_rerun=force_rerun)


def run_stage(recording_id: str, pipeline_version: str, stage_index: int, force_rerun: bool = False) -> None:
    """Execute a single pipeline stage and enqueue the next one.

    Each stage:
    1. Checks if already completed (idempotency)
    2. Checks if already running (prevent duplicate tasks)
    3. Runs its processing function
    4. Updates recording status in DB
    5. Enqueues the next stage via Cloud Tasks
    6. If last stage, marks recording COMPLETED
    """
    if stage_index == 0:
        # A new run (or a forced restart) pins the active settings version.
        from src.services.pipeline_settings import pin_settings_version_sync

        pin_settings_version_sync(recording_id, repin=force_rerun)

    if settings.orchestrator == "langgraph":
        from src.workers.langgraph_runner import run_stage_langgraph

        return run_stage_langgraph(
            recording_id,
            pipeline_version,
            stage_index,
            force_rerun,
            active_stages=langgraph_stages(),
            on_fail=_handle_stage_failure,
            enqueue_next=enqueue_stage_by_name,
        )

    active_stages = get_active_stages(recording_id)
    
    if stage_index >= len(active_stages):
        log_pipeline_complete(recording_id, len(active_stages))
        logger.info("[%s] Pipeline completed", recording_id)
        return

    path, func, status_label = active_stages[stage_index]
    stage_name = path.split("/")[-1]  # "preprocess", "stt", etc.
    
    # Idempotency check: skip if stage already completed (unless force_rerun)
    if not force_rerun:
        from src.services.pipeline_state import is_stage_completed_sync
        if is_stage_completed_sync(recording_id, stage_name):
            logger.info(
                "[%s] Skipping stage %d/%d: %s (already completed)",
                recording_id, stage_index + 1, len(active_stages), stage_name,
            )
            # Still enqueue next stage
            if stage_index + 1 < len(active_stages):
                next_index = stage_index + 1
                next_path = active_stages[next_index][0]
                
                if settings.app_env == "development":
                    enqueue_next_stage_celery(recording_id, pipeline_version, next_index)
                else:
                    enqueue_next_stage_cloud_tasks(recording_id, pipeline_version, next_path)
                    logger.info("[%s] Enqueued next stage (skipped): %s", recording_id, next_path)
            else:
                log_pipeline_complete(recording_id, len(active_stages))
                logger.info("[%s] Pipeline completed", recording_id)
            return
    
    # Duplicate task prevention: Cloud Tasks / Celery may deliver a stage twice.
    # Claim the stage atomically; a second delivery while the first is still
    # running (unexpired lease) is dropped. This replaced a comparison of the
    # recording status against a stage label, which both skipped real work
    # (labels shared by adjacent stages) and let real duplicates through.
    import uuid as _uuid

    from src.services.pipeline_state import StageHeartbeat, claim_stage_sync, release_stage_sync
    from src.workers.pipeline_control import StageBusy

    claim_token = _uuid.uuid4().hex
    if not claim_stage_sync(recording_id, stage_name, token=claim_token):
        logger.warning(
            "[%s] Stage %d/%d: %s already in progress — asking for a retry later",
            recording_id, stage_index + 1, len(active_stages), stage_name,
        )
        raise StageBusy(f"Stage '{stage_name}' is already running for {recording_id}")

    # Log stage start with progress tracking (updates status to TRANSCRIBING etc.)
    log_stage_start(recording_id, stage_name, len(active_stages), stage_index)
    
    logger.info(
        "[%s] Running stage %d/%d: %s",
        recording_id, stage_index + 1, len(active_stages), path,
    )

    # Started immediately before the try so the finally always stops it. (If
    # anything above raised, the un-renewed claim simply expires.)
    heartbeat = StageHeartbeat(recording_id, stage_name, claim_token)
    heartbeat.__enter__()
    try:
        from src.ai.llm_context import with_run_context

        with_run_context(func)(recording_id)
        _update_status(recording_id, status_label)
        log_stage_complete(recording_id, stage_name, len(active_stages), stage_index)
        # Speech models are the largest memory users and later stages do not need
        # them, so release them as soon as transcription is done.
        if stage_name == "stt":
            _release_models_safely()

        # Handle next stage enqueue
        if stage_index + 1 < len(active_stages):
            enqueue_next_stage_dev_or_prod(recording_id, pipeline_version, stage_index + 1)
        else:
            log_pipeline_complete(recording_id, len(active_stages))
            _release_models_safely()
            logger.info("[%s] Pipeline completed", recording_id)

    except (PipelineHalted, Exception) as e:
        _handle_stage_failure(recording_id, stage_name, path, e, stage_index)
        raise
    finally:
        heartbeat.__exit__(None, None, None)
        try:
            release_stage_sync(recording_id, stage_name, token=claim_token)
        except Exception:  # never mask the stage's own outcome
            logger.exception("[%s] Could not release claim on %s", recording_id, stage_name)


def _release_models_safely() -> None:
    """Free cached speech models. A failure here must never fail the run."""
    try:
        from src.ai.model_cache import release_models

        release_models()
    except Exception:  # memory release is best effort
        logger.warning("Could not release cached models", exc_info=True)


def _handle_stage_failure(recording_id: str, stage_name: str, path: str, error: Exception, stage_index: int) -> None:
    """Unified error handling for all stage failures."""
    error_msg = str(error)
    logger.error("[%s] Stage %s failed: %s", recording_id, path, error_msg, exc_info=True)
    
    _update_status(recording_id, "FAILED", error_msg)
    log_stage_error(recording_id, stage_name, error_msg, len(STAGES), stage_index)
    
    # Mark stage failed in pipeline_state
    from src.services.pipeline_state import mark_stage_failed_sync
    mark_stage_failed_sync(recording_id, stage_name, error_msg)
    
    # Check retry limit
    from src.services.pipeline_state import get_state_sync
    MAX_RETRIES = 3
    state = get_state_sync(recording_id)
    retry_count = state.get("retry_count", {}).get(stage_name, 0)
    
    # Log pipeline halt with retry information
    log_pipeline_halted(recording_id, stage_name, error_msg, retry_count, MAX_RETRIES)
    
    if retry_count >= MAX_RETRIES:
        logger.error(
            "[%s] Stage %s exceeded retry limit (%d/%d). Halting pipeline.",
            recording_id, stage_name, retry_count, MAX_RETRIES,
        )
        _update_status(
            recording_id,
            "FAILED",
            f"Stage '{stage_name}' failed {retry_count} times. Manual intervention required.",
        )


def _update_status(recording_id: str, status: str, reason: str = None) -> None:
    """Update DB status so the dashboard shows real-time progress."""
    _update_recording_status_sync(recording_id, status, reason)


# ---------------------------------------------------------------------------
# Cloud Tasks queue management (Production only)
# ---------------------------------------------------------------------------

def _enqueue_cloud_task(
    recording_id: str,
    pipeline_version: str,
    stage_path: str,
    stage_index: int,
    dispatch_deadline: int = 550,  # 550s = 9 min 10s (buffer vs Cloud Run's 600s)
    force_rerun: bool = False,
) -> None:
    """Enqueue a single stage as a Cloud Task."""
    from google.cloud import tasks_v2
    
    client = tasks_v2.CloudTasksClient()
    parent = client.queue_path(
        settings.gcp_project,
        settings.gcp_region,
        "cxsamaa-pipeline",
    )

    task = {
        "http_request": {
            "http_method": tasks_v2.HttpMethod.POST,
            "url": f"{settings.worker_url}{stage_path}",
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({
                "recording_id": recording_id,
                "pipeline_version": pipeline_version,
                "stage_path": stage_path,
                "stage_name": stage_path.rsplit("/", 1)[-1],
                "stage_index": stage_index,
                "force_rerun": force_rerun,
            }).encode(),
            "oidc_token": {
                "service_account_email": settings.gcp_worker_sa_email,
            },
        },
        "dispatch_deadline": {"seconds": dispatch_deadline},
        "retry_config": {
            # 5 attempts (10+20+40+80 s of backoff) outlast one stage-claim
            # lease, so a delivery whose worker died is taken over by a retry.
            "max_attempts": 5,
            "min_backoff": {"seconds": 10},
            "max_backoff": {"seconds": 300},
        },
    }

    client.create_task(parent=parent, task=task)
    logger.info(
        "Enqueued Cloud Task stage %s (index %d) for recording %s",
        stage_path, stage_index, recording_id,
    )


def enqueue_first_stage(
    recording_id: str, pipeline_version: str = "v1", force_rerun: bool = False
) -> None:
    """Kick off the pipeline from the FastAPI upload endpoint.

    ``force_rerun`` makes the run pick up the active settings again instead of
    keeping the version pinned by an earlier run.
    """
    if settings.app_env == "development":
        from src.workers.pipeline_worker import execute_stage
        execute_stage.delay(recording_id, pipeline_version, 0, force_rerun)
        logger.info("[%s] Enqueued first stage via Celery", recording_id)
    else:
        enqueue_next_stage_cloud_tasks(recording_id, pipeline_version, "/stage/preprocess")
        logger.info("[%s] Enqueued first stage via Cloud Tasks", recording_id)


def enqueue_next_stage_cloud_tasks(
    recording_id: str,
    pipeline_version: str,
    stage_path: str,
    force_rerun: bool = False,
) -> None:
    """Called at the end of each stage to trigger the next one via Cloud Tasks.

    The index sent is the stage's position in this run's *active* stage list
    (the same list the worker resolves against), not the full STAGES map.
    """
    active_paths = [path for path, _, _ in get_active_stages(recording_id)]
    if stage_path not in active_paths:
        logger.error("Stage path %s is not active for %s", stage_path, recording_id)
        return
    _enqueue_cloud_task(
        recording_id,
        pipeline_version,
        stage_path,
        active_paths.index(stage_path),
        force_rerun=force_rerun,
    )


def enqueue_next_stage_dev_or_prod(
    recording_id: str,
    pipeline_version: str,
    next_index: int,
    force_rerun: bool = False,
) -> None:
    """Handle next stage enqueue for both dev and prod environments."""
    active_stages = get_active_stages(recording_id)
    
    if settings.app_env == "development":
        enqueue_next_stage_celery(recording_id, pipeline_version, next_index, force_rerun)
    else:
        next_path = active_stages[next_index][0]
        enqueue_next_stage_cloud_tasks(
            recording_id, pipeline_version, next_path, force_rerun=force_rerun
        )
        logger.info("[%s] Enqueued next stage via Cloud Tasks: %s", recording_id, next_path)
