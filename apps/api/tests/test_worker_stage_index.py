"""Cloud Tasks worker resolves stage indices from the run's active stages."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from src.workers import pipeline, worker_service

NO_DIARIZATION = [s for i, s in enumerate(pipeline.STAGES) if i != 2]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(worker_service, "_verify_cloud_tasks_oidc", lambda request: None)
    from src.config import settings

    monkeypatch.setattr(settings, "orchestrator", "legacy")
    return TestClient(worker_service.worker_app)


def _post(client, path, index):
    return client.post(path, json={"recording_id": "r1", "stage_index": index, "stage_name": path.rsplit("/", 1)[-1]})


@pytest.mark.parametrize("body_index", [2, 3])
def test_turns_runs_at_resolved_index_when_diarization_is_off(client, body_index):
    """Previously: index 3 from the full map -> 400, and the run died after STT."""
    with patch.object(worker_service, "get_active_stages", return_value=NO_DIARIZATION), patch.object(
        worker_service, "run_stage"
    ) as run:
        resp = _post(client, "/stage/turns", body_index)
    assert resp.status_code == 200, resp.text
    assert run.call_args.args[2] == 2  # turns is index 2 without diarization


def test_turns_runs_at_index_3_when_diarization_is_on(client):
    with patch.object(worker_service, "get_active_stages", return_value=pipeline.STAGES), patch.object(
        worker_service, "run_stage"
    ) as run:
        resp = _post(client, "/stage/turns", 3)
    assert resp.status_code == 200
    assert run.call_args.args[2] == 3


def test_inactive_stage_is_dropped_not_run(client):
    with patch.object(worker_service, "get_active_stages", return_value=NO_DIARIZATION), patch.object(
        worker_service, "run_stage"
    ) as run:
        resp = _post(client, "/stage/diarization", 2)
    assert resp.status_code == 200
    assert resp.json()["status"] == "skipped"
    run.assert_not_called()


def test_enqueue_uses_index_in_active_list():
    with patch.object(pipeline, "get_active_stages", return_value=NO_DIARIZATION), patch.object(
        pipeline, "_enqueue_cloud_task"
    ) as enq:
        pipeline.enqueue_next_stage_cloud_tasks("r1", "v1", "/stage/turns")
    assert enq.call_args.args[3] == 2


def test_busy_stage_answers_409_so_cloud_tasks_retries(client):
    from src.workers.pipeline_control import StageBusy

    with patch.object(worker_service, "get_active_stages", return_value=pipeline.STAGES), patch.object(
        worker_service, "run_stage", side_effect=StageBusy("running")
    ):
        resp = _post(client, "/stage/stt", 1)
    assert resp.status_code == 409
