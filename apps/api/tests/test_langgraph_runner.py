"""Tests for the LangGraph stage runner (no database, no Celery)."""

import importlib.util
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from langgraph.checkpoint.memory import MemorySaver

from src.pipeline_config.settings import PipelineSettings
from src.workers.langgraph_runner import build_stage_graph, run_stage_langgraph

RUNNER = "src.workers.langgraph_runner"


def _stages(ran: list[str]):
    def make(name):
        def func(recording_id):
            ran.append(name)

        return f"/stage/{name}", func, name.upper()

    return [make(n) for n in ["preprocess", "stt", "turns"]]


def _run(ran, stage_index, graph, enqueue, force_rerun=False):
    run_stage_langgraph(
        "rec-1",
        "v1",
        stage_index,
        force_rerun,
        active_stages=_stages(ran),
        on_fail=MagicMock(),
        enqueue_next=enqueue,
        graph=graph,
    )


@pytest.fixture(autouse=True)
def _no_database():
    """Stage lifecycle hooks write to the DB. Stub them for every test here."""
    with (
        patch(f"{RUNNER}.log_stage_start"),
        patch(f"{RUNNER}.log_stage_complete"),
        patch(f"{RUNNER}.mark_stage_complete_sync"),
        patch("src.workers.pipeline_control._update_status"),
    ):
        yield


def _graph(ran):
    return build_stage_graph(_stages(ran), MagicMock(), MemorySaver())


def test_runner_enqueues_next_stage_index_after_each_node():
    ran: list[str] = []
    graph = _graph(ran)
    enqueue = MagicMock()
    with patch(f"{RUNNER}.get_pinned_version_sync", return_value=5):
        _run(ran, 0, graph, enqueue)
        _run(ran, 1, graph, enqueue)
        _run(ran, 2, graph, enqueue)

    assert ran == ["preprocess", "stt", "turns"]
    assert [c.args[2] for c in enqueue.call_args_list] == ["stt", "turns"]


def test_duplicate_task_for_passed_stage_is_dropped():
    ran: list[str] = []
    graph = _graph(ran)
    enqueue = MagicMock()
    with patch(f"{RUNNER}.get_pinned_version_sync", return_value=5):
        _run(ran, 0, graph, enqueue)
        _run(ran, 0, graph, enqueue)  # Cloud Tasks retry of stage 0

    assert ran == ["preprocess"]
    assert enqueue.call_count == 1


def test_last_stage_logs_completion_and_enqueues_nothing():
    ran: list[str] = []
    graph = _graph(ran)
    enqueue = MagicMock()
    with (
        patch(f"{RUNNER}.get_pinned_version_sync", return_value=5),
        patch(f"{RUNNER}.log_pipeline_complete") as done,
    ):
        _run(ran, 0, graph, enqueue)
        _run(ran, 1, graph, enqueue)
        _run(ran, 2, graph, enqueue)

    assert enqueue.call_count == 2
    done.assert_called_once()


def test_rerun_from_stage_restarts_there():
    ran: list[str] = []
    graph = _graph(ran)
    enqueue = MagicMock()
    with patch(f"{RUNNER}.get_pinned_version_sync", return_value=5):
        for i in range(3):
            _run(ran, i, graph, enqueue)
        ran.clear()
        _run(ran, 1, graph, enqueue, force_rerun=True)
        _run(ran, 2, graph, enqueue)

    assert ran == ["stt", "turns"]


def test_seed_migration_settings_are_valid_provider_settings():
    path = (
        Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "h8i9j0k1l2m3_add_pipeline_settings_and_audit_log.py"
    )
    spec = importlib.util.spec_from_file_location("seed_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    settings = PipelineSettings(**module.SEED_SETTINGS)
    assert settings.stt_provider == "deepgram"
    assert settings.allow_hosted_closed_providers is True
