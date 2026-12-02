"""Tests for the LangGraph pipeline graph (plan Phase 1).

Stage functions are fakes. Lifecycle hooks record calls in a list. No DB,
Celery, or Cloud Tasks is involved.
"""
import pytest
from langgraph.checkpoint.memory import MemorySaver

from src.orchestration.graph import (
    CONTROL_CANCEL,
    CONTROL_PAUSE,
    CONTROL_RUN,
    StageHooks,
    StageSpec,
    StaleStageError,
    build_pipeline_graph,
    get_control,
    get_settings_version,
    run_one_stage,
    set_control,
)

NAMES = ["preprocess", "stt", "turns", "segmentation", "analyze"]


class Recorder:
    def __init__(self, fail_on: str | None = None):
        self.events: list[tuple[str, str]] = []
        self.fail_on = fail_on

    def make_stage(self, name: str):
        def func(recording_id: str) -> None:
            self.events.append(("run", name))
            if name == self.fail_on:
                raise RuntimeError(f"boom in {name}")

        return StageSpec(name=name, func=func, status_label=name.upper())

    def hooks(self) -> StageHooks:
        return StageHooks(
            on_start=lambda rid, s: self.events.append(("start", s)),
            on_complete=lambda rid, s: self.events.append(("complete", s)),
            on_fail=lambda rid, s, err: self.events.append(("fail", s)),
        )


def _graph(recorder: Recorder, checkpointer=None):
    stages = [recorder.make_stage(n) for n in NAMES]
    return build_pipeline_graph(stages, recorder.hooks(), checkpointer or MemorySaver())


def _ran(recorder: Recorder) -> list[str]:
    return [name for kind, name in recorder.events if kind == "run"]


def test_full_run_visits_all_stages_in_order():
    rec = Recorder()
    graph = _graph(rec)

    next_stage = run_one_stage(graph, "rec-1", NAMES)
    while next_stage is not None:
        next_stage = run_one_stage(graph, "rec-1", NAMES)

    assert _ran(rec) == NAMES
    assert ("complete", "analyze") in rec.events


def test_each_call_runs_exactly_one_node():
    rec = Recorder()
    graph = _graph(rec)

    nxt = run_one_stage(graph, "rec-2", NAMES)

    assert _ran(rec) == ["preprocess"]
    assert nxt == "stt"


def test_resume_after_crash_skips_completed_nodes():
    rec = Recorder(fail_on="turns")
    checkpointer = MemorySaver()
    graph = _graph(rec, checkpointer)

    run_one_stage(graph, "rec-3", NAMES)  # preprocess ok
    run_one_stage(graph, "rec-3", NAMES)  # stt ok
    with pytest.raises(RuntimeError):
        run_one_stage(graph, "rec-3", NAMES)  # turns crashes

    # Simulate a restart: a fresh graph object on the same checkpointer,
    # and a fix to the failing stage.
    rec.fail_on = None
    rec.events.clear()
    graph2 = _graph(rec, checkpointer)

    nxt = run_one_stage(graph2, "rec-3", NAMES)
    while nxt is not None:
        nxt = run_one_stage(graph2, "rec-3", NAMES)

    assert _ran(rec) == ["turns", "segmentation", "analyze"]


def test_rerun_from_middle_stage_starts_there():
    rec = Recorder()
    checkpointer = MemorySaver()
    graph = _graph(rec, checkpointer)

    nxt = run_one_stage(graph, "rec-4", NAMES)
    while nxt is not None:
        nxt = run_one_stage(graph, "rec-4", NAMES)
    assert _ran(rec) == NAMES

    rec.events.clear()
    nxt = run_one_stage(graph, "rec-4", NAMES, start_stage="segmentation")
    while nxt is not None:
        nxt = run_one_stage(graph, "rec-4", NAMES)

    assert _ran(rec) == ["segmentation", "analyze"]


def test_rerun_keeps_earlier_completed_stages_only():
    rec = Recorder()
    graph = _graph(rec, MemorySaver())

    nxt = run_one_stage(graph, "rec-5", NAMES)
    while nxt is not None:
        nxt = run_one_stage(graph, "rec-5", NAMES)

    run_one_stage(graph, "rec-5", NAMES, start_stage="turns")
    values = graph.get_state({"configurable": {"thread_id": "rec-5"}}).values
    assert "turns" in values["completed_stages"]
    assert "analyze" not in values["completed_stages"]
    assert "segmentation" not in values["completed_stages"]
    assert values["completed_stages"] == ["preprocess", "stt", "turns"]


def test_pause_stops_before_next_node_and_resume_continues():
    rec = Recorder()
    graph = _graph(rec)

    run_one_stage(graph, "rec-6", NAMES)  # preprocess
    set_control(graph, "rec-6", CONTROL_PAUSE)

    # Paused: the next call must not execute any node.
    assert run_one_stage(graph, "rec-6", NAMES) is None
    assert _ran(rec) == ["preprocess"]
    assert get_control(graph, "rec-6") == CONTROL_PAUSE

    # Resume explicitly, then run to the end.
    set_control(graph, "rec-6", CONTROL_RUN)
    nxt = run_one_stage(graph, "rec-6", NAMES)
    while nxt is not None:
        nxt = run_one_stage(graph, "rec-6", NAMES)

    assert _ran(rec) == NAMES


def test_cancel_ends_the_run():
    rec = Recorder()
    graph = _graph(rec)

    run_one_stage(graph, "rec-7", NAMES)
    set_control(graph, "rec-7", CONTROL_CANCEL)

    assert run_one_stage(graph, "rec-7", NAMES) is None
    assert _ran(rec) == ["preprocess"]


def test_failed_stage_fires_fail_hook_and_reraises():
    rec = Recorder(fail_on="stt")
    graph = _graph(rec)

    run_one_stage(graph, "rec-8", NAMES)
    with pytest.raises(RuntimeError):
        run_one_stage(graph, "rec-8", NAMES)

    assert ("fail", "stt") in rec.events
    assert ("complete", "stt") not in rec.events


def test_unknown_start_stage_is_rejected():
    rec = Recorder()
    graph = _graph(rec)

    with pytest.raises(Exception):
        run_one_stage(graph, "rec-9", NAMES, start_stage="does-not-exist")


def test_duplicate_stage_names_rejected():
    rec = Recorder()
    stages = [rec.make_stage("a"), rec.make_stage("a")]
    with pytest.raises(ValueError):
        build_pipeline_graph(stages, rec.hooks(), MemorySaver())


def test_duplicate_task_for_passed_stage_is_dropped_without_running():
    rec = Recorder()
    graph = _graph(rec)

    run_one_stage(graph, "rec-11", NAMES, expected_stage="preprocess")
    # A Cloud Task retry for "preprocess" arrives after the graph moved on.
    with pytest.raises(StaleStageError):
        run_one_stage(graph, "rec-11", NAMES, expected_stage="preprocess")

    assert _ran(rec) == ["preprocess"]


def test_task_for_the_current_stage_runs_once():
    rec = Recorder()
    graph = _graph(rec)

    nxt = run_one_stage(graph, "rec-12", NAMES, expected_stage="preprocess")
    nxt = run_one_stage(graph, "rec-12", NAMES, expected_stage=nxt)
    assert _ran(rec) == ["preprocess", "stt"]
    assert nxt == "turns"


def test_settings_version_is_snapshotted_at_start():
    rec = Recorder()
    graph = _graph(rec)

    run_one_stage(graph, "rec-13", NAMES, settings_version=7)
    # Later calls do not pass a version; the run keeps the one it started with.
    run_one_stage(graph, "rec-13", NAMES)
    assert get_settings_version(graph, "rec-13") == 7
