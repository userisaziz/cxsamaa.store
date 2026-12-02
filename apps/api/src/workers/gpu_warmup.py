"""Keep local models loaded in a long-lived GPU worker (diagram: "models stay warm").

Each Celery child process loads the configured models once, when it starts,
and keeps them for its life. Loading per stage would cost seconds each time.
"""

from __future__ import annotations

import logging
from typing import Callable

from src.pipeline_config.settings import PipelineSettings

logger = logging.getLogger(__name__)


def models_to_warm(active: PipelineSettings) -> list[str]:
    """Names of local models the active settings need in memory."""
    names: list[str] = []
    if active.stt_provider == "faster_whisper":
        names.append(f"faster_whisper:{active.stt_model}")
    if active.stt_provider == "mlx_whisper":
        names.append(f"mlx_whisper:{active.stt_model}")
    if active.diarization_provider == "pyannote_community_1":
        names.append("pyannote_community_1")
    if active.voiceprint_provider == "pyannote_embedding":
        names.append("pyannote_embedding")
    return names


def warm_models(
    active: PipelineSettings,
    loaders: dict[str, Callable[[], object]] | None = None,
) -> list[str]:
    """Load each needed model once. Returns the names that loaded.

    ``loaders`` maps a model name to a function that loads it. Tests pass fakes.
    A failing model is logged and skipped so one bad model cannot stop the worker.
    """
    loaders = loaders if loaders is not None else _default_loaders(active)
    loaded: list[str] = []
    for name in models_to_warm(active):
        loader = loaders.get(name)
        if loader is None:
            logger.warning("No loader for model %s; it will load on first use", name)
            continue
        try:
            loader()
            loaded.append(name)
            logger.info("Warm model loaded: %s", name)
        except Exception as exc:  # noqa: BLE001 - keep the worker alive
            logger.error("Could not warm model %s: %s", name, exc)
    return loaded


def _default_loaders(active: PipelineSettings) -> dict[str, Callable[[], object]]:
    from src.ai.stt_faster_whisper import get_model as get_faster_whisper

    def faster() -> object:
        return get_faster_whisper(
            active.stt_model, active.stt_device, active.stt_compute_type
        )

    return {f"faster_whisper:{active.stt_model}": faster}


def _on_worker_process_init(**_kwargs) -> None:
    from src.services.pipeline_settings import get_active_snapshot_sync

    try:
        _version, active = get_active_snapshot_sync()
    except Exception as exc:  # noqa: BLE001
        logger.error("Warm-up skipped, settings unreadable: %s", exc)
        return
    warm_models(active)


def connect_worker_signals(celery_app) -> None:
    """Load models in each worker child process when it starts."""
    from celery.signals import worker_process_init

    worker_process_init.connect(_on_worker_process_init, weak=False)
