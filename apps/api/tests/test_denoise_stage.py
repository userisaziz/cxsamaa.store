"""The preprocessing step denoises only when the pinned settings ask for it."""

from unittest.mock import patch

from src.pipeline_config.registry import Component, get_provider
from src.pipeline_config.settings import PipelineSettings
from src.workers import preprocessing as pp


def _wav(tmp_path, data=b"NOISY"):
    p = tmp_path / "pre.wav"
    p.write_bytes(data)
    return str(p)


def test_no_denoise_leaves_the_file_untouched(tmp_path):
    path = _wav(tmp_path)
    with (
        patch(
            "src.services.pipeline_settings.get_run_settings_sync",
            return_value=PipelineSettings(),
        ),
        patch("src.ai.denoise.denoise_wav_bytes") as denoise,
    ):
        pp._maybe_denoise("rec-1", path)
    denoise.assert_not_called()
    assert open(path, "rb").read() == b"NOISY"


def test_deepfilternet_rewrites_the_file_in_place(tmp_path):
    path = _wav(tmp_path)
    settings = PipelineSettings(denoise_provider="deepfilternet3")
    with (
        patch(
            "src.services.pipeline_settings.get_run_settings_sync",
            return_value=settings,
        ),
        patch("src.ai.denoise.denoise_wav_bytes", return_value=b"CLEAN") as denoise,
    ):
        pp._maybe_denoise("rec-2", path)
    denoise.assert_called_once_with(b"NOISY")
    assert open(path, "rb").read() == b"CLEAN"


def test_denoiser_failure_fails_the_stage(tmp_path):
    import pytest

    from src.ai.denoise import DenoiseError

    path = _wav(tmp_path)
    settings = PipelineSettings(denoise_provider="deepfilternet3")
    with (
        patch(
            "src.services.pipeline_settings.get_run_settings_sync",
            return_value=settings,
        ),
        patch("src.ai.denoise.denoise_wav_bytes", side_effect=DenoiseError("boom")),
    ):
        with pytest.raises(DenoiseError):
            pp._maybe_denoise("rec-3", path)
    assert open(path, "rb").read() == b"NOISY"


def test_deepfilternet_is_registered_as_implemented():
    assert get_provider(Component.PREPROCESS_DENOISE, "deepfilternet3").implemented
