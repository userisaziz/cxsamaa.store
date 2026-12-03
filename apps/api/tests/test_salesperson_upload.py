"""A salesperson can presign and confirm uploads only for their own record."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.api.deps import get_current_user
from src.main import app
from src.models.user import UserRole

BASE = "/api/v1/recordings"


@pytest.fixture
def salesperson():
    user = MagicMock(
        id=uuid.uuid4(),
        role=UserRole.SALESPERSON,
        salesperson_id=uuid.uuid4(),
        is_active=True,
    )
    app.dependency_overrides[get_current_user] = lambda: user
    yield user
    app.dependency_overrides.pop(get_current_user, None)


def _body(salesperson_id):
    return {
        "filename": "clip.m4a",
        "content_type": "audio/mp4",
        "salesperson_id": str(salesperson_id),
    }


def test_presign_for_another_salesperson_is_refused(test_client, salesperson):
    resp = test_client.post(f"{BASE}/presign-upload", json=_body(uuid.uuid4()))
    assert resp.status_code == 403


def test_presign_with_local_storage_is_refused_cleanly(
    test_client, salesperson, monkeypatch
):
    from src.config import settings

    monkeypatch.setattr(settings, "storage_backend", "local")
    resp = test_client.post(
        f"{BASE}/presign-upload", json=_body(salesperson.salesperson_id)
    )
    assert resp.status_code == 409
    assert "/recordings/upload" in resp.json()["detail"]


def test_presign_for_self_is_allowed(test_client, salesperson, monkeypatch):
    from src.config import settings

    monkeypatch.setattr(settings, "storage_backend", "r2")
    fake = {
        "upload_url": "https://r2.example/put",
        "recording_id": "r1",
        "file_key": "raw/x",
    }
    with patch(
        "src.api.v1.recordings.generate_presigned_upload_url",
        new=AsyncMock(return_value=fake),
    ):
        resp = test_client.post(
            f"{BASE}/presign-upload", json=_body(salesperson.salesperson_id)
        )
    assert resp.status_code == 201
    assert resp.json()["recording_id"] == "r1"


def test_confirm_of_someone_elses_recording_is_refused(test_client, salesperson):
    other = MagicMock(salesperson_id=uuid.uuid4())
    with patch(
        "src.api.v1.recordings.get_recording", new=AsyncMock(return_value=other)
    ):
        resp = test_client.post(f"{BASE}/{uuid.uuid4()}/confirm-upload", json={})
    assert resp.status_code == 403


def test_confirm_of_own_recording_reaches_the_service(test_client, salesperson):
    mine = MagicMock(salesperson_id=salesperson.salesperson_id)
    with (
        patch("src.api.v1.recordings.get_recording", new=AsyncMock(return_value=mine)),
        patch(
            "src.api.v1.recordings.confirm_upload",
            new=AsyncMock(side_effect=ValueError("not ready")),
        ) as confirm,
    ):
        resp = test_client.post(f"{BASE}/{uuid.uuid4()}/confirm-upload", json={})
    assert confirm.await_count == 1
    assert resp.status_code == 400  # the service ran; its own validation answered
