"""Pipeline Worker — Cloud Run Service with per-stage Cloud Tasks endpoints."""
import logging

import google.auth.transport.requests
import google.oauth2.id_token
from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel

from src.workers.pipeline import run_stage, get_active_stages
from src.workers.pipeline_control import PipelineHalted, StageBusy

logger = logging.getLogger(__name__)

worker_app = FastAPI(title="CXSAMAA Pipeline Worker")

# Known stage paths (single source of truth lives in src.workers.pipeline).
# Indices are resolved per run from get_active_stages(), never from this map.
from src.workers.pipeline import STAGE_PATH_TO_INDEX  # noqa: E402


class PipelineTask(BaseModel):
    recording_id: str
    pipeline_version: str = "v1"
    stage_index: int = 0
    stage_name: str | None = None
    force_rerun: bool = False


def _verify_cloud_tasks_oidc(request: Request) -> None:
    """Verify the Google-signed OIDC token that Cloud Tasks attaches.

    The token audience must equal this worker's URL (``settings.worker_url``).
    Raises HTTPException 401 if the token is missing or invalid.
    """
    from src.config import settings

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    token = auth_header.removeprefix("Bearer ")
    audience = settings.worker_url
    if not audience:
        raise HTTPException(status_code=500, detail="WORKER_URL is not configured")
    try:
        google.oauth2.id_token.verify_oauth2_token(
            token,
            google.auth.transport.requests.Request(),
            audience=audience,
        )
    except Exception as e:
        logger.warning("OIDC token verification failed: %s", e)
        raise HTTPException(status_code=401, detail="Invalid OIDC token") from e


@worker_app.get("/health")
def health():
    """Required for Cloud Run startup probes."""
    return {"status": "ok"}


@worker_app.post("/stage/preprocess")
@worker_app.post("/stage/stt")
@worker_app.post("/stage/diarization")
@worker_app.post("/stage/turns")
@worker_app.post("/stage/roles")
@worker_app.post("/stage/segmentation")
@worker_app.post("/stage/extract-audio")
@worker_app.post("/stage/analyze")
@worker_app.post("/stage/scoring")
def process_stage(task: PipelineTask, request: Request):
    """Execute a single pipeline stage dispatched by Cloud Tasks.

    Returns 200 on success, halt, or idempotency skip — all cases where
    Cloud Tasks must NOT retry. Raises 500 only for transient failures
    where a retry is appropriate.
    """
    _verify_cloud_tasks_oidc(request)

    actual_path = request.url.path
    expected_name = actual_path.rsplit("/", 1)[-1]
    if task.stage_name is not None and task.stage_name != expected_name:
        raise HTTPException(
            status_code=400,
            detail=f"stage_name '{task.stage_name}' does not match path '{actual_path}'",
        )

    from src.config import settings as _settings

    if _settings.orchestrator == "langgraph":
        # Name-based dispatch: the graph order, not the legacy index, decides.
        from src.workers.pipeline import run_stage_by_name

        try:
            run_stage_by_name(task.recording_id, task.pipeline_version, expected_name, task.force_rerun)
        except PipelineHalted as e:
            return {"status": "halted", "recording_id": task.recording_id, "stage": actual_path, "reason": str(e)}
        except Exception as e:
            logger.error("[%s] Stage %s failed: %s", task.recording_id, actual_path, e, exc_info=True)
            raise HTTPException(status_code=500, detail=f"Stage '{actual_path}' failed: {e}") from e
        return {"status": "completed", "recording_id": task.recording_id, "stage": actual_path}

    # Legacy: the stage *name* in the URL is authoritative. Its index is looked
    # up in this run's active stage list (pinned settings decide whether
    # diarization runs), so enqueue and worker can never disagree. The body's
    # stage_index used to be checked against a static map shifted by an env
    # flag, which rejected or mis-ran stages after STT whenever the env flag and
    # the admin setting differed.
    if actual_path not in STAGE_PATH_TO_INDEX:
        raise HTTPException(status_code=404, detail=f"Unknown stage path: {actual_path}")
    active_names = [path.rsplit("/", 1)[-1] for path, _, _ in get_active_stages(task.recording_id)]
    if expected_name not in active_names:
        logger.warning(
            "[%s] Stage %s is not active for this run — dropping task",
            task.recording_id, expected_name,
        )
        return {"status": "skipped", "recording_id": task.recording_id, "stage": actual_path}
    resolved_index = active_names.index(expected_name)
    if task.stage_index != resolved_index:
        logger.info(
            "[%s] Body stage_index %d differs from resolved %d for %s; using resolved",
            task.recording_id, task.stage_index, resolved_index, expected_name,
        )
    task.stage_index = resolved_index

    logger.info(
        "[%s] Processing stage %s (index %d, pipeline %s)",
        task.recording_id, actual_path, task.stage_index, task.pipeline_version,
    )

    try:
        run_stage(
            task.recording_id,
            task.pipeline_version,
            task.stage_index,
            task.force_rerun,
        )
    except StageBusy as e:
        # Retryable: 409 makes Cloud Tasks retry with backoff. If the holder is
        # alive the retries are no-ops; if it died, a retry takes over once
        # its claim lease expires.
        raise HTTPException(status_code=409, detail=str(e)) from e
    except PipelineHalted as e:
        # Halt = validation failure, do not retry. Return 200 so Cloud Tasks
        # drops this task. The recording is already marked FAILED by fail_and_halt().
        logger.warning(
            "[%s] Pipeline halted at %s: %s — returning 200 to suppress retry",
            task.recording_id, actual_path, e,
        )
        return {
            "status": "halted",
            "recording_id": task.recording_id,
            "stage": actual_path,
            "reason": str(e),
        }
    except Exception as e:
        # Transient failure — log with full context and let Cloud Tasks retry (500)
        logger.error(
            "[%s] Stage %s failed unexpectedly: %s",
            task.recording_id, actual_path, e, exc_info=True,
        )
        raise HTTPException(
            status_code=500,
            detail=f"Stage '{actual_path}' failed: {e}",
        ) from e

    return {
        "status": "completed",
        "recording_id": task.recording_id,
        "stage": actual_path,
    }