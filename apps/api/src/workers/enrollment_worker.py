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


def compute_enrollment_sync(voiceprint_id: str) -> str:
    """Download samples, extract embeddings, store the voiceprint. Returns status."""
    import uuid

    from src.ai.voiceprint import extract_embedding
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
                vec = extract_embedding(audio, engine=vp.engine)
                if vec is not None:
                    vectors.append(np.asarray(vec, dtype=np.float32))
            if not vectors:
                raise RuntimeError("No usable embeddings from the samples")
            mean = average_embedding(vectors)
            vp.voiceprint_bytes = mean.tobytes()
            vp.status = "enrolled"
            vp.sample_count = len(vectors)
        except Exception as exc:  # noqa: BLE001 - recorded on the row, not raised
            logger.error("Enrollment %s failed: %s", voiceprint_id, exc)
            vp.status = "failed"
            vp.notes = f"failed: {exc}"
        session.commit()
        return vp.status


@app.task(bind=True, max_retries=2, acks_late=True)
def enroll_voiceprint(self, voiceprint_id: str) -> str:
    return compute_enrollment_sync(voiceprint_id)
