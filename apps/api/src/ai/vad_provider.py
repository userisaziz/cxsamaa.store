"""Choose how a run detects speech: the catalog model it selected, or Silero.

The run's pinned settings decide. "catalog_vad" uses a voice-detection model added
in the admin app, so a new detector needs no code change. Anything else uses the
built-in Silero detector.
"""

from __future__ import annotations

from pathlib import Path


def uses_catalog_vad(recording_id: str) -> bool:
    from src.services.pipeline_settings import get_run_settings_sync

    return get_run_settings_sync(recording_id).vad_provider == "catalog_vad"


def detect_for_run(recording_id: str, wav_path: str) -> list[dict]:
    """Speech regions of a 16 kHz WAV as [{"start", "end"}] in seconds."""
    from src.ai.vad import vad_params_for_run
    from src.services.pipeline_settings import get_run_settings_sync

    cfg = get_run_settings_sync(recording_id)
    if cfg.vad_provider == "catalog_vad":
        from src.ai import gguf_engine
        from src.services.speech_catalog import catalog_snapshot

        _family, snapshot, file = catalog_snapshot(cfg.vad_model, "vad")
        return gguf_engine.vad(
            Path(wav_path).read_bytes(),
            snapshot,
            file,
            vad_params_for_run(recording_id),
        )
    from src.ai.vad import detect_speech_segments_from_file

    return detect_speech_segments_from_file(wav_path, vad_params_for_run(recording_id))
