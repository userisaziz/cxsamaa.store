"""Warm-up picks the models the active settings need, and survives a bad one."""

from unittest.mock import MagicMock

from src.pipeline_config.settings import PipelineSettings
from src.workers.gpu_warmup import models_to_warm, warm_models


def test_faster_whisper_model_is_warmed():
    active = PipelineSettings(stt_provider="faster_whisper", stt_model="small")
    assert "faster_whisper:small" in models_to_warm(active)


def test_hosted_stt_needs_no_local_model():
    assert not [m for m in models_to_warm(PipelineSettings()) if m.startswith("faster")]


def test_each_model_loads_once_and_reports_success():
    active = PipelineSettings(stt_provider="faster_whisper", stt_model="base")
    loader = MagicMock()
    loaded = warm_models(active, loaders={"faster_whisper:base": loader})
    loader.assert_called_once()
    assert loaded == ["faster_whisper:base"]


def test_a_failing_model_does_not_stop_the_worker():
    active = PipelineSettings(stt_provider="faster_whisper", stt_model="base")
    broken = MagicMock(side_effect=RuntimeError("no weights"))
    assert warm_models(active, loaders={"faster_whisper:base": broken}) == []
