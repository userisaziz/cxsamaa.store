"""Stage runner backed by LangGraph (decision D19).

Used by ``workers.pipeline.run_stage`` when ``settings.orchestrator`` is
``"langgraph"``. The legacy chain stays the default until this path has run
in production.

Each call runs exactly one node. The graph's checkpoint decides which node
that is. A call for a stage the graph has already passed raises
``StaleStageError``, and the caller drops it without retrying.
"""

from __future__ import annotations

import logging
from typing import Callable, Sequence

from src.ai.llm_context import with_run_context
from src.config import settings
from src.orchestration.graph import (
    CONTROL_RUN,
    StageHooks,
    StageSpec,
    StaleStageError,
    build_pipeline_graph,
    get_control,
    run_one_stage,
)
from src.services.pipeline_progress import (
    log_pipeline_complete,
    log_stage_complete,
    log_stage_start,
)
from src.services.pipeline_settings import get_pinned_version_sync
from src.services.pipeline_state import mark_stage_complete_sync

logger = logging.getLogger(__name__)

StageTuple = tuple  # (endpoint_path, func, status_label), as in pipeline.STAGES
FailHandler = Callable[[str, str, str, Exception, int], None]
EnqueueNext = Callable[[str, str, str], None]

_process_graph = None


def stage_name_from_path(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def _get_process_graph(active_stages: Sequence[StageTuple], on_fail: FailHandler):
    """Build the graph once per process: one Postgres connection, setup() once."""
    global _process_graph
    if _process_graph is None:
        from src.orchestration.checkpointer import make_postgres_checkpointer

        _process_graph = build_stage_graph(
            active_stages,
            on_fail,
            make_postgres_checkpointer(settings.database_url_sync),
        )
    return _process_graph


def build_stage_graph(
    active_stages: Sequence[StageTuple],
    on_fail: FailHandler,
    checkpointer,
):
    """Wire stage tuples to the graph and the existing progress and state helpers."""
    total = len(active_stages)
    specs = [
        StageSpec(name=stage_name_from_path(path), func=with_run_context(func), status_label=label)
        for path, func, label in active_stages
    ]
    index = {spec.name: i for i, spec in enumerate(specs)}
    by_name = {spec.name: spec for spec in specs}
    path_by_name = {stage_name_from_path(path): path for path, _, _ in active_stages}

    from src.workers.pipeline_control import _update_status

    def on_start(recording_id: str, stage: str) -> None:
        log_stage_start(recording_id, stage, total, index[stage])

    def on_complete(recording_id: str, stage: str) -> None:
        _update_status(recording_id, by_name[stage].status_label)
        log_stage_complete(recording_id, stage, total, index[stage])
        mark_stage_complete_sync(recording_id, stage)

    def on_fail_hook(recording_id: str, stage: str, err: Exception) -> None:
        on_fail(recording_id, stage, path_by_name[stage], err, index[stage])

    hooks = StageHooks(on_start=on_start, on_complete=on_complete, on_fail=on_fail_hook)
    return build_pipeline_graph(specs, hooks, checkpointer)


def run_stage_langgraph(
    recording_id: str,
    pipeline_version: str,
    stage_index: int,
    force_rerun: bool,
    *,
    active_stages: Sequence[StageTuple],
    on_fail: FailHandler,
    enqueue_next: EnqueueNext,
    graph=None,
) -> None:
    """Run the node for ``stage_index`` and enqueue whatever comes next.

    ``graph`` is injectable for tests. Production leaves it ``None``.
    """
    names = [stage_name_from_path(path) for path, _, _ in active_stages]
    if not 0 <= stage_index < len(names):
        raise ValueError(
            f"stage_index {stage_index} out of range for {len(names)} stages"
        )
    expected = names[stage_index]

    if graph is None:
        graph = _get_process_graph(active_stages, on_fail)

    try:
        if force_rerun:
            # Explicit restart from this stage. Snapshot the current version.
            nxt = run_one_stage(
                graph,
                recording_id,
                names,
                start_stage=expected,
                expected_stage=expected,
                settings_version=get_pinned_version_sync(recording_id),
            )
        elif stage_index == 0:
            # Fresh start, or a duplicate of the first task. With a checkpoint
            # this resumes (and drops stale duplicates). Without one it starts
            # the run and snapshots the active settings version.
            nxt = run_one_stage(
                graph,
                recording_id,
                names,
                expected_stage=expected,
                settings_version=get_pinned_version_sync(recording_id),
            )
        else:
            nxt = run_one_stage(graph, recording_id, names, expected_stage=expected)
    except StaleStageError as exc:
        logger.warning("[%s] Dropping duplicate task: %s", recording_id, exc)
        return

    if nxt is not None:
        enqueue_next(recording_id, pipeline_version, nxt)
    elif get_control(graph, recording_id) == CONTROL_RUN:
        log_pipeline_complete(recording_id, len(names))
        logger.info("[%s] Pipeline completed (langgraph)", recording_id)
    else:
        logger.info("[%s] Pipeline paused or cancelled (langgraph)", recording_id)
