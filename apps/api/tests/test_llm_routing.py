"""LLM calls follow the recording's pinned settings (no network, no database)."""

from unittest.mock import MagicMock, patch

import pytest

from src.ai import llm_context
from src.ai.llm_openai_compatible import LLMError
from src.ai.nvidia_client import NVIDIAAPIError, NVIDIAClient
from src.pipeline_config.settings import PipelineSettings

OPEN = PipelineSettings(
    stt_provider="faster_whisper",
    llm_provider="openai_compatible_open_weights",
    llm_base_url="http://llm.local/v1",
    llm_model="qwen2.5-7b-instruct",
    allow_hosted_closed_providers=False,
)


def test_no_context_means_default_client():
    assert llm_context.current_run_llm() is None


def test_context_with_open_weights_returns_the_run_llm():
    fake_client = MagicMock()
    with (
        patch(
            "src.services.pipeline_settings.get_run_settings_sync", return_value=OPEN
        ),
        patch.object(llm_context, "_make_client", return_value=fake_client) as make,
        # The key lookup reads the endpoint catalog from the database.
        patch("src.services.llm_catalog.resolve_api_key", return_value=""),
    ):
        with llm_context.llm_run_context("rec-1"):
            assert llm_context.current_run_llm() is fake_client
    make.assert_called_once()
    assert make.call_args.args[:2] == ("http://llm.local/v1", "qwen2.5-7b-instruct")


def test_context_with_hosted_llm_uses_default_client():
    hosted = PipelineSettings()  # deepseek by default
    with patch(
        "src.services.pipeline_settings.get_run_settings_sync", return_value=hosted
    ):
        with llm_context.llm_run_context("rec-2"):
            assert llm_context.current_run_llm() is None


def test_chat_completion_routes_to_the_run_llm():
    """The run's admin settings decide sampling for the open-weight brain."""
    fake = MagicMock()
    fake.chat.return_value = "routed"
    fake.default_temperature = 0.2
    fake.default_max_tokens = 512
    with patch.object(llm_context, "current_run_llm", return_value=fake):
        out = NVIDIAClient().chat_completion(
            [{"role": "user", "content": "hi"}], temperature=0.9, max_tokens=4096
        )
    assert out == "routed"
    assert fake.chat.call_args.kwargs["temperature"] == 0.2
    assert fake.chat.call_args.kwargs["max_tokens"] == 512


def test_llm_errors_surface_as_the_existing_error_type():
    fake = MagicMock()
    fake.chat.side_effect = LLMError("server down")
    with patch.object(llm_context, "current_run_llm", return_value=fake):
        with pytest.raises(NVIDIAAPIError, match="server down"):
            NVIDIAClient().chat_completion([{"role": "user", "content": "hi"}])


def test_with_run_context_sets_and_clears_the_recording():
    seen = []

    def stage(recording_id):
        seen.append(llm_context._current_recording.get())

    llm_context.with_run_context(stage)("rec-9")
    assert seen == ["rec-9"]
    assert llm_context._current_recording.get() is None
