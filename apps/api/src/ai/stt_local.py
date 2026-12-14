"""Run any speech model the admin has added to the catalog.

The catalog row names the model and its family. The family picks the loader:
faster-whisper for whisper exports, and sherpa-onnx for transducer, Moonshine and
Canary models. Output has the same segments and words as every other engine.
"""

from __future__ import annotations

import glob
import threading
from pathlib import Path
from typing import Any, Optional

from src.ai.stt_parakeet import _to_pcm16k, group_words, split_segments

_cache: dict[str, Any] = {}
_lock = threading.Lock()


def _model_row(name: str):
    from sqlalchemy import select

    from src.models.model_catalog import SpeechModel
    from src.services.pipeline_settings import _sync_session_factory

    with _sync_session_factory()() as session:
        row = session.execute(
            select(SpeechModel).where(SpeechModel.name == name)
        ).scalar_one_or_none()
        if row is None or row.kind != "stt":
            raise LookupError(f"Speech model '{name}' is not in the catalog")
        if row.status != "ready":
            raise RuntimeError(f"Speech model '{name}' is not ready ({row.status})")
        return row.family, row.source_repo


def _file(snapshot: Path, pattern: str) -> str:
    """First matching file, preferring the int8 build when both exist."""
    matches = sorted(glob.glob(str(snapshot / "**" / pattern), recursive=True))
    if not matches:
        raise RuntimeError(f"Missing {pattern} in the model files")
    int8 = [m for m in matches if "int8" in Path(m).name]
    return (int8 or matches)[0]


def _snapshot(source_repo: str) -> Path:
    from src.services.speech_catalog import snapshot_path

    snap = snapshot_path(source_repo)
    if snap is None:
        raise RuntimeError(f"{source_repo} is not downloaded")
    return snap


def _load(name: str):
    with _lock:
        if name in _cache:
            return _cache[name]
        family, repo = _model_row(name)
        snap = _snapshot(repo)
        if family == "gguf":
            # Runs in its own process on every call; nothing is kept in memory here.
            _cache[name] = (family, snap)
            return _cache[name]
        if family == "whisper":
            from faster_whisper import WhisperModel

            model = WhisperModel(str(snap), device="cpu", compute_type="int8")
        else:
            import sherpa_onnx

            if family == "transducer":
                model = sherpa_onnx.OfflineRecognizer.from_transducer(
                    encoder=_file(snap, "encoder*.onnx"),
                    decoder=_file(snap, "decoder*.onnx"),
                    joiner=_file(snap, "joiner*.onnx"),
                    tokens=_file(snap, "tokens.txt"),
                    model_type="nemo_transducer",
                    num_threads=4,
                )
            elif family == "moonshine":
                model = sherpa_onnx.OfflineRecognizer.from_moonshine(
                    preprocessor=_file(snap, "preprocess.onnx"),
                    encoder=_file(snap, "encode*.onnx"),
                    uncached_decoder=_file(snap, "uncached_decode*.onnx"),
                    cached_decoder=_file(snap, "cached_decode*.onnx"),
                    tokens=_file(snap, "tokens.txt"),
                    num_threads=4,
                )
            elif family == "canary":
                model = sherpa_onnx.OfflineRecognizer.from_nemo_canary(
                    encoder=_file(snap, "encoder*.onnx"),
                    decoder=_file(snap, "decoder*.onnx"),
                    tokens=_file(snap, "tokens.txt"),
                    num_threads=4,
                )
            else:
                raise RuntimeError(f"Unknown family '{family}'")
        _cache[name] = (family, model)
        return _cache[name]


def release_cache() -> None:
    """Drop loaded models (called when a run finishes, to free memory)."""
    with _lock:
        _cache.clear()


def transcribe_local(
    audio_bytes: bytes,
    filename: str = "audio.wav",
    *,
    name: str,
    language: Optional[str] = None,
) -> dict[str, Any]:
    """Transcribe with the catalog speech model called ``name``."""
    family, model = _load(name)
    if family == "gguf":
        from src.ai import gguf_engine
        from src.services.speech_catalog import catalog_snapshot

        _family, snapshot, file = catalog_snapshot(name, "stt")
        return gguf_engine.transcribe(audio_bytes, snapshot, language, file)
    if family == "whisper":
        import os
        import tempfile

        from src.ai.stt_faster_whisper import parse_result

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp.write(audio_bytes)
            path = tmp.name
        try:
            segments, _info = model.transcribe(
                path, language=language, word_timestamps=True
            )
            return parse_result(segments)
        finally:
            os.unlink(path)

    samples = _to_pcm16k(audio_bytes)
    duration = len(samples) / 16000
    stream = model.create_stream()
    stream.accept_waveform(16000, samples)
    model.decode_streams([stream])
    result = stream.result
    tokens = list(result.tokens or [])
    times = [float(t) for t in (result.timestamps or [])]
    raw = getattr(result, "ys_log_probs", None)
    logprobs = list(raw) if raw and len(raw) == len(tokens) else None
    # Some models (Moonshine) return text without token times. Spread the tokens
    # evenly over the audio and say so, rather than failing the run.
    timing = "model" if len(times) == len(tokens) and tokens else "estimated"
    if timing == "estimated":
        times = [duration * i / max(1, len(tokens)) for i in range(len(tokens))]
    words = group_words(tokens, times, logprobs, duration)
    return {
        "timing": timing,
        "segments": split_segments(words),
        "words": [
            {
                "word": w["word"],
                "start": w["start"],
                "end": w["end"],
                "confidence": w["confidence"],
            }
            for w in words
        ],
    }
