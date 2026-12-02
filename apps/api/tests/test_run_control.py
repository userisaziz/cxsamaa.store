"""Tests for run control: controller logic, admin endpoints, stage names, listing."""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from langgraph.checkpoint.memory import MemorySaver

from src.api.deps import get_current_user
from src.api.v1.admin_runs import get_run_controller
from src.main import app
from src.models.recording import RecordingStatus
from src.models.user import UserRole
from src.orchestration.stages import ALL_STAGE_NAMES, GRAPH_ORDER, graph_stage_names
from src.services.run_control import RunControlError, build_controller
from src.storage.local import LocalStorage

NAMES = ["preprocess", "stt", "turns"]
BASE = "/api/v1/admin/runs"
ADMIN = "src.api.v1.admin_runs"


def _noop_funcs(names):
    return {name: (lambda recording_id: None) for name in names}


def _controller(names=NAMES):
    """A run that finished ``preprocess`` and stopped before ``stt``."""
    from src.orchestration.graph import run_one_stage

    controller = build_controller(MemorySaver(), names, _noop_funcs(names))
    run_one_stage(controller._graph, "rec-1", names, settings_version=1)
    return controller


def _finished_controller(names=NAMES):
    from src.orchestration.graph import run_one_stage

    controller = build_controller(MemorySaver(), names, _noop_funcs(names))
    nxt = run_one_stage(controller._graph, "rec-1", names, settings_version=1)
    while nxt is not None:
        nxt = run_one_stage(controller._graph, "rec-1", names)
    return controller


@pytest.fixture
def operator():
    user = MagicMock()
    user.id = uuid.uuid4()
    user.role = UserRole.OPERATOR
    user.is_active = True
    app.dependency_overrides[get_current_user] = lambda: user
    yield user
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def controller_override():
    controller = _controller()
    app.dependency_overrides[get_run_controller] = lambda: controller
    yield controller
    app.dependency_overrides.pop(get_run_controller, None)


# ----- controller ----------------------------------------------------------


def test_status_reports_next_stage_and_completed():
    status = _controller().status("rec-1")
    assert status.next_stage == "stt"
    assert status.completed_stages == ("preprocess",)
    assert status.control == "run"


def test_pause_then_resume_returns_same_next_stage():
    controller = _controller()
    assert controller.pause("rec-1").control == "pause"
    assert controller.resume("rec-1").next_stage == "stt"


def test_cancel_sets_control_and_keeps_position():
    controller = _controller()
    cancelled = controller.cancel("rec-1")
    assert cancelled.control == "cancel"
    assert cancelled.next_stage == "stt"


def test_finished_run_rejects_pause_cancel_and_resume():
    controller = _finished_controller()
    for action in (controller.pause, controller.cancel, controller.resume):
        with pytest.raises(RunControlError, match="already finished"):
            action("rec-1")


def test_unknown_run_raises():
    with pytest.raises(RunControlError, match="No run found"):
        _controller().status("does-not-exist")


def test_unknown_stage_index_raises():
    with pytest.raises(RunControlError, match="Unknown stage"):
        _controller().stage_index("nope")


# ----- endpoints -----------------------------------------------------------


def test_run_control_is_409_when_orchestrator_is_legacy(test_client, operator):
    from src.config import settings

    assert settings.orchestrator == "legacy"
    resp = test_client.post(f"{BASE}/rec-1/pause")
    assert resp.status_code == 409
    assert "orchestrator=langgraph" in resp.text


def test_pause_endpoint(test_client, operator, controller_override):
    resp = test_client.post(f"{BASE}/rec-1/pause")
    assert resp.status_code == 200
    assert resp.json()["control"] == "pause"


def test_resume_endpoint_enqueues_the_stopped_stage(
    test_client, operator, controller_override
):
    controller_override.pause("rec-1")
    with patch(f"{ADMIN}._enqueue_stage") as enqueue:
        resp = test_client.post(f"{BASE}/rec-1/resume")
    assert resp.status_code == 200
    enqueue.assert_called_once_with("rec-1", "stt", False)


def test_rerun_from_stage_enqueues_with_force(
    test_client, operator, controller_override
):
    with patch(f"{ADMIN}._enqueue_stage") as enqueue:
        resp = test_client.post(f"{BASE}/rec-1/rerun-from/turns")
    assert resp.status_code == 200
    enqueue.assert_called_once_with("rec-1", "turns", True)


def test_rerun_from_unknown_stage_is_409(test_client, operator, controller_override):
    with patch(f"{ADMIN}._enqueue_stage") as enqueue:
        resp = test_client.post(f"{BASE}/rec-1/rerun-from/bogus")
    assert resp.status_code == 409
    enqueue.assert_not_called()


def test_salesperson_cannot_control_runs(test_client, controller_override):
    user = MagicMock()
    user.role = UserRole.SALESPERSON
    user.is_active = True
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        assert test_client.post(f"{BASE}/rec-1/pause").status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_start_runs_skips_missing_and_pending_upload(test_client, operator, mock_db):
    missing = uuid.uuid4()
    pending = MagicMock(status=RecordingStatus.PENDING_UPLOAD)
    ready_id = uuid.uuid4()
    ready = MagicMock(status=RecordingStatus.UPLOADED)
    results = iter([None, pending, ready])
    mock_db.execute.side_effect = lambda *_a, **_k: MagicMock(
        scalar_one_or_none=MagicMock(return_value=next(results))
    )
    body = {"recording_ids": [str(missing), str(uuid.uuid4()), str(ready_id)]}
    with patch(f"{ADMIN}._start_recording") as start:
        resp = test_client.post(BASE, json=body)
    assert resp.status_code == 200
    out = resp.json()
    assert [s["reason"] for s in out["skipped"]] == ["not found", "upload not finished"]
    assert len(out["started"]) == 1
    start.assert_called_once()


def test_raw_objects_lists_storage_keys(test_client, operator, mock_db):
    fake_storage = MagicMock()
    fake_storage.list_objects_sync.return_value = [
        {
            "key": "raw/a.m4a",
            "etag": "abc",
            "size": 10,
            "last_modified": "2026-12-02T10:00:00+00:00",
        }
    ]
    mock_db.execute.return_value = MagicMock(all=MagicMock(return_value=[]))
    with patch(f"{ADMIN}.get_storage", return_value=fake_storage):
        resp = test_client.get(f"{BASE}/raw-objects?prefix=raw/")
    assert resp.status_code == 200
    body = resp.json()
    assert body[0]["key"] == "raw/a.m4a"
    assert body[0]["recording_id"] is None
    fake_storage.list_objects_sync.assert_called_once_with("raw/")


# ----- stage names and storage --------------------------------------------


def test_stage_names_match_pipeline_paths():
    from src.workers.pipeline import STAGES

    assert [p.rsplit("/", 1)[-1] for p, _, _ in STAGES] == list(ALL_STAGE_NAMES)


def test_graph_order_drops_diarization_when_disabled():
    assert "diarization" not in graph_stage_names(False)
    assert graph_stage_names(True) == list(GRAPH_ORDER)


def test_graph_order_is_the_d24_order():
    names = graph_stage_names(True)
    assert names.index("segmentation") < names.index("extract-audio")
    assert names.index("diarization") < names.index("turns") < names.index("roles")
    assert sorted(names) == sorted(ALL_STAGE_NAMES)


def test_local_storage_lists_only_matching_prefix(tmp_path):
    from src.config import settings

    original = settings.local_upload_dir
    settings.local_upload_dir = str(tmp_path)
    try:
        (tmp_path / "raw").mkdir()
        (tmp_path / "raw" / "a.m4a").write_bytes(b"abc")
        (tmp_path / "other.txt").write_bytes(b"x")
        items = LocalStorage().list_objects_sync("raw/")
    finally:
        settings.local_upload_dir = original
    assert [i["key"] for i in items] == ["raw/a.m4a"]
    assert items[0]["size"] == 3
