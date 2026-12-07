"""Decide who the salesperson is from enrolled voiceprints.

After diarization, each speaker has turns. This builds a voice embedding for each
speaker from their own audio and compares it with the enrolled voiceprint of the
salesperson the recording belongs to. A clear match makes that speaker the
Salesperson and everyone else a Customer. An unclear result changes nothing, so
the text-based roles stand.

The thresholds come from ``voiceprint_matching`` (0.60 with a 0.05 margin). On
synthetic voices the same speaker scored 0.90 to 0.93 and different speakers 0.50
to 0.52, so the default separates them; tune it on real store audio.
"""

from __future__ import annotations

import io
import logging
import uuid
import wave

import numpy as np

from src.services.voiceprint_matching import DEFAULT_MARGIN, DEFAULT_THRESHOLD

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16000
MIN_SPAN = 0.5  # seconds; shorter turns carry too little voice
MAX_AUDIO = 40.0  # seconds of a speaker's audio used for one embedding


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom else 0.0


def spans_by_speaker(turns: list[dict]) -> dict[str, list[tuple[float, float]]]:
    out: dict[str, list[tuple[float, float]]] = {}
    for t in turns:
        if t["end_time"] - t["start_time"] >= MIN_SPAN:
            out.setdefault(t["speaker"], []).append((t["start_time"], t["end_time"]))
    return out


def _wav_bytes(samples: np.ndarray) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())
    return buffer.getvalue()


def speaker_embedding(
    pcm: np.ndarray, spans: list[tuple[float, float]], engine: str = "resemblyzer"
):
    """Embedding of a speaker's turn audio, or None if there is too little."""
    from src.ai.speaker_embedding import embed_wav_bytes

    pieces, total = [], 0.0
    for start, end in spans:
        piece = pcm[int(start * SAMPLE_RATE) : int(end * SAMPLE_RATE)]
        pieces.append(piece)
        total += len(piece) / SAMPLE_RATE
        if total >= MAX_AUDIO:
            break
    if total < MIN_SPAN:
        return None
    return embed_wav_bytes(_wav_bytes(np.concatenate(pieces)), engine)


def choose_salespeople(
    scores: dict[str, float],
    threshold: float = DEFAULT_THRESHOLD,
    margin: float = DEFAULT_MARGIN,
) -> set[str]:
    """The speakers who clearly sound like the enrolled voice.

    Every speaker at or above ``threshold`` counts, because one person can be split
    into two clusters. The match must also stand clear of the other speakers: the
    weakest match has to beat the strongest non-match by ``margin``. Otherwise the
    answer is an empty set and the text-based roles stand.
    """
    matches = {label: s for label, s in scores.items() if s >= threshold}
    if not matches:
        return set()
    others = [s for label, s in scores.items() if label not in matches]
    if others and min(matches.values()) - max(others) < margin:
        return set()
    return set(matches)


def roles_from_scores(
    scores: dict[str, float],
    speakers: list[str],
    threshold: float = DEFAULT_THRESHOLD,
) -> dict[str, dict]:
    """Role results in the shape the role stage stores, or an empty dict if unclear."""
    winners = choose_salespeople(scores, threshold)
    if not winners:
        return {}
    out = {}
    for label in speakers:
        score = scores.get(label)
        out[label] = {
            "role": "SALESPERSON" if label in winners else "CUSTOMER",
            "method": "Voiceprint",
            "confidence": round(float(score), 3) if score is not None else 0.5,
        }
    return out


def enrolled_voiceprints(salesperson_id: uuid.UUID) -> list[tuple[str, np.ndarray]]:
    from sqlalchemy import select

    from src.models.transcript import SpeakerVoiceprint
    from src.services.pipeline_settings import _sync_session_factory

    with _sync_session_factory()() as session:
        rows = (
            session.execute(
                select(SpeakerVoiceprint).where(
                    SpeakerVoiceprint.salesperson_id == salesperson_id,
                    SpeakerVoiceprint.status == "enrolled",
                )
            )
            .scalars()
            .all()
        )
    return [
        (r.engine or "resemblyzer", np.frombuffer(r.voiceprint_bytes, dtype=np.float32))
        for r in rows
        if r.voiceprint_bytes
    ]


def recording_salesperson_id(recording_id: str) -> uuid.UUID | None:
    """The salesperson a recording was uploaded for."""
    from src.models.recording import Recording
    from src.services.pipeline_settings import _sync_session_factory

    with _sync_session_factory()() as session:
        row = session.get(Recording, uuid.UUID(recording_id))
        return row.salesperson_id if row else None


def voiceprint_roles(recording_id: str, turns: list[dict]) -> dict[str, dict]:
    """Roles from voiceprints for this recording, or an empty dict when not decisive."""
    from src.ai.stt_parakeet import _to_pcm16k
    from src.storage.local import get_storage

    salesperson_id = recording_salesperson_id(recording_id)
    if salesperson_id is None:
        return {}
    prints = enrolled_voiceprints(salesperson_id)
    if not prints:
        return {}
    spans = spans_by_speaker(turns)
    if not spans:
        return {}
    pcm = _to_pcm16k(
        get_storage().download_sync(f"preprocessed/{recording_id}/audio.wav")
    )
    scores: dict[str, float] = {}
    for label, label_spans in spans.items():
        best = None
        # Each enrolled voiceprint is compared in the engine that made it.
        for engine in {e for e, _ in prints}:
            vec = speaker_embedding(pcm, label_spans, engine)
            if vec is None:
                continue
            for e, p in prints:
                if e == engine and p.shape == np.asarray(vec).shape:
                    s = cosine(np.asarray(vec), p)
                    best = s if best is None else max(best, s)
        if best is not None:
            scores[label] = best
    logger.info(
        "[%s] Voiceprint scores per speaker: %s",
        recording_id,
        {k: round(v, 2) for k, v in scores.items()},
    )
    speakers = sorted({t["speaker"] for t in turns})
    try:
        from src.services.pipeline_settings import get_run_settings_sync

        threshold = get_run_settings_sync(recording_id).voiceprint_match_threshold
    except Exception:  # noqa: BLE001
        threshold = DEFAULT_THRESHOLD
    return roles_from_scores(scores, speakers, threshold)
