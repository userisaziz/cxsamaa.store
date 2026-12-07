"""Run GGUF speech and diarizer models through the samaa-transcriber binary.

The binary (apps/transcriber) wraps transcribe.cpp, the engine Handy uses. It runs
in its own process, so a crash cannot take the worker down and all of its memory
returns when it exits. It uses the Apple GPU through Metal where there is one.

Build it once with ``cargo build --release`` in apps/transcriber, or point
``SAMAA_TRANSCRIBER`` at a built binary.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Optional

import numpy as np

from src.ai.stt_parakeet import _to_pcm16k

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_BINARY = ROOT / "transcriber" / "target" / "release" / "samaa-transcriber"
# Which quantisation to download when a repository offers several. Q8_0 is close
# to full quality at about a third of the size.
QUANT_PREFERENCE = ["Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "F16", "BF16", "F32"]
TIMEOUT_SECONDS = 600


class EngineError(Exception):
    """The transcriber binary is missing, crashed, or reported an error."""


def binary_path() -> Path:
    path = Path(os.environ.get("SAMAA_TRANSCRIBER", str(DEFAULT_BINARY)))
    if not path.exists():
        raise EngineError(
            f"The transcriber binary was not found at {path}. Build it with "
            "'cargo build --release' in apps/transcriber."
        )
    return path


def pick_quant_file(filenames: list[str]) -> str | None:
    """The preferred quantisation among a repository's GGUF files."""
    ggufs = [f for f in filenames if f.endswith(".gguf")]
    for quant in QUANT_PREFERENCE:
        for name in ggufs:
            if f"-{quant}." in name or name.endswith(f"{quant}.gguf"):
                return name
    return ggufs[0] if ggufs else None


def find_gguf(snapshot: Path, file: str | None = None) -> Path:
    if file and (snapshot / file).exists():
        return snapshot / file
    files = sorted(snapshot.rglob("*.gguf"))
    if not files:
        raise EngineError("No .gguf file in the downloaded model")
    return files[0]


def _write_wav(path: str, samples: np.ndarray) -> None:
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())


def _run(model: Path, audio_bytes: bytes, extra: list[str]) -> dict[str, Any]:
    samples = _to_pcm16k(audio_bytes)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        wav_path = tmp.name
    try:
        _write_wav(wav_path, samples)
        proc = subprocess.run(
            [str(binary_path()), "--model", str(model), "--audio", wav_path, *extra],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    finally:
        os.unlink(wav_path)
    try:
        out = json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise EngineError(
            f"The transcriber gave no result: {proc.stderr[-200:]}"
        ) from None
    if "error" in out:
        raise EngineError(out["error"])
    return out


def estimate_words(segments: list[dict]) -> list[dict]:
    """Spread each segment's words over its time by length. Confidence is unknown.

    Used for models that return text and segment times but no word times. The word
    times are approximate; callers mark the result as estimated.
    """
    words: list[dict] = []
    for seg in segments:
        tokens = seg["text"].split()
        if not tokens:
            continue
        weights = [len(t) + 1 for t in tokens]
        total = float(sum(weights))
        span = max(0.0, seg["end"] - seg["start"])
        cursor = seg["start"]
        for token, weight in zip(tokens, weights):
            end = cursor + span * weight / total
            words.append(
                {"word": token, "start": cursor, "end": end, "confidence": None}
            )
            cursor = end
    return words


def transcribe(
    audio_bytes: bytes,
    snapshot: Path,
    language: Optional[str] = None,
    file: str | None = None,
) -> dict[str, Any]:
    extra = ["--language", language] if language else []
    out = _run(find_gguf(snapshot, file), audio_bytes, extra)
    segments = [
        {"start": s["start"], "end": s["end"], "text": s["text"]}
        for s in out.get("segments", [])
        if s.get("text")
    ]
    duration = out.get("timings", {}).get("audio_seconds", 0.0)
    if not segments and out.get("text"):
        segments = [{"start": 0.0, "end": duration, "text": out["text"]}]
    words = [
        {
            "word": w["word"],
            "start": w["start"],
            "end": w["end"],
            "confidence": w["confidence"],
        }
        for w in out.get("words", [])
        if w.get("word")
    ]
    timing = "model" if words else "estimated"
    if not words:
        words = estimate_words(segments)
    return {"timing": timing, "segments": segments, "words": words}


def diarize(
    audio_bytes: bytes, snapshot: Path, file: str | None = None
) -> list[dict[str, Any]]:
    """Speaker turns from a GGUF diarizer such as Sortformer.

    Used by the "catalog_diarizer" provider: any diarizer GGUF added to the catalog
    works without a code change. Sortformer separated two voices in about 1 second.
    """
    out = _run(find_gguf(snapshot, file), audio_bytes, [])
    if out.get("mode") != "diarize":
        raise EngineError("This model does not do diarization")
    return [
        {"start": t["start"], "end": t["end"], "speaker": f"SPEAKER_{t['speaker']}"}
        for t in out.get("turns", [])
    ]


def vad(
    audio_bytes: bytes,
    snapshot: Path,
    file: str | None = None,
    params: dict | None = None,
) -> list[dict[str, float]]:
    """Speech regions from a GGUF voice-detection model such as Silero.

    ``params`` takes the same keys as the Silero path: threshold,
    min_speech_duration_ms, min_silence_duration_ms and speech_pad_ms.
    """
    params = params or {}
    flags = {
        "threshold": "--vad-threshold",
        "min_speech_duration_ms": "--vad-min-speech-ms",
        "min_silence_duration_ms": "--vad-min-silence-ms",
        "speech_pad_ms": "--vad-pad-ms",
    }
    extra: list[str] = []
    for key, flag in flags.items():
        if params.get(key) is not None:
            extra += [flag, str(params[key])]
    out = _run(find_gguf(snapshot, file), audio_bytes, extra)
    if out.get("mode") != "vad":
        raise EngineError("This model does not do voice detection")
    return [
        {"start": float(s["start"]), "end": float(s["end"])}
        for s in out.get("segments", [])
    ]
