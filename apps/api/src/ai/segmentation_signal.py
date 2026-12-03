"""Extra hints about where one customer conversation ends and the next begins.

The base rules in ``segmenter.py`` look at silences and at greeting and farewell
words. A signal adds more evidence. It returns *hints*: positions between two
transcript segments where a new conversation probably starts. The segmenter
treats each hint like one of its own boundaries.

Two providers:
  pyannote_segmentation_3             Audio. Finds long pauses in speech activity and a
                                      new voice joining after a pause. Open models run
                                      through sherpa-onnx (pyannote segmentation-3.0 and
                                      CAM++), so no Hugging Face token is needed.
  sentence_transformers_multilingual  Text. Finds topic changes by comparing the
                                      meaning of the sentences before and after a gap,
                                      in many languages.

The detection rules are plain functions of their inputs so they can be tested
without any model.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass

import numpy as np

from src.ai.diarization_sherpa import Region

logger = logging.getLogger(__name__)

TOPIC_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
NEW_SPEAKER_MIN_GAP = (
    3.0  # seconds of quiet before a new voice counts as a new customer
)
NEW_SPEAKER_WINDOW = 10.0  # how soon after the gap the new voice must speak
TOPIC_MIN_GAP = 3.0  # a topic shift needs at least this much quiet between segments
TOPIC_WINDOW = 3  # segments compared on each side of a candidate boundary


@dataclass(frozen=True)
class Hint:
    """A boundary after transcript segment ``after_index``."""

    after_index: int
    reason: str
    score: float


def uncovered_seconds(start: float, end: float, regions: list[Region]) -> float:
    """Seconds inside [start, end] where none of the regions is speaking."""
    if end <= start:
        return 0.0
    clipped = sorted(
        (max(start, r.start), min(end, r.end))
        for r in regions
        if r.end > start and r.start < end
    )
    covered = 0.0
    cursor = start
    for a, b in clipped:
        a = max(a, cursor)
        if b > a:
            covered += b - a
            cursor = b
    return (end - start) - covered


def pause_hints(
    segments: list[dict], regions: list[Region], min_pause: float
) -> list[Hint]:
    """A boundary wherever speech activity stops for at least ``min_pause`` seconds."""
    hints = []
    for i in range(len(segments) - 1):
        quiet = uncovered_seconds(segments[i]["end"], segments[i + 1]["start"], regions)
        if quiet >= min_pause:
            hints.append(Hint(i, "pause", round(quiet, 1)))
    return hints


def new_speaker_hints(
    segments: list[dict],
    regions: list[Region],
    min_gap: float = NEW_SPEAKER_MIN_GAP,
    window: float = NEW_SPEAKER_WINDOW,
) -> list[Hint]:
    """A boundary where, after a quiet moment, a voice not heard so far in this
    conversation starts speaking. That is usually a new customer."""
    hints: list[Hint] = []
    conversation_start = segments[0]["start"] if segments else 0.0
    for i in range(len(segments) - 1):
        gap_start, gap_end = segments[i]["end"], segments[i + 1]["start"]
        if uncovered_seconds(gap_start, gap_end, regions) < min_gap:
            continue
        heard = {
            r.speaker
            for r in regions
            if r.start >= conversation_start and r.end <= gap_start + 0.01
        }
        arriving = {
            r.speaker for r in regions if gap_end - 0.01 <= r.start <= gap_end + window
        }
        new = arriving - heard
        if heard and new:
            hints.append(Hint(i, "new_speaker", float(len(new))))
            conversation_start = gap_end
    return hints


def topic_hints(
    segments: list[dict],
    embeddings: np.ndarray,
    threshold: float,
    window: int = TOPIC_WINDOW,
    min_gap: float = TOPIC_MIN_GAP,
) -> list[Hint]:
    """A boundary where the meaning before and after a gap differs.

    ``embeddings`` is one row per segment. Similarity is the cosine between the mean
    of the ``window`` segments before the gap and the ``window`` after it. A boundary
    needs similarity below ``threshold`` and at least ``min_gap`` seconds of quiet.
    """
    hints = []
    for i in range(len(segments) - 1):
        if segments[i + 1]["start"] - segments[i]["end"] < min_gap:
            continue
        before = embeddings[max(0, i - window + 1) : i + 1].mean(axis=0)
        after = embeddings[i + 1 : i + 1 + window].mean(axis=0)
        denom = float(np.linalg.norm(before) * np.linalg.norm(after))
        similarity = float(np.dot(before, after) / denom) if denom else 1.0
        if similarity < threshold:
            hints.append(Hint(i, "topic_shift", round(1.0 - similarity, 3)))
    return hints


# ----- providers -------------------------------------------------------------

_topic_model = None
_topic_lock = threading.Lock()


def _get_topic_model():
    global _topic_model
    with _topic_lock:
        if _topic_model is None:
            from sentence_transformers import SentenceTransformer

            _topic_model = SentenceTransformer(TOPIC_MODEL, device="cpu")
        return _topic_model


def release_models() -> None:
    """Free the topic model. The sherpa models are freed by diarization_sherpa."""
    global _topic_model
    with _topic_lock:
        _topic_model = None


def hints_from_audio(
    audio_bytes: bytes, segments: list[dict], min_pause: float
) -> list[Hint]:
    from src.ai.diarization_sherpa import diarize_wav_bytes

    regions = diarize_wav_bytes(audio_bytes)
    found = pause_hints(segments, regions, min_pause) + new_speaker_hints(
        segments, regions
    )
    return _merge(found)


def hints_from_text(segments: list[dict], threshold: float) -> list[Hint]:
    if len(segments) < 2:
        return []
    model = _get_topic_model()
    texts = [s.get("text", "") or " " for s in segments]
    embeddings = model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
    return topic_hints(segments, np.asarray(embeddings), threshold)


def _merge(hints: list[Hint]) -> list[Hint]:
    """One hint per position, keeping the strongest reason first."""
    by_index: dict[int, Hint] = {}
    for h in hints:
        if h.after_index not in by_index:
            by_index[h.after_index] = h
    return [by_index[i] for i in sorted(by_index)]
