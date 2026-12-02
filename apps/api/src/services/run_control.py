"""Run control for admin endpoints: pause, resume, cancel and rerun-from-stage.

Works only with the LangGraph orchestrator (``settings.orchestrator ==
"langgraph"``). The graph checkpoint is the source of truth for control flags
and the next stage. Stage functions are not needed for control, so the
controller builds the graph with placeholder stage functions. It never
invokes them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional, Sequence

from src.orchestration.graph import (
    CONTROL_CANCEL,
    CONTROL_PAUSE,
    CONTROL_RUN,
    StageHooks,
    StageSpec,
    build_pipeline_graph,
    get_control,
    set_control,
)


class RunControlError(Exception):
    """A control action is not valid for the run's current state."""


@dataclass(frozen=True)
class RunStatus:
    recording_id: str
    control: str
    next_stage: Optional[str]
    completed_stages: tuple[str, ...]


class RunController:
    def __init__(self, graph, stage_names: Sequence[str]):
        self._graph = graph
        self._names = list(stage_names)

    @property
    def stage_names(self) -> list[str]:
        return list(self._names)

    def status(self, recording_id: str) -> RunStatus:
        config = {"configurable": {"thread_id": recording_id}}
        snapshot = self._graph.get_state(config)
        values = snapshot.values or {}
        if not values:
            raise RunControlError(f"No run found for recording {recording_id}")
        return RunStatus(
            recording_id=recording_id,
            control=get_control(self._graph, recording_id),
            next_stage=snapshot.next[0] if snapshot.next else None,
            completed_stages=tuple(values.get("completed_stages") or []),
        )

    def pause(self, recording_id: str) -> RunStatus:
        status = self.status(recording_id)
        if status.next_stage is None:
            raise RunControlError("Run has already finished")
        set_control(self._graph, recording_id, CONTROL_PAUSE)
        return self.status(recording_id)

    def cancel(self, recording_id: str) -> RunStatus:
        status = self.status(recording_id)
        if status.next_stage is None:
            raise RunControlError("Run has already finished")
        set_control(self._graph, recording_id, CONTROL_CANCEL)
        return self.status(recording_id)

    def resume(self, recording_id: str) -> RunStatus:
        """Clear pause/cancel. The caller enqueues ``next_stage`` afterwards."""
        status = self.status(recording_id)
        if status.next_stage is None:
            raise RunControlError("Run has already finished")
        set_control(self._graph, recording_id, CONTROL_RUN)
        return self.status(recording_id)

    def stage_index(self, stage: str) -> int:
        if stage not in self._names:
            raise RunControlError(
                f"Unknown stage '{stage}'. Expected one of {self._names}"
            )
        return self._names.index(stage)


def build_controller(
    checkpointer,
    stage_names: Sequence[str],
    stage_funcs: Optional[dict[str, Callable[[str], None]]] = None,
) -> RunController:
    """Build a controller over a graph.

    Production passes no ``stage_funcs``. The graph is control-only and its
    stage functions are never called. Tests pass real or no-op functions so a
    run can be advanced.
    """

    def _never_called(recording_id: str) -> None:
        raise RuntimeError("Control-only graph: stage functions must not run here")

    funcs = stage_funcs or {}
    specs = [
        StageSpec(
            name=name,
            func=funcs.get(name, _never_called),
            status_label=name.upper(),
        )
        for name in stage_names
    ]
    graph = build_pipeline_graph(specs, StageHooks(), checkpointer)
    return RunController(graph, stage_names)
