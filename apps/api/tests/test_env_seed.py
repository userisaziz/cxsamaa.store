"""The first saved settings must match the environment production runs with."""

from types import SimpleNamespace

import pytest

from src.pipeline_config.env_seed import seed_settings_from_env
from src.pipeline_config.settings import PipelineSettings


def _cfg(**overrides):
    base = dict(
        stt_provider="deepgram", llm_provider="deepseek", enable_diarization=False
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def test_riva_env_maps_to_nvidia_riva_not_deepgram():
    seed = seed_settings_from_env(_cfg(stt_provider="riva"))
    assert seed["stt_provider"] == "nvidia_riva"


def test_nvidia_llm_env_maps_to_nim_llm():
    seed = seed_settings_from_env(_cfg(llm_provider="nvidia"))
    assert seed["llm_provider"] == "nvidia_nim_llm"


def test_diarization_flag_maps_to_pyannote_or_none():
    assert seed_settings_from_env(_cfg())["diarization_provider"] == "none"
    assert (
        seed_settings_from_env(_cfg(enable_diarization=True))["diarization_provider"]
        == "pyannote_community_1"
    )


def test_hosted_flag_follows_chosen_providers():
    seed = seed_settings_from_env(_cfg(stt_provider="riva", llm_provider="nvidia"))
    assert seed["allow_hosted_closed_providers"] is True


def test_seed_validates_as_pipeline_settings():
    seed = seed_settings_from_env(_cfg(stt_provider="riva", llm_provider="nvidia"))
    settings = PipelineSettings(**seed)
    assert settings.stt_provider == "nvidia_riva"


def test_unknown_env_value_fails_loudly():
    with pytest.raises(ValueError, match="STT_PROVIDER='groq'"):
        seed_settings_from_env(_cfg(stt_provider="groq"))
