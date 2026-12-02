"""Integration test: the graph on a real Postgres checkpointer.

Runs only when ``TEST_CHECKPOINT_DB_URL`` is set, for example:
    TEST_CHECKPOINT_DB_URL=postgresql://user@localhost:5432/samaa pytest ...
"""

import os
import uuid

import pytest

from src.orchestration.checkpointer import make_postgres_checkpointer, to_psycopg_url
from src.orchestration.graph import (
    StageHooks,
    StageSpec,
    build_pipeline_graph,
    run_one_stage,
)

DB_URL = os.environ.get("TEST_CHECKPOINT_DB_URL")


def test_to_psycopg_url_strips_async_driver():
    assert to_psycopg_url("postgresql+asyncpg://u:p@h/db") == "postgresql://u:p@h/db"
    assert to_psycopg_url("postgresql://u@h/db") == "postgresql://u@h/db"


@pytest.mark.skipif(not DB_URL, reason="TEST_CHECKPOINT_DB_URL not set")
def test_resume_across_two_graph_instances_on_postgres():
    names = ["a", "b", "c"]
    ran: list[str] = []
    stages = [
        StageSpec(name=n, func=lambda rid, n=n: ran.append(n), status_label=n.upper())
        for n in names
    ]
    saver = make_postgres_checkpointer(DB_URL)
    try:
        recording_id = str(uuid.uuid4())
        graph = build_pipeline_graph(stages, StageHooks(), saver)
        nxt = run_one_stage(graph, recording_id, names, settings_version=3)
        assert nxt == "b"

        # Simulate a worker restart: rebuild the graph on the same database.
        graph2 = build_pipeline_graph(stages, StageHooks(), saver)
        nxt = run_one_stage(graph2, recording_id, names, expected_stage="b")
        nxt = run_one_stage(graph2, recording_id, names, expected_stage=nxt)
        assert nxt is None
        assert ran == ["a", "b", "c"]
    finally:
        saver.conn.close()


@pytest.mark.skipif(not DB_URL, reason="TEST_CHECKPOINT_DB_URL not set")
def test_pause_survives_restart_on_postgres():
    from src.orchestration.graph import CONTROL_PAUSE, get_control, set_control

    names = ["a", "b", "c"]
    ran: list[str] = []
    stages = [
        StageSpec(name=n, func=lambda rid, n=n: ran.append(n), status_label=n.upper())
        for n in names
    ]
    saver = make_postgres_checkpointer(DB_URL)
    try:
        recording_id = str(uuid.uuid4())
        graph = build_pipeline_graph(stages, StageHooks(), saver)
        run_one_stage(graph, recording_id, names)  # runs "a"
        set_control(graph, recording_id, CONTROL_PAUSE)

        graph2 = build_pipeline_graph(stages, StageHooks(), saver)  # restart
        assert get_control(graph2, recording_id) == CONTROL_PAUSE
        assert run_one_stage(graph2, recording_id, names) is None
        assert ran == ["a"]
    finally:
        saver.conn.close()
