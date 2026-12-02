"""Settings versions are pinned per run and cached per version (no database)."""

from unittest.mock import MagicMock, patch

import pytest

from src.pipeline_config.settings import PipelineSettings
from src.services import pipeline_settings as svc


def _session_with_recording(state: dict):
    recording = MagicMock(pipeline_state=dict(state))
    session = MagicMock()
    session.get.return_value = recording
    factory = MagicMock(
        return_value=MagicMock(__enter__=lambda s: session, __exit__=lambda *a: False)
    )
    return factory, recording, session


@pytest.fixture(autouse=True)
def _fresh_caches():
    svc.get_settings_by_version_sync.cache_clear()
    yield
    svc.get_settings_by_version_sync.cache_clear()


def test_first_pin_records_active_version():
    factory, recording, session = _session_with_recording({})
    with (
        patch.object(svc, "_sync_session_factory", return_value=factory),
        patch.object(svc, "get_active_version_sync", return_value=4),
    ):
        assert svc.pin_settings_version_sync("rec-1") == 4
    assert recording.pipeline_state["settings_version"] == 4
    session.commit.assert_called_once()


def test_existing_pin_is_kept_even_if_a_new_version_is_active():
    factory, recording, session = _session_with_recording({"settings_version": 2})
    with (
        patch.object(svc, "_sync_session_factory", return_value=factory),
        patch.object(svc, "get_active_version_sync", return_value=9),
    ):
        assert svc.get_pinned_version_sync("rec-1") == 2
    session.commit.assert_not_called()


def test_repin_moves_a_fresh_run_to_the_active_version():
    factory, recording, _ = _session_with_recording({"settings_version": 2})
    with (
        patch.object(svc, "_sync_session_factory", return_value=factory),
        patch.object(svc, "get_active_version_sync", return_value=9),
    ):
        assert svc.pin_settings_version_sync("rec-1", repin=True) == 9
    assert recording.pipeline_state["settings_version"] == 9


def test_run_settings_read_the_pinned_version_not_the_active_one():
    pinned = PipelineSettings(stt_provider="deepgram")
    with (
        patch.object(svc, "get_pinned_version_sync", return_value=3),
        patch.object(
            svc, "get_settings_by_version_sync", return_value=pinned
        ) as by_version,
    ):
        assert svc.get_run_settings_sync("rec-1") == pinned
    by_version.assert_called_once_with(3)


def test_settings_by_version_are_fetched_once_then_cached():
    row = MagicMock(settings=PipelineSettings().model_dump())
    session = MagicMock()
    session.execute.return_value.scalar_one_or_none.return_value = row
    factory = MagicMock(
        return_value=MagicMock(__enter__=lambda s: session, __exit__=lambda *a: False)
    )
    with patch.object(svc, "_sync_session_factory", return_value=factory):
        first = svc.get_settings_by_version_sync(5)
        second = svc.get_settings_by_version_sync(5)
    assert first == second
    assert session.execute.call_count == 1


def test_version_zero_means_defaults_without_a_query():
    with patch.object(svc, "_sync_session_factory") as factory:
        assert svc.get_settings_by_version_sync(0) == PipelineSettings()
    factory.assert_not_called()


def test_missing_version_raises():
    session = MagicMock()
    session.execute.return_value.scalar_one_or_none.return_value = None
    factory = MagicMock(
        return_value=MagicMock(__enter__=lambda s: session, __exit__=lambda *a: False)
    )
    with patch.object(svc, "_sync_session_factory", return_value=factory):
        with pytest.raises(LookupError):
            svc.get_settings_by_version_sync(77)
