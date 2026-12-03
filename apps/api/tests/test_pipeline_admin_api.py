"""Tests for the pipeline admin endpoints and the settings service."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.api.deps import get_current_user
from src.main import app
from src.models.user import UserRole
from src.pipeline_config.settings import PipelineSettings
from src.services.pipeline_settings import (
    ActiveSettings,
    get_active_settings,
    save_settings,
)

BASE = "/api/v1/admin/pipeline"


def _user(role: UserRole):
    user = MagicMock()
    user.id = uuid.uuid4()
    user.role = role
    user.is_active = True
    return user


@pytest.fixture
def operator_session():
    user = _user(UserRole.OPERATOR)
    app.dependency_overrides[get_current_user] = lambda: user
    yield user
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def salesperson_session():
    user = _user(UserRole.SALESPERSON)
    app.dependency_overrides[get_current_user] = lambda: user
    yield user
    app.dependency_overrides.pop(get_current_user, None)


def test_catalog_lists_every_component(test_client, operator_session):
    resp = test_client.get(f"{BASE}/catalog")
    assert resp.status_code == 200
    components = resp.json()["components"]
    assert "stt" in components and "llm" in components
    deepgram = next(p for p in components["stt"] if p["key"] == "deepgram")
    assert deepgram["hosted_closed"] is True
    assert deepgram["implemented"] is True


def test_salesperson_cannot_read_catalog(test_client, salesperson_session):
    assert test_client.get(f"{BASE}/catalog").status_code == 403


def test_get_active_settings(test_client, operator_session):
    active = ActiveSettings(version=3, settings=PipelineSettings())
    with patch(
        "src.api.v1.pipeline_admin.get_active_settings",
        new=AsyncMock(return_value=active),
    ):
        resp = test_client.get(f"{BASE}/settings")
    assert resp.status_code == 200
    body = resp.json()
    assert body["version"] == 3
    assert body["settings"]["stt_provider"] == "deepgram"


def test_put_valid_settings_saves_and_returns_new_version(
    test_client, operator_session
):
    saved = ActiveSettings(version=4, settings=PipelineSettings())
    mock_save = AsyncMock(return_value=saved)
    with patch("src.api.v1.pipeline_admin.save_settings", new=mock_save):
        resp = test_client.put(f"{BASE}/settings", json=PipelineSettings().model_dump())
    assert resp.status_code == 200
    assert resp.json()["version"] == 4
    assert mock_save.await_args.kwargs["actor_id"] == operator_session.id


def test_put_not_implemented_provider_is_rejected(test_client, operator_session, monkeypatch):
    from src.pipeline_config import registry

    key = (registry.Component.DIARIZATION, "planned_engine")
    monkeypatch.setitem(
        registry._BY_KEY, key,
        registry.Provider(key[0], "planned_engine", "Planned", True, "n/a", False),
    )
    body = PipelineSettings().model_dump()
    body["diarization_provider"] = "planned_engine"
    with patch("src.api.v1.pipeline_admin.save_settings", new=AsyncMock()) as mock_save:
        resp = test_client.put(f"{BASE}/settings", json=body)
    assert resp.status_code == 422
    assert "not implemented" in resp.text
    mock_save.assert_not_awaited()


def test_put_hosted_provider_rejected_when_not_allowed(test_client, operator_session):
    body = PipelineSettings().model_dump()
    body["allow_hosted_closed_providers"] = False
    with patch("src.api.v1.pipeline_admin.save_settings", new=AsyncMock()) as mock_save:
        resp = test_client.put(f"{BASE}/settings", json=body)
    assert resp.status_code == 422
    mock_save.assert_not_awaited()


def test_history_endpoint_clamps_limit(test_client, operator_session):
    mock_history = AsyncMock(return_value=[])
    with patch("src.api.v1.pipeline_admin.list_history", new=mock_history):
        resp = test_client.get(f"{BASE}/settings/history?limit=100000")
    assert resp.status_code == 200
    assert mock_history.await_args.kwargs["limit"] == 200


@pytest.mark.asyncio
async def test_get_active_settings_falls_back_to_defaults_when_none_saved():
    db = AsyncMock()
    db.execute.return_value = MagicMock()
    db.execute.return_value.scalar_one_or_none.return_value = None
    active = await get_active_settings(db)
    assert active.version == 0
    assert active.settings == PipelineSettings()


@pytest.mark.asyncio
async def test_save_settings_deactivates_old_row_and_audits():
    db = AsyncMock()
    db.execute.return_value = MagicMock()
    db.execute.return_value.scalar_one_or_none.return_value = 2
    db.add = MagicMock()

    actor = uuid.uuid4()
    saved = await save_settings(db, PipelineSettings(), actor_id=actor)

    assert saved.version == 3
    # One new settings row and one audit row.
    assert db.add.call_count == 2
    rows = [call.args[0] for call in db.add.call_args_list]
    settings_row = next(
        r for r in rows if type(r).__name__ == "PipelineSettingsVersion"
    )
    audit_row = next(r for r in rows if type(r).__name__ == "AdminAuditLog")
    assert settings_row.version == 3 and settings_row.is_active is True
    assert settings_row.created_by == actor
    assert audit_row.action == "update" and audit_row.entity_id == "3"
    # The deactivate UPDATE runs before the insert is flushed.
    first_sql = str(db.execute.await_args_list[1].args[0])
    assert "UPDATE pipeline_settings" in first_sql
