"""Speaker embeddings for voiceprints, from the built-in model or a catalog model.

An enrolled voiceprint remembers which model made it, in its ``engine`` field:
"resemblyzer" for the built-in model, or "catalog:<name>" for a speaker model added
in the admin app. A voiceprint is only ever compared with embeddings from the same
model, so the active model can change without breaking enrolled voices.
"""

from __future__ import annotations

import io
import threading
import wave

import numpy as np

SAMPLE_RATE = 16000
BUILTIN = "resemblyzer"
CATALOG_PREFIX = "catalog:"

_extractors: dict[str, object] = {}
_lock = threading.Lock()


def engine_for(provider: str, model: str) -> str:
    """The engine name to store on a new voiceprint for these settings."""
    if provider == "catalog_embedding" and model:
        return f"{CATALOG_PREFIX}{model}"
    return BUILTIN


def _extractor(model_name: str):
    """A sherpa-onnx extractor for a catalog speaker model, loaded once."""
    from src.services.speech_catalog import catalog_snapshot

    _family, snapshot, file = catalog_snapshot(model_name, "voiceprint")
    path = str(snapshot / str(file))
    with _lock:
        if path not in _extractors:
            import sherpa_onnx

            config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                model=path, num_threads=2
            )
            _extractors[path] = sherpa_onnx.SpeakerEmbeddingExtractor(config)
        return _extractors[path]


def release() -> None:
    with _lock:
        _extractors.clear()


def _wav_bytes(samples: np.ndarray) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())
    return buffer.getvalue()


def embed_samples(samples: np.ndarray, engine: str) -> np.ndarray | None:
    """A normalised embedding of 16 kHz mono float samples, or None on failure."""
    if engine.startswith(CATALOG_PREFIX):
        extractor = _extractor(engine[len(CATALOG_PREFIX) :])
        stream = extractor.create_stream()
        stream.accept_waveform(SAMPLE_RATE, samples.astype(np.float32))
        stream.input_finished()
        if not extractor.is_ready(stream):
            return None
        vec = np.asarray(extractor.compute(stream), dtype=np.float32)
        return vec / (np.linalg.norm(vec) + 1e-8)
    from src.ai.voiceprint import extract_embedding_resemblyzer

    return extract_embedding_resemblyzer(_wav_bytes(samples))


def embed_wav_bytes(audio_bytes: bytes, engine: str) -> np.ndarray | None:
    from src.ai.stt_parakeet import _to_pcm16k

    return embed_samples(_to_pcm16k(audio_bytes), engine)
