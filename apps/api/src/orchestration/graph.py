"""LangGraph pipeline graph for recording processing (decision D19).

The graph wraps the existing stage functions as nodes. Stage bodies are not
changed here. The graph adds:

- a Postgres (or in-memory, for tests) checkpointer, keyed by
  ``thread_id = recording_id``, so a crashed or restarted run resumes from the
  last completed node;
- a conditional entry edge, so a rerun can start from any stage;
- a control flag checked between nodes, so a run can be paused or cancelled.

Production dispatch keeps one Cloud Task per stage (see
``plan/03-v5-migration-plan.md``, Phase 1). Each task calls ``run_one_stage``,
which resumes the graph from its checkpoint, runs exactly one node (the graph
is compiled with ``interrupt_after`` on every node), and returns the next stage
name so the caller can enqueue it.

This module has no database or Celery imports. Persistence side effects
(status updates, ``pipeline_state`` writes) are injected through ``StageHooks``
so the graph can be tested without a database.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable, Optional, Sequence, TypedDict

from langgraph.graph import END, START, StateGraph

logger = logging.getLogger(__name__)

CONTROL_RUN = "run"
CONTROL_PAUSE = "pause"
CONTROL_CANCEL = "cancel"


class PipelineGraphState(TypedDict, total=False):
    recording_id: str
    start_stage: str
    current_stage: Optional[str]
    completed_stages: list[str]
    control: str  # run | pause | cancel
    last_error: Optional[str]
    settings_version: Optional[int]


@dataclass(frozen=True)
class StageSpec:
    """One pipeline stage. ``func(recording_id)`` does the work."""

    name: str
    func: Callable[[str], None]
    status_label: str


@dataclass(frozen=True)
class StageHooks:
    """Side effects for stage lifecycle. Defaults are no-ops."""

    on_start: Callable[[str, str], None] = lambda recording_id, stage: None
    on_complete: Callable[[str, str], None] = lambda recording_id, stage: None
    on_fail: Callable[[str, str, Exception], None] = lambda recording_id, stage, err: (
        None
    )


def build_pipeline_graph(
    stages: Sequence[StageSpec],
    hooks: StageHooks,
    checkpointer,
):
    """Compile the pipeline graph.

    Parameters
    ----------
    stages:
        Active stages in order (diarization already removed if disabled).
    hooks:
        Lifecycle callbacks for status and ``pipeline_state`` writes.
    checkpointer:
        A LangGraph checkpointer, e.g. ``PostgresSaver`` in production or
        ``MemorySaver`` in tests.
    """
    if not stages:
        raise ValueError("Pipeline needs at least one stage")

    names = [s.name for s in stages]
    if len(set(names)) != len(names):
        raise ValueError(f"Duplicate stage names: {names}")

    builder = StateGraph(PipelineGraphState)

    for spec in stages:
        builder.add_node(spec.name, _make_node(spec, hooks))

    # Entry: jump to the requested start stage (default: first stage).
    def route_entry(state: PipelineGraphState) -> str:
        start = state.get("start_stage") or names[0]
        if start not in names:
            raise ValueError(f"Unknown start stage '{start}'. Expected one of {names}")
        return start

    builder.add_conditional_edges(START, route_entry, {n: n for n in names})

    # After each node go to the next stage. Pause and cancel are not decided
    # here: the runner checks the control flag before it runs the next node.
    # Routing on the flag would move the checkpoint to END, and the run would
    # lose its place (next stage) while paused.
    for i, name in enumerate(names):
        next_name = names[i + 1] if i + 1 < len(names) else END

        def route_after(state: PipelineGraphState, _next=next_name) -> str:
            return _next

        targets = {n: n for n in names} | {END: END}
        builder.add_conditional_edges(name, route_after, targets)

    return builder.compile(
        checkpointer=checkpointer,
        interrupt_after=names,
    )


def _make_node(spec: StageSpec, hooks: StageHooks):
    def node(state: PipelineGraphState) -> dict:
        recording_id = state["recording_id"]
        hooks.on_start(recording_id, spec.name)
        try:
            spec.func(recording_id)
        except Exception as err:  # noqa: BLE001 - re-raised after hook
            hooks.on_fail(recording_id, spec.name, err)
            raise
        hooks.on_complete(recording_id, spec.name)
        completed = list(state.get("completed_stages") or [])
        if spec.name not in completed:
            completed.append(spec.name)
        return {
            "current_stage": spec.name,
            "completed_stages": completed,
            "last_error": None,
        }

    node.__name__ = f"stage_{spec.name}"
    return node


class StaleStageError(Exception):
    """A queued task asked for a stage that is no longer the graph's next node.

    Cloud Tasks can deliver a task more than once. The checkpoint, not the
    URL, decides what runs, so a duplicate task must be dropped here rather
    than advancing the graph an extra node.
    """


def run_one_stage(
    graph,
    recording_id: str,
    stage_order: Sequence[str],
    start_stage: Optional[str] = None,
    expected_stage: Optional[str] = None,
    settings_version: Optional[int] = None,
) -> Optional[str]:
    """Run the graph for one node and return the next stage name, or None.

    ``None`` means the graph has reached END: the pipeline finished, or it was
    paused or cancelled. Check ``get_control`` to tell which.

    Parameters
    ----------
    start_stage:
        Set for the first call of a run and for a rerun-from-stage.
    expected_stage:
        The stage the caller's task is for. If the graph's next node differs,
        raise ``StaleStageError`` and run nothing.
    settings_version:
        Pipeline settings version snapshotted when the run starts. Stored in
        graph state so one recording never mixes provider versions. Only used
        on a fresh start or rerun; it is ignored on resume.
    """
    config = {"configurable": {"thread_id": recording_id}}

    if start_stage is None and _has_checkpoint(graph, config):
        # Resume path. A paused or cancelled run does not execute the next
        # node. To continue a paused run, call set_control(..., CONTROL_RUN)
        # first.
        snapshot = graph.get_state(config)
        next_stage = snapshot.next[0] if snapshot.next else None
        if expected_stage is not None and next_stage != expected_stage:
            raise StaleStageError(
                f"Task for '{expected_stage}' but graph is at '{next_stage}'"
            )
        if (snapshot.values or {}).get("control", CONTROL_RUN) in (
            CONTROL_PAUSE,
            CONTROL_CANCEL,
        ):
            return None
        if next_stage is None:
            return None
        graph.invoke(None, config)
    else:
        first = start_stage or stage_order[0]
        if expected_stage is not None and expected_stage != first:
            raise StaleStageError(
                f"Task for '{expected_stage}' but run starts at '{first}'"
            )
        graph.invoke(
            {
                "recording_id": recording_id,
                "start_stage": start_stage,
                "control": CONTROL_RUN,
                "completed_stages": _completed_before(
                    start_stage, stage_order, graph, config
                ),
                "settings_version": settings_version,
            },
            config,
        )

    snapshot = graph.get_state(config)
    if not snapshot.next:
        return None
    return snapshot.next[0]


def get_settings_version(graph, recording_id: str) -> Optional[int]:
    """Return the settings version snapshotted at the start of this run."""
    config = {"configurable": {"thread_id": recording_id}}
    return (graph.get_state(config).values or {}).get("settings_version")


def set_control(graph, recording_id: str, control: str) -> None:
    """Set the control flag (run / pause / cancel) for a recording's thread."""
    if control not in (CONTROL_RUN, CONTROL_PAUSE, CONTROL_CANCEL):
        raise ValueError(f"Invalid control '{control}'")
    config = {"configurable": {"thread_id": recording_id}}
    graph.update_state(config, {"control": control})


def _has_checkpoint(graph, config) -> bool:
    snapshot = graph.get_state(config)
    return bool(snapshot.values)


def get_control(graph, recording_id: str) -> str:
    """Return the current control flag for a recording's thread."""
    config = {"configurable": {"thread_id": recording_id}}
    snapshot = graph.get_state(config)
    return (snapshot.values or {}).get("control", CONTROL_RUN)


def _completed_before(
    start_stage: Optional[str],
    stage_order: Sequence[str],
    graph,
    config,
) -> list[str]:
    """Keep only completed stages that come strictly before ``start_stage``."""
    if start_stage is None or not _has_checkpoint(graph, config):
        return []
    if start_stage not in stage_order:
        raise ValueError(f"Unknown start stage '{start_stage}'")
    cutoff = list(stage_order).index(start_stage)
    snapshot = graph.get_state(config)
    done = snapshot.values.get("completed_stages") or []
    return [s for s in done if s in stage_order and stage_order.index(s) < cutoff]
