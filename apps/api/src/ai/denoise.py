"""DeepFilterNet noise suppression, run in the isolated denoiser environment.

DeepFilterNet needs numpy below 2.0, which conflicts with this project's ML
extra (decision D37). So it runs as a subprocess using the denoiser project's
own Python. Set DENOISER_PYTHON to that interpreter, or leave it unset to use
apps/denoiser/.venv/bin/python.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
DENOISE_SCRIPT = REPO_ROOT / "apps" / "denoiser" / "denoise.py"
DEFAULT_PYTHON = REPO_ROOT / "apps" / "denoiser" / ".venv" / "bin" / "python"
TIMEOUT_SECONDS = 600


class DenoiseError(RuntimeError):
    pass


def denoiser_python() -> str:
    return os.environ.get("DENOISER_PYTHON") or str(DEFAULT_PYTHON)


def build_command(src: str, dst: str) -> list[str]:
    return [denoiser_python(), str(DENOISE_SCRIPT), src, dst]


def denoise_wav_bytes(audio: bytes) -> bytes:
    """Return the denoised WAV bytes. Raises DenoiseError if the denoiser fails."""
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in.wav")
        dst = os.path.join(tmp, "out.wav")
        Path(src).write_bytes(audio)
        try:
            result = subprocess.run(
                build_command(src, dst),
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SECONDS,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise DenoiseError(f"Denoiser could not run: {exc}") from exc
        if result.returncode != 0 or not os.path.exists(dst):
            raise DenoiseError(f"Denoiser failed: {result.stderr.strip()[:300]}")
        return Path(dst).read_bytes()
