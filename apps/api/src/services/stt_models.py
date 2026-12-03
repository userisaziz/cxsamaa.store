"""Download, status and removal of local speech-to-text model weights.

Local engines (faster-whisper, MLX Whisper) fetch their weights from Hugging
Face. An admin downloads a model here first, so a run never waits on a
download and the choice is visible before it is saved. Downloads run in a
background thread; progress is read from the size of the model's cache folder.
"""

from __future__ import annotations

import logging
import shutil
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from huggingface_hub import constants, snapshot_download

from src.ai.stt_mlx_whisper import model_repo as mlx_repo

logger = logging.getLogger(__name__)

Engine = Literal["faster_whisper", "mlx_whisper"]
SIZES: tuple[str, ...] = ("tiny", "base", "small", "medium", "large-v3")
# Each engine's downloadable sizes. Parakeet has one model, English TDT 0.6B v2.
ENGINE_SIZES: dict[str, tuple[str, ...]] = {
    "faster_whisper": SIZES,
    "mlx_whisper": SIZES,
    "parakeet": ("tdt-0.6b-v2",),
}
# Approximate weight size on disk, in MB, for the admin's planning. The real
# size is read from the cache once downloaded.
APPROX_MB: dict[str, int] = {
    "tiny": 75,
    "base": 145,
    "small": 485,
    "medium": 1530,
    "large-v3": 3100,
    "tdt-0.6b-v2": 640,
}
ENGINE_LABEL: dict[str, str] = {
    "faster_whisper": "faster-whisper (CPU or CUDA)",
    "mlx_whisper": "MLX Whisper (Apple GPU)",
    "parakeet": "Parakeet, sherpa-onnx (CPU)",
}


def repo_for(engine: str, size: str) -> str:
    if engine not in ENGINE_SIZES or size not in ENGINE_SIZES[engine]:
        raise ValueError(f"Unknown model '{size}' for engine '{engine}'")
    if engine == "faster_whisper":
        return f"Systran/faster-whisper-{size}"
    if engine == "mlx_whisper":
        return mlx_repo(size)
    if engine == "parakeet":
        from src.ai.stt_parakeet import PARAKEET_REPO

        return PARAKEET_REPO
    raise ValueError(f"Unknown STT engine '{engine}'")


def _cache_dir(repo: str) -> Path:
    return Path(constants.HF_HUB_CACHE) / ("models--" + repo.replace("/", "--"))


def _folder_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    # Snapshot entries are symlinks to the blobs, so count real files only.
    files = (f for f in path.rglob("*") if f.is_file() and not f.is_symlink())
    return sum(f.stat().st_size for f in files)


@dataclass
class _Job:
    state: str = "idle"  # idle | downloading | error
    error: str | None = None
    started_at_bytes: int = 0
    lock: threading.Lock = field(default_factory=threading.Lock)


_jobs: dict[tuple[str, str], _Job] = {}
_jobs_lock = threading.Lock()


def _job(engine: str, size: str) -> _Job:
    with _jobs_lock:
        return _jobs.setdefault((engine, size), _Job())


def is_downloaded(engine: str, size: str) -> bool:
    """True when the weights are in the local cache and not mid-download."""
    repo = repo_for(engine, size)
    if _job(engine, size).state == "downloading":
        return False
    snapshot = _cache_dir(repo) / "snapshots"
    return snapshot.exists() and any(snapshot.iterdir())


def status(engine: str, size: str) -> dict:
    repo = repo_for(engine, size)
    job = _job(engine, size)
    downloaded_bytes = _folder_bytes(_cache_dir(repo))
    approx = APPROX_MB[size] * 1024 * 1024
    if job.state == "downloading":
        state = "downloading"
    elif is_downloaded(engine, size):
        state = "downloaded"
    elif job.state == "error":
        state = "error"
    else:
        state = "not_downloaded"
    return {
        "engine": engine,
        "engine_label": ENGINE_LABEL[engine],
        "size": size,
        "repo": repo,
        "state": state,
        "approx_mb": APPROX_MB[size],
        "downloaded_mb": round(downloaded_bytes / (1024 * 1024), 1),
        "progress": min(1.0, downloaded_bytes / approx) if approx else 0.0,
        "error": job.error,
    }


def list_status() -> list[dict]:
    return [status(e, s) for e in ENGINE_LABEL for s in ENGINE_SIZES[e]]


def _run_download(engine: str, size: str) -> None:
    job = _job(engine, size)
    try:
        snapshot_download(repo_id=repo_for(engine, size))
        job.state, job.error = "idle", None
    except Exception as exc:  # network, disk or auth failures
        logger.exception("STT model download failed: %s %s", engine, size)
        job.state, job.error = "error", str(exc)[:300]


def start_download(engine: str, size: str) -> dict:
    """Start a background download. Returns the status straight away."""
    repo_for(engine, size)  # validates the pair
    job = _job(engine, size)
    with job.lock:
        if job.state == "downloading":
            return status(engine, size)
        if is_downloaded(engine, size):
            return status(engine, size)
        job.state, job.error = "downloading", None
        threading.Thread(target=_run_download, args=(engine, size), daemon=True).start()
    return status(engine, size)


def delete_model(engine: str, size: str) -> None:
    """Remove the cached weights. The caller refuses this for the active model."""
    job = _job(engine, size)
    if job.state == "downloading":
        raise RuntimeError("This model is downloading. Wait for it to finish.")
    path = _cache_dir(repo_for(engine, size))
    if path.exists():
        shutil.rmtree(path)
    job.state, job.error = "idle", None
