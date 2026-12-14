"""Compute a voiceprint from enrollment samples (runs as a Celery task)."""

from __future__ import annotations

import logging

import numpy as np

from src.workers.celery_app import app

logger = logging.getLogger(__name__)


def average_embedding(vectors: list[np.ndarray]) -> np.ndarray:
    """Mean of L2-normalised sample embeddings, normalised again."""
    if not vectors:
        raise ValueError("No embeddings to average")
    stacked = np.stack([v / (np.linalg.norm(v) or 1.0) for v in vectors])
    mean = stacked.mean(axis=0)
    return (mean / (np.linalg.norm(mean) or 1.0)).astype(np.float32)


# Each sample must sound like the average of all samples. Measured on synthetic
# voices: one speaker stays at 0.96 or above, a different voice among five drops to
# about 0.68, and two mixed voices give 0.79 to 0.92. Tune it on real recordings.
MIN_SAMPLE_CONSISTENCY = 0.85


def consistency_check(
    vectors: list, minimum: float = MIN_SAMPLE_CONSISTENCY
) -> tuple[bool, list[float]]:
    """Whether every sample is close to the average voice, and each sample's score."""
    stack = np.asarray(vectors, dtype=np.float32)
    mean = stack.mean(axis=0)
    norm = np.linalg.norm(mean)
    scores = [
        float(np.dot(v, mean) / (np.linalg.norm(v) * norm)) if norm else 0.0
        for v in stack
    ]
    return all(s >= minimum for s in scores), scores


def _min_consistency() -> float:
    try:
        from src.services.pipeline_settings import get_active_snapshot_sync

        return get_active_snapshot_sync()[1].voiceprint_min_consistency
    except Exception:  # noqa: BLE001 - fall back to the default
        return MIN_SAMPLE_CONSISTENCY


def compute_enrollment_sync(voiceprint_id: str) -> str:
    """Download samples, extract embeddings, store the voiceprint. Returns status."""
    import uuid

    from src.ai.speaker_embedding import embed_wav_bytes
    from src.models.transcript import SpeakerVoiceprint
    from src.services.enrollment import sample_keys_of
    from src.services.pipeline_settings import _sync_session_factory
    from src.storage.local import get_storage

    storage = get_storage()
    with _sync_session_factory()() as session:
        vp = session.get(SpeakerVoiceprint, uuid.UUID(voiceprint_id))
        if vp is None:
            raise LookupError(f"Voiceprint {voiceprint_id} not found")
        try:
            vectors = []
            for key in sample_keys_of(vp):
                audio = storage.download_sync(key)
                vec = embed_wav_bytes(audio, vp.engine)
                if vec is not None:
                    vectors.append(np.asarray(vec, dtype=np.float32))
            if not vectors:
                raise RuntimeError("No usable embeddings from the samples")
            minimum = _min_consistency()
            consistent, scores = consistency_check(vectors, minimum)
            if not consistent:
                odd = [
                    i + 1 for i, s in enumerate(scores) if s < minimum
                ]
                raise RuntimeError(
                    "The samples do not sound like one person "
                    f"(sample {', '.join(map(str, odd))} differs). "
                    "Record every sample in your own voice."
                )
            mean = average_embedding(vectors)
            vp.voiceprint_bytes = mean.tobytes()
            vp.status = "enrolled"
            vp.sample_count = len(vectors)
        except Exception as exc:  # noqa: BLE001 - recorded on the row, not raised
            logger.error("Enrollment %s failed: %s", voiceprint_id, exc)
            vp.status = "failed"
            # Keep the sample keys in notes so a retry can still find the audio.
            kept = "\n".join(sample_keys_of(vp))
            vp.notes = "\n".join(x for x in (kept, f"error: {exc}") if x)
        session.commit()
        return vp.status


@app.task(bind=True, max_retries=2, acks_late=True)
def enroll_voiceprint(self, voiceprint_id: str) -> str:
    return compute_enrollment_sync(voiceprint_id)
