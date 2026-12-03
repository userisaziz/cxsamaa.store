"""VAD tuning in the pipeline settings keeps today's behaviour by default."""

from src.ai.vad import _silero_kwargs
from src.config import settings
from src.pipeline_config.settings import PipelineSettings


def test_defaults_match_environment_values():
    cfg = PipelineSettings()
    assert cfg.vad_threshold == settings.vad_threshold
    assert cfg.vad_min_speech_duration_ms == settings.vad_min_speech_duration_ms
    assert cfg.vad_min_silence_duration_ms == settings.vad_min_silence_duration_ms


def test_old_saved_version_without_vad_fields_still_loads():
    assert PipelineSettings(**{"vad_provider": "silero_v5"}).vad_speech_pad_ms == 30


def test_run_params_override_environment():
    kw = _silero_kwargs({"threshold": 0.3, "speech_pad_ms": 120})
    assert kw["threshold"] == 0.3 and kw["speech_pad_ms"] == 120
    assert kw["min_speech_duration_ms"] == settings.vad_min_speech_duration_ms


def test_no_params_uses_environment():
    assert _silero_kwargs(None)["threshold"] == settings.vad_threshold
