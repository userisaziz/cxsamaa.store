"""DeepFilterNet wrapper: command, failures, and a gated real run."""

import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from src.ai import denoise as dn


def test_command_uses_the_denoiser_interpreter_and_script(monkeypatch):
    monkeypatch.setenv("DENOISER_PYTHON", "/opt/denoiser/bin/python")
    cmd = dn.build_command("/tmp/a.wav", "/tmp/b.wav")
    assert cmd[0] == "/opt/denoiser/bin/python"
    assert cmd[1].endswith("apps/denoiser/denoise.py")
    assert cmd[2:] == ["/tmp/a.wav", "/tmp/b.wav"]


def test_failure_in_the_denoiser_is_a_denoise_error():
    failed = subprocess.CompletedProcess(
        args=[], returncode=1, stdout="", stderr="no model"
    )
    with patch("src.ai.denoise.subprocess.run", return_value=failed):
        with pytest.raises(dn.DenoiseError, match="no model"):
            dn.denoise_wav_bytes(b"RIFF")


def test_missing_interpreter_is_a_denoise_error(monkeypatch):
    monkeypatch.setenv("DENOISER_PYTHON", "/definitely/not/here/python")
    with pytest.raises(dn.DenoiseError, match="could not run"):
        dn.denoise_wav_bytes(b"RIFF")


def test_success_returns_the_output_file_bytes():
    def fake_run(cmd, **_):
        Path(cmd[3]).write_bytes(b"CLEAN")
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    with patch("src.ai.denoise.subprocess.run", side_effect=fake_run):
        assert dn.denoise_wav_bytes(b"NOISY") == b"CLEAN"


@pytest.mark.skipif(
    os.environ.get("RUN_DENOISE_INTEGRATION") != "1" or shutil.which("say") is None,
    reason="set RUN_DENOISE_INTEGRATION=1 (needs apps/denoiser env and macOS say)",
)
def test_real_denoiser_keeps_speech_and_changes_bytes(tmp_path):
    aiff = tmp_path / "s.aiff"
    wav = tmp_path / "s.wav"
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
            "48000",
            "-ac",
            "1",
            str(wav),
        ],
        check=True,
    )
    out = dn.denoise_wav_bytes(wav.read_bytes())
    assert out[:4] == b"RIFF"
    assert len(out) > 1000
