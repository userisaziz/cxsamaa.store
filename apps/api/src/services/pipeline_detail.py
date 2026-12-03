"""Everything the admin needs to see how one recording moved through the pipeline.

Assembles, from stored data only: the VAD speech regions and chunk boundaries
(preprocessing), the speaker turns with their roles (diarization and role
classification), the words with confidence (transcription), and per-speaker
totals. Nothing here calls a model.
"""

from __future__ import annotations

import uuid
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.recording import Recording
from src.models.transcript import SpeakerRole, TranscriptSegment, WordTranscript

MAX_WORDS = 20000

ROLE_NAMES = {"SALESPERSON": "Salesperson", "CUSTOMER": "Customer"}


def _role_name(label: str | None) -> str | None:
    if not label:
        return None
    return ROLE_NAMES.get(label.upper(), label.replace("_", " ").title())


def _vad(manifest: dict, duration: float) -> list[dict]:
    out = []
    for seg in manifest.get("vad_speech_segments") or []:
        start = max(0.0, float(seg.get("start", 0.0)))
        end = min(duration, float(seg.get("end", start)))
        if end > start:
            out.append({"start": round(start, 3), "end": round(end, 3)})
    return out


def _chunks(manifest: dict) -> list[dict]:
    return [
        {
            "index": int(c.get("index", i)),
            "start": round(float(c.get("start_ms", 0)) / 1000, 3),
            "end": round(float(c.get("end_ms", 0)) / 1000, 3),
        }
        for i, c in enumerate(manifest.get("chunks") or [])
    ]


async def build_pipeline_detail(
    db: AsyncSession, recording_id: uuid.UUID
) -> dict | None:
    rec = (
        await db.execute(select(Recording).where(Recording.id == recording_id))
    ).scalar_one_or_none()
    if rec is None:
        return None

    manifest = rec.chunk_manifest or {}
    segments = (
        await db.execute(
            select(TranscriptSegment)
            .where(TranscriptSegment.recording_id == recording_id)
            .order_by(TranscriptSegment.start_time)
        )
    ).scalars().all()
    words = (
        await db.execute(
            select(WordTranscript)
            .where(WordTranscript.recording_id == recording_id)
            .order_by(WordTranscript.start_time)
            .limit(MAX_WORDS)
        )
    ).scalars().all()
    roles = (
        await db.execute(
            select(SpeakerRole).where(SpeakerRole.recording_id == recording_id)
        )
    ).scalars().all()

    role_of = {r.speaker_label: r.role_label for r in roles}
    confidence_of = {r.speaker_label: r.confidence for r in roles}

    words_by_speaker: dict[str, list[WordTranscript]] = defaultdict(list)
    for w in words:
        words_by_speaker[w.speaker_label].append(w)

    last_end = max([s.end_time for s in segments] + [0.0])
    duration = max(float(manifest.get("duration_ms") or 0) / 1000, last_end)

    turns = []
    for s in segments:
        turn_words = [
            w
            for w in words_by_speaker.get(s.speaker_label, [])
            if s.start_time - 0.01 <= w.start_time and w.end_time <= s.end_time + 0.01
        ]
        turns.append(
            {
                "id": str(s.id),
                "speaker": s.speaker_label,
                "role": _role_name(role_of.get(s.speaker_label)),
                "start": round(s.start_time, 3),
                "end": round(s.end_time, 3),
                "text": s.text,
                "words": [
                    {
                        "word": w.word,
                        "start": round(w.start_time, 3),
                        "end": round(w.end_time, 3),
                        "confidence": (
                            round(w.confidence, 3) if w.confidence is not None else None
                        ),
                    }
                    for w in turn_words
                ],
            }
        )

    speakers = []
    talk_total = sum(t["end"] - t["start"] for t in turns) or 1.0
    for label in dict.fromkeys(s.speaker_label for s in segments):
        own = [t for t in turns if t["speaker"] == label]
        talk = sum(t["end"] - t["start"] for t in own)
        confs = [
            w["confidence"]
            for t in own
            for w in t["words"]
            if w["confidence"] is not None
        ]
        speakers.append(
            {
                "label": label,
                "role": _role_name(role_of.get(label)),
                "role_confidence": confidence_of.get(label),
                "talk_seconds": round(talk, 2),
                "talk_share": round(talk / talk_total, 3),
                "turns": len(own),
                "words": sum(len(t["words"]) for t in own),
                "avg_confidence": round(sum(confs) / len(confs), 3) if confs else None,
            }
        )

    vad = _vad(manifest, duration)
    speech_seconds = sum(v["end"] - v["start"] for v in vad)
    settings_version = (rec.pipeline_state or {}).get("settings_version")

    return {
        "recording_id": str(recording_id),
        "status": getattr(rec.status, "value", str(rec.status)),
        "duration_seconds": round(duration, 3),
        "settings_version": settings_version,
        "preprocess": {
            "needs_chunking": bool(manifest.get("needs_chunking", False)),
            "chunks": _chunks(manifest),
            "vad_segments": vad,
            "speech_seconds": round(speech_seconds, 2),
            "speech_ratio": round(speech_seconds / duration, 3) if duration else None,
        },
        "speakers": speakers,
        "turns": turns,
        "word_count": len(words),
        "words_truncated": len(words) >= MAX_WORDS,
    }
