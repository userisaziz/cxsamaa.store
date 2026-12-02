"""MLX Whisper STT provider: open source (MIT), runs on the Apple GPU via Metal.

On Apple Silicon (M1/M2/M3) this uses the unified-memory GPU. faster-whisper
(CTranslate2) has no Metal backend, so it runs on the CPU there.

Same output contract as the other STT providers:
    {"segments": [{"start", "end", "text"}],
     "words":    [{"word", "start", "end", "confidence"}]}
"""

from __future__ import annotations

import os
import tempfile
from typing import Any, Optional

# Admin-facing model size -> MLX community weights on Hugging Face.
MLX_MODEL_REPOS: dict[str, str] = {
    "tiny": "mlx-community/whisper-tiny",
    "base": "mlx-community/whisper-base-mlx",
    "small": "mlx-community/whisper-small-mlx",
    "medium": "mlx-community/whisper-medium-mlx",
    "large-v3": "mlx-community/whisper-large-v3-mlx",
}


def model_repo(model_size: str) -> str:
    try:
        return MLX_MODEL_REPOS[model_size]
    except KeyError as exc:
        raise ValueError(
            f"Unknown MLX Whisper model '{model_size}'. "
            f"Known: {sorted(MLX_MODEL_REPOS)}"
        ) from exc


def parse_result(result: dict[str, Any]) -> dict[str, Any]:
    """Convert an mlx_whisper.transcribe() result to the shared contract."""
    segments_out: list[dict] = []
    words_out: list[dict] = []
    for seg in result.get("segments", []):
        text = (seg.get("text") or "").strip()
        if text:
            segments_out.append(
                {"start": float(seg["start"]), "end": float(seg["end"]), "text": text}
            )
        for w in seg.get("words") or []:
            word = (w.get("word") or "").strip()
            if word:
                words_out.append(
                    {
                        "word": word,
                        "start": float(w["start"]),
                        "end": float(w["end"]),
                        "confidence": float(w.get("probability", 0.0)),
                    }
                )
    return {"segments": segments_out, "words": words_out}


def transcribe_audio_mlx_whisper(
    audio_bytes: bytes,
    filename: str = "audio.wav",
    *,
    model_size: str = "base",
    language: Optional[str] = None,
) -> dict[str, Any]:
    """Transcribe audio bytes on the Apple GPU with MLX Whisper."""
    import mlx_whisper

    _, ext = os.path.splitext(filename or "")
    with tempfile.NamedTemporaryFile(suffix=ext or ".wav", delete=False) as tmp:
        tmp.write(audio_bytes)
        path = tmp.name
    try:
        result = mlx_whisper.transcribe(
            path,
            path_or_hf_repo=model_repo(model_size),
            language=language,
            word_timestamps=True,
        )
        return parse_result(result)
    finally:
        os.unlink(path)
