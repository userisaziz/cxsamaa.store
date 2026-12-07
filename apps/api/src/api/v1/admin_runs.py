"""Admin run control: list raw uploads, start runs, pause, resume, cancel, rerun.

Start uses the existing pipeline entry point. Pause, resume, cancel and
rerun-from need the LangGraph orchestrator (``orchestrator=langgraph``) and
return 409 otherwise.
"""

from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import require_operator_up
from src.config import settings
from src.database import get_db
from src.models.recording import Recording, RecordingStatus
from src.models.user import User
from src.orchestration.checkpointer import make_postgres_checkpointer
from src.services.pipeline_settings import diarization_enabled_sync
from src.orchestration.stages import graph_stage_names
from src.schemas.admin_runs import (
    RawObjectOut,
    RunStatusOut,
    SkippedRun,
    StartRunsIn,
    StartRunsOut,
)
from src.services.run_control import RunControlError, RunController, build_controller
from src.storage.local import get_storage

router = APIRouter(
    prefix="/admin/runs",
    tags=["Admin runs"],
    # Auth runs before any other dependency (e.g. the run controller).
    dependencies=[Depends(require_operator_up)],
)

PIPELINE_VERSION = "v1"


@lru_cache(maxsize=1)
def _process_controller() -> RunController:
    """One controller per process: one Postgres connection, setup() run once."""
    return build_controller(
        make_postgres_checkpointer(settings.database_url_sync),
        graph_stage_names(diarization_enabled_sync()),
    )


def get_run_controller() -> RunController:
    if settings.orchestrator != "langgraph":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Run control requires orchestrator=langgraph",
        )
    return _process_controller()


def _start_recording(recording_id: str) -> None:
    from src.workers.pipeline import enqueue_first_stage

    enqueue_first_stage(recording_id, PIPELINE_VERSION)


def _enqueue_stage(recording_id: str, stage_name: str, force_rerun: bool) -> None:
    """Queue a stage by name, in the LangGraph order."""
    from src.workers.pipeline import enqueue_stage_by_name

    enqueue_stage_by_name(recording_id, PIPELINE_VERSION, stage_name, force_rerun=force_rerun)


def _to_http(exc: RunControlError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


def _status_out(s) -> RunStatusOut:
    return RunStatusOut(
        recording_id=s.recording_id,
        control=s.control,
        next_stage=s.next_stage,
        completed_stages=list(s.completed_stages),
    )


@router.get("/raw-objects", response_model=list[RawObjectOut])
async def list_raw_objects(
    prefix: str = "raw/",
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    """List uploaded audio in storage and which recording, if any, uses each key."""
    storage = get_storage()
    objects = await run_in_threadpool(storage.list_objects_sync, prefix)
    keys = [o["key"] for o in objects]

    owner: dict[str, tuple[str, str | None]] = {}
    if keys:
        result = await db.execute(
            select(Recording.file_url, Recording.id, Recording.source_etag).where(
                Recording.file_url.in_(keys)
            )
        )
        owner = {
            file_url: (str(rec_id), source_etag)
            for file_url, rec_id, source_etag in result.all()
        }

    items: list[RawObjectOut] = []
    for o in objects:
        rec_id, rec_etag = owner.get(o["key"], (None, None))
        items.append(
            RawObjectOut(
                key=o["key"],
                etag=o["etag"],
                size=o["size"],
                last_modified=o["last_modified"],
                recording_id=rec_id,
                is_new=rec_id is None or rec_etag != o["etag"],
            )
        )
    return items


@router.post("", response_model=StartRunsOut)
async def start_runs(
    body: StartRunsIn,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    """Start processing for recordings. Recordings still uploading are skipped."""
    started = []
    skipped: list[SkippedRun] = []
    for rec_id in body.recording_ids:
        recording = (
            await db.execute(select(Recording).where(Recording.id == rec_id))
        ).scalar_one_or_none()
        if recording is None:
            skipped.append(SkippedRun(recording_id=rec_id, reason="not found"))
            continue
        if recording.status == RecordingStatus.PENDING_UPLOAD:
            skipped.append(
                SkippedRun(recording_id=rec_id, reason="upload not finished")
            )
            continue
        await run_in_threadpool(_start_recording, str(rec_id))
        started.append(rec_id)
    return StartRunsOut(started=started, skipped=skipped)


@router.post("/{recording_id}/pause", response_model=RunStatusOut)
def pause_run(
    recording_id: str,
    controller: RunController = Depends(get_run_controller),
    _user: User = Depends(require_operator_up),
):
    try:
        return _status_out(controller.pause(recording_id))
    except RunControlError as exc:
        raise _to_http(exc) from exc


@router.post("/{recording_id}/cancel", response_model=RunStatusOut)
def cancel_run(
    recording_id: str,
    controller: RunController = Depends(get_run_controller),
    _user: User = Depends(require_operator_up),
):
    try:
        return _status_out(controller.cancel(recording_id))
    except RunControlError as exc:
        raise _to_http(exc) from exc


@router.post("/{recording_id}/resume", response_model=RunStatusOut)
def resume_run(
    recording_id: str,
    controller: RunController = Depends(get_run_controller),
    _user: User = Depends(require_operator_up),
):
    """Clear the pause and enqueue the stage the run stopped at."""
    try:
        status_after = controller.resume(recording_id)
    except RunControlError as exc:
        raise _to_http(exc) from exc
    _enqueue_stage(recording_id, status_after.next_stage, False)
    return _status_out(status_after)


@router.post("/{recording_id}/rerun-from/{stage}", response_model=RunStatusOut)
def rerun_from_stage(
    recording_id: str,
    stage: str,
    controller: RunController = Depends(get_run_controller),
    _user: User = Depends(require_operator_up),
):
    """Restart the run from ``stage``. Stages before it keep their results."""
    try:
        controller.stage_index(stage)  # validates the name
        current = controller.status(recording_id)
    except RunControlError as exc:
        raise _to_http(exc) from exc
    _enqueue_stage(recording_id, stage, True)
    return _status_out(current)


@router.get("/{recording_id}", response_model=RunStatusOut)
def get_run(
    recording_id: str,
    controller: RunController = Depends(get_run_controller),
    _user: User = Depends(require_operator_up),
):
    try:
        return _status_out(controller.status(recording_id))
    except RunControlError as exc:
        raise _to_http(exc) from exc
