"""Speaker voiceprints from open sherpa-onnx models (CPU, no token, no PyTorch).

Two models: 3D-Speaker ERes2NetV2 and WeSpeaker ResNet293. Each downloads once
into ``apps/api/models/voiceprint`` ahead of time
(``python -m src.ai.model_downloads``). This module never downloads. A vector from one model cannot be compared
with a vector from another, so a stored voiceprint keeps the name of its model.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "voiceprint"
SAMPLE_RATE = 16000
MIN_SECONDS = 0.5

# engine name -> model file. The engine name is what a voiceprint row stores.
MODELS: dict[str, str] = {
    "3dspeaker_eres2netv2": "3dspeaker_speech_eres2netv2_sv_zh-cn_16k-common.onnx",
    "wespeaker_resnet293": "wespeaker_en_voxceleb_resnet293_LM.onnx",
}

_lock = threading.Lock()
_extractors: dict[str, object] = {}


def _get_extractor(engine: str):
    import sherpa_onnx

    with _lock:
        if engine not in _extractors:
            from src.ai.model_downloads import require

            path = require(MODEL_DIR / MODELS[engine])
            _extractors[engine] = sherpa_onnx.SpeakerEmbeddingExtractor(
                sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(path), num_threads=2)
            )
        return _extractors[engine]


def release() -> None:
    """Drop the loaded models to free memory."""
    with _lock:
        _extractors.clear()


def extract_embedding_sherpa(audio_bytes: bytes, engine: str) -> np.ndarray | None:
    """Unit-length voice vector for the audio, or None if it is too short or fails."""
    if engine not in MODELS:
        raise KeyError(f"Unknown sherpa voiceprint engine: {engine}")
    try:
        from src.ai.stt_parakeet import _to_pcm16k

        samples = _to_pcm16k(audio_bytes)
        if len(samples) < MIN_SECONDS * SAMPLE_RATE:
            logger.warning("Audio too short for a voiceprint (%d samples)", len(samples))
            return None
        extractor = _get_extractor(engine)
        stream = extractor.create_stream()
        stream.accept_waveform(SAMPLE_RATE, samples)
        stream.input_finished()
        if not extractor.is_ready(stream):
            return None
        vec = np.asarray(extractor.compute(stream), dtype=np.float32)
        return vec / (np.linalg.norm(vec) + 1e-8)
    except Exception as exc:  # noqa: BLE001 - callers treat None as "no embedding"
        logger.error("%s embedding extraction failed: %s", engine, exc)
        return None
