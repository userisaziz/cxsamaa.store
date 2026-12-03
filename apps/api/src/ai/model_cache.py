"""Release speech and language models held in memory after a pipeline run.

Whisper, Parakeet and the voice-activity model are loaded once and then kept,
so the next run starts fast. That keeps about 1.3 GB resident in the worker.
``release_models`` drops those caches so a finished run gives memory back. The
next run loads what it needs again, which costs a few seconds.
"""

from __future__ import annotations

import gc
import logging

logger = logging.getLogger(__name__)


def release_models() -> None:
    """Drop every cached model in this process and free its memory."""
    released: list[str] = []

    from src.ai import stt_faster_whisper

    if stt_faster_whisper._models:
        stt_faster_whisper._models.clear()
        released.append("faster-whisper")

    from src.ai import stt_parakeet

    if stt_parakeet._recognizer is not None:
        stt_parakeet._recognizer = None
        released.append("parakeet")

    from src.ai import stt_local

    if stt_local._cache:
        stt_local.release_cache()
        released.append("catalog speech models")

    from src.ai import diarization_sherpa, segmentation_signal

    diarization_sherpa.release()
    from src.ai import voiceprint_sherpa

    voiceprint_sherpa.release()
    from src.ai import diarization_sortformer

    diarization_sortformer.release()
    segmentation_signal.release_models()

    gc.collect()
    if released:
        logger.info("Released models after run: %s", ", ".join(released))
