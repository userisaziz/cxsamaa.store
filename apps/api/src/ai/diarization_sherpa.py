"""Speaker segmentation and clustering with sherpa-onnx (open models, no token).

Uses the pyannote segmentation-3.0 ONNX model to find speech and speaker changes,
and the 3D-Speaker CAM++ model to embed and cluster the speakers. Output is a
list of speech regions, each with a speaker number, in seconds.

Both model files live in ``apps/api/models/diarization``. Fetch them ahead of time
with ``python -m src.ai.model_downloads``; this module never downloads.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "diarization"
SEGMENTATION_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
    "speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2"
)
EMBEDDING_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
    "speaker-recongition-models/3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx"
)
SEGMENTATION_FILE = MODEL_DIR / "sherpa-onnx-pyannote-segmentation-3-0" / "model.onnx"
EMBEDDING_FILE = MODEL_DIR / "campplus.onnx"
SAMPLE_RATE = 16000
# Clustering distance threshold. On synthetic test voices 0.4 to 0.6 gave the
# right speaker count on every recording; 0.7 and above merged two customers and
# 0.9 merged two similar voices. Check it on real store audio.
DEFAULT_THRESHOLD = 0.5

_lock = threading.Lock()
_engine = None
_extractor = None
MIN_EMBED_SECONDS = 0.5


@dataclass(frozen=True)
class Region:
    start: float
    end: float
    speaker: int


def ensure_models() -> None:
    """Check both model files are on disk. They are fetched ahead of time, never here."""
    from src.ai.model_downloads import require

    require(SEGMENTATION_FILE)
    require(EMBEDDING_FILE)


def _get_engine(num_speakers: int, threshold: float):
    """Build the sherpa pipeline. Cached per settings; building loads two models."""
    global _engine
    import sherpa_onnx

    key = (num_speakers, round(threshold, 3))
    with _lock:
        if _engine is not None and _engine[0] == key:
            return _engine[1]
        ensure_models()
        config = sherpa_onnx.OfflineSpeakerDiarizationConfig(
            segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
                pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(
                    model=str(SEGMENTATION_FILE)
                ),
                num_threads=2,
            ),
            embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                model=str(EMBEDDING_FILE), num_threads=2
            ),
            clustering=sherpa_onnx.FastClusteringConfig(
                num_clusters=num_speakers, threshold=threshold
            ),
            min_duration_on=0.3,
            min_duration_off=0.5,
        )
        engine = sherpa_onnx.OfflineSpeakerDiarization(config)
        _engine = (key, engine)
        return engine


def release() -> None:
    """Drop the loaded models to free memory."""
    global _engine, _extractor
    with _lock:
        _engine = None
        _extractor = None


def diarize_samples(
    samples, *, num_speakers: int = -1, threshold: float = DEFAULT_THRESHOLD
) -> list[Region]:
    """Speech regions with speaker numbers for 16 kHz mono float32 samples.

    ``num_speakers`` of -1 lets the clustering decide, using ``threshold``
    (higher merges more voices into one speaker).
    """
    engine = _get_engine(num_speakers, threshold)
    result = engine.process(samples).sort_by_start_time()
    return [Region(float(r.start), float(r.end), int(r.speaker)) for r in result]


def diarize_wav_bytes(audio_bytes: bytes, **kwargs) -> list[Region]:
    """Decode any audio to 16 kHz mono with ffmpeg, then diarize it."""
    from src.ai.stt_parakeet import _to_pcm16k

    return diarize_samples(_to_pcm16k(audio_bytes), **kwargs)


def _get_extractor():
    """Speaker embedding model, shared by every call. Loaded once."""
    global _extractor
    import sherpa_onnx

    with _lock:
        if _extractor is None:
            ensure_models()
            _extractor = sherpa_onnx.SpeakerEmbeddingExtractor(
                sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                    model=str(EMBEDDING_FILE), num_threads=2
                )
            )
        return _extractor


def speaker_embeddings(samples, regions: list[Region]) -> dict[int, list[float]]:
    """One voice vector per speaker, from all of that speaker's speech in the audio.

    A speaker with under half a second of speech gets no vector. The vectors let
    separately diarized chunks be matched, so one person keeps one label.
    """
    import numpy as np

    extractor = _get_extractor()
    by_speaker: dict[int, list] = {}
    for region in regions:
        piece = samples[int(region.start * SAMPLE_RATE) : int(region.end * SAMPLE_RATE)]
        by_speaker.setdefault(region.speaker, []).append(piece)

    vectors: dict[int, list[float]] = {}
    for speaker, pieces in by_speaker.items():
        audio = np.concatenate(pieces)
        if len(audio) < MIN_EMBED_SECONDS * SAMPLE_RATE:
            continue
        stream = extractor.create_stream()
        stream.accept_waveform(SAMPLE_RATE, audio)
        stream.input_finished()
        if extractor.is_ready(stream):
            vectors[speaker] = [float(x) for x in extractor.compute(stream)]
    return vectors


def diarize_segments(
    audio_bytes: bytes, *, return_embeddings: bool = False, **kwargs
) -> list[dict]:
    """Speaker segments as ``{start, end, speaker, [embedding]}`` dicts.

    Speaker names are ``SPEAKER_<n>``, the same shape the pyannote engine returns,
    so the rest of the pipeline treats both alike.
    """
    from src.ai.stt_parakeet import _to_pcm16k

    ensure_models()  # fail on a missing model before spending time decoding
    samples = _to_pcm16k(audio_bytes)
    regions = diarize_samples(samples, **kwargs)
    vectors = speaker_embeddings(samples, regions) if return_embeddings else {}
    segments = []
    for region in regions:
        segment = {
            "start": round(region.start, 3),
            "end": round(region.end, 3),
            "speaker": f"SPEAKER_{region.speaker}",
        }
        if region.speaker in vectors:
            segment["embedding"] = vectors[region.speaker]
        segments.append(segment)
    return segments
