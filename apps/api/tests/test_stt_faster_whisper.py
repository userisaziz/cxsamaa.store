"""Tests for the faster-whisper STT provider and the admin-controlled dispatch.

The unit tests run without a model. The integration test downloads a real
Whisper model and is skipped unless RUN_STT_INTEGRATION=1.
"""

import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError

from src.ai import stt
from src.ai.stt_faster_whisper import parse_result
from src.pipeline_config.settings import PipelineSettings


def _word(text, start, end, prob):
    return SimpleNamespace(word=text, start=start, end=end, probability=prob)


def _segment(text, start, end, words):
    return SimpleNamespace(text=text, start=start, end=end, words=words)


def test_parse_result_builds_shared_contract():
    segments = [
        _segment(" hello there ", 0.0, 1.0, [_word(" hello", 0.0, 0.4, 0.9)]),
        _segment("   ", 1.0, 1.2, []),
    ]
    out = parse_result(segments)
    assert out["segments"] == [{"start": 0.0, "end": 1.0, "text": "hello there"}]
    assert out["words"] == [
        {"word": "hello", "start": 0.0, "end": 0.4, "confidence": 0.9}
    ]


def test_parse_result_handles_no_words():
    out = parse_result([_segment("hi", 0.0, 0.5, None)])
    assert out["words"] == []
    assert out["segments"][0]["text"] == "hi"


def test_dispatcher_routes_to_faster_whisper_with_admin_options():
    active = PipelineSettings(
        stt_provider="faster_whisper",
        stt_model="small",
        stt_device="cpu",
        stt_compute_type="int8",
        stt_language="en",
    )
    fake = MagicMock(return_value={"segments": [], "words": []})
    with patch("src.ai.stt_faster_whisper.transcribe_audio_faster_whisper", fake):
        stt.transcribe_audio(b"audio", "clip.wav", active=active)

    fake.assert_called_once_with(
        b"audio",
        "clip.wav",
        model_size="small",
        device="cpu",
        compute_type="int8",
        language="en",
        beam_size=5,
        initial_prompt=None,
    )


def test_dispatcher_routes_deepgram_without_extra_options():
    active = PipelineSettings(stt_provider="deepgram")
    fake = MagicMock(return_value={"segments": [], "words": []})
    with patch("src.ai.stt_deepgram.transcribe_audio_deepgram", fake):
        stt.transcribe_audio(b"audio", "clip.wav", active=active)
    fake.assert_called_once_with(b"audio", "clip.wav")


def test_invalid_model_size_is_rejected_by_settings():
    with pytest.raises(ValidationError):
        PipelineSettings(stt_provider="faster_whisper", stt_model="gigantic")


def _speech_wav(tmp_path: Path) -> Path:
    """Synthesize 'hello world' with macOS `say` and convert to 16 kHz mono WAV."""
    aiff = tmp_path / "speech.aiff"
    wav = tmp_path / "speech.wav"
    subprocess.run(["say", "-o", str(aiff), "hello world"], check=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(aiff),
            "-ar",
            "16000",
            "-ac",
            "1",
            str(wav),
        ],
        check=True,
    )
    return wav


@pytest.mark.skipif(
    os.environ.get("RUN_STT_INTEGRATION") != "1",
    reason="set RUN_STT_INTEGRATION=1 to download a Whisper model and transcribe",
)
@pytest.mark.skipif(
    shutil.which("say") is None or shutil.which("ffmpeg") is None,
    reason="needs macOS `say` and ffmpeg to make test speech",
)
def test_real_model_transcribes_speech(tmp_path):
    wav = _speech_wav(tmp_path)
    active = PipelineSettings(stt_provider="faster_whisper", stt_model="tiny")
    result = stt.transcribe_audio(wav.read_bytes(), wav.name, active=active)
    text = " ".join(s["text"] for s in result["segments"]).lower()
    assert "hello" in text
    assert result["words"], "word timestamps should be present"
    assert all(0.0 <= w["confidence"] <= 1.0 for w in result["words"])


def test_mlx_dispatch_passes_model_and_language():
    active = PipelineSettings(
        stt_provider="mlx_whisper", stt_model="small", stt_language="ar"
    )
    fake = MagicMock(return_value={"segments": [], "words": []})
    with patch("src.ai.stt_mlx_whisper.transcribe_audio_mlx_whisper", fake):
        stt.transcribe_audio(b"audio", "clip.wav", active=active)
    fake.assert_called_once_with(
        b"audio", "clip.wav", model_size="small", language="ar"
    )


def test_mlx_parse_result_matches_shared_contract():
    from src.ai.stt_mlx_whisper import parse_result as mlx_parse

    raw = {
        "segments": [
            {"start": 0.0, "end": 1.0, "text": " hi there ",
             "words": [{"word": " hi", "start": 0.0, "end": 0.3, "probability": 0.8}]},
            {"start": 1.0, "end": 1.2, "text": "  "},
        ]
    }
    out = mlx_parse(raw)
    assert out["segments"] == [{"start": 0.0, "end": 1.0, "text": "hi there"}]
    assert out["words"] == [{"word": "hi", "start": 0.0, "end": 0.3, "confidence": 0.8}]


def test_mlx_unknown_model_size_is_rejected():
    from src.ai.stt_mlx_whisper import model_repo

    with pytest.raises(ValueError, match="Unknown MLX Whisper model"):
        model_repo("gigantic")


@pytest.mark.skipif(
    os.environ.get("RUN_STT_INTEGRATION") != "1",
    reason="set RUN_STT_INTEGRATION=1 to run MLX Whisper on the Apple GPU",
)
@pytest.mark.skipif(
    shutil.which("say") is None or shutil.which("ffmpeg") is None,
    reason="needs macOS `say` and ffmpeg to make test speech",
)
def test_mlx_real_model_transcribes_speech_on_apple_gpu(tmp_path):
    import mlx.core as mx

    assert mx.default_device().type == mx.gpu, "MLX should use the Apple GPU"
    wav = _speech_wav(tmp_path)
    active = PipelineSettings(stt_provider="mlx_whisper", stt_model="tiny")
    result = stt.transcribe_audio(wav.read_bytes(), wav.name, active=active)
    text = " ".join(s["text"] for s in result["segments"]).lower()
    assert "hello" in text
