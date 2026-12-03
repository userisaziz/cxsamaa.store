"""faster-whisper STT provider: open source, runs locally (decision D27, D28).

Same output contract as the other STT providers:
    {"segments": [{"start", "end", "text"}],
     "words":    [{"word", "start", "end", "confidence"}]}

The model is loaded once per process per (size, device, compute type) and
reused. Loading is slow, so it must not happen per chunk.
"""

from __future__ import annotations

import logging
import os
import tempfile
import threading
from typing import Any, Optional

logger = logging.getLogger(__name__)

_models: dict[tuple[str, str, str], Any] = {}
_lock = threading.Lock()


def get_model(model_size: str, device: str, compute_type: str):
    """Return the cached WhisperModel, loading it on first use."""
    key = (model_size, device, compute_type)
    with _lock:
        if key not in _models:
            from faster_whisper import WhisperModel

            logger.info(
                "Loading faster-whisper model=%s device=%s compute=%s",
                model_size,
                device,
                compute_type,
            )
            _models[key] = WhisperModel(
                model_size, device=device, compute_type=compute_type
            )
        return _models[key]


def _suffix(filename: str) -> str:
    _, ext = os.path.splitext(filename or "")
    return ext or ".wav"


def parse_result(segments, language: Optional[str] = None) -> dict[str, Any]:
    """Convert faster-whisper segment objects to the shared contract."""
    out_segments: list[dict] = []
    out_words: list[dict] = []
    for seg in segments:
        text = (seg.text or "").strip()
        if text:
            out_segments.append(
                {"start": float(seg.start), "end": float(seg.end), "text": text}
            )
        for w in seg.words or []:
            word = (w.word or "").strip()
            if word:
                out_words.append(
                    {
                        "word": word,
                        "start": float(w.start),
                        "end": float(w.end),
                        "confidence": float(w.probability),
                    }
                )
    return {"segments": out_segments, "words": out_words}


def transcribe_audio_faster_whisper(
    audio_bytes: bytes,
    filename: str = "audio.wav",
    *,
    model_size: str = "base",
    device: str = "cpu",
    compute_type: str = "int8",
    language: Optional[str] = None,
    beam_size: int = 5,
    initial_prompt: Optional[str] = None,
) -> dict[str, Any]:
    """Transcribe audio bytes with a local faster-whisper model."""
    model = get_model(model_size, device, compute_type)
    with tempfile.NamedTemporaryFile(suffix=_suffix(filename), delete=False) as tmp:
        tmp.write(audio_bytes)
        path = tmp.name
    try:
        segments, _info = model.transcribe(
            path,
            language=language,
            beam_size=beam_size,
            initial_prompt=initial_prompt or None,
            word_timestamps=True,
            vad_filter=False,  # VAD already ran in preprocessing
        )
        return parse_result(segments)
    finally:
        os.unlink(path)
