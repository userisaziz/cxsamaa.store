"""Download, status and removal of the local models, for the admin app.

Each row is one provider an admin can pick. Rows belong to a group: ``speaker``
(diarization and voiceprint), ``preprocess`` (noise reduction and speech
detection) or ``segmentation`` (the conversation-segmentation signal).

How a row is stored depends on its ``kind``:
  files      files in this app's model folder (see ``src.ai.model_downloads``)
  torchhub   the Silero VAD repository in the torch hub cache
  hf         a Hugging Face model in the Hugging Face cache
  denoiser   DeepFilterNet3, managed by the separate denoiser environment

Downloads run in a background thread. A model is fetched by the same loader the
pipeline uses, so "ready" means the pipeline finds it where it looks.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from src.ai.model_downloads import Model, catalog, download

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Entry:
    key: str  # the provider key an admin selects
    setting: str  # pipeline setting it fills
    label: str
    models: tuple[str, ...]  # keys in model_downloads.catalog()
    approx_mb: int
    note: str
    group: str = "speaker"
    kind: str = "files"


ENTRIES: tuple[Entry, ...] = (
    Entry(
        "3dspeaker_cam", "diarization_provider",
        "3D-Speaker CAM++ with pyannote segmentation (diarization)",
        ("pyannote_segmentation", "campplus"), 35,
        "CPU. Splits a recording by speaker.",
    ),
    Entry(
        "nemo_sortformer", "diarization_provider",
        "NVIDIA Sortformer 4spk v2 (diarization)",
        ("sortformer_4spk_v2", "pyannote_segmentation", "campplus"), 505,
        "CPU. Up to 4 speakers per 30 second window; windows are linked with CAM++ voice vectors.",
    ),
    Entry(
        "3dspeaker_eres2netv2", "voiceprint_provider",
        "3D-Speaker ERes2NetV2 (voiceprint)",
        ("3dspeaker_eres2netv2",), 70,
        "CPU. Trained on Mandarin speech; check it on your audio.",
    ),
    Entry(
        "wespeaker_resnet293", "voiceprint_provider",
        "WeSpeaker ResNet293 (voiceprint)",
        ("wespeaker_resnet293",), 112,
        "CPU. English VoxCeleb model. Largest of the three.",
    ),
    Entry(
        "deepfilternet3", "denoise_provider",
        "DeepFilterNet3 (noise reduction)",
        (), 9,
        "CPU. Runs in its own environment (apps/denoiser). Downloaded through it.",
        group="preprocess", kind="denoiser",
    ),
    Entry(
        "silero_v5", "vad_provider",
        "Silero VAD (speech detection)",
        (), 30,
        "CPU. Tiny model. Finds where speech starts and stops.",
        group="preprocess", kind="torchhub",
    ),
    Entry(
        "pyannote_segmentation_3", "segmentation_signal_provider",
        "pyannote segmentation-3.0 (audio: pauses and new voices)",
        ("pyannote_segmentation", "campplus"), 35,
        "CPU. Shares its files with the 3D-Speaker diarization row.",
        group="segmentation",
    ),
    Entry(
        "sentence_transformers_multilingual", "segmentation_signal_provider",
        "Multilingual sentence-transformers (text: topic changes)",
        (), 470,
        "CPU. About 120M parameters. Reads the transcript to find topic changes.",
        group="segmentation", kind="hf",
    ),
)

TORCH_HUB_REPO = "snakers4/silero-vad"
TORCH_HUB_DIR = "snakers4_silero-vad_master"
DENOISE_TIMEOUT = 900
_PROBE_TTL = 60.0  # seconds a slow check (the denoiser subprocess) is reused


@dataclass
class _Job:
    state: str = "idle"  # idle | downloading | error
    error: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)


_jobs: dict[str, _Job] = {}
_jobs_lock = threading.Lock()


def _job(key: str) -> _Job:
    with _jobs_lock:
        return _jobs.setdefault(key, _Job())


def entry(key: str) -> Entry:
    for e in ENTRIES:
        if e.key == key:
            return e
    raise LookupError(f"Unknown speaker model '{key}'")


def _models(e: Entry) -> list[Model]:
    cat = catalog()
    return [cat[k] for k in e.models]


def _dir_bytes(folder: Path) -> int:
    return sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())


# ----- per-kind: is it on disk, download it, remove it -----------------------


def _hf_dir() -> Path:
    from huggingface_hub.constants import HF_HUB_CACHE

    from src.ai.segmentation_signal import TOPIC_MODEL

    return Path(HF_HUB_CACHE) / ("models--" + TOPIC_MODEL.replace("/", "--"))


def _denoiser(arg: str) -> int:
    """Run the denoiser environment with ``--check`` / ``--download`` / ``--delete``."""
    from src.ai.denoise import DENOISE_SCRIPT, denoiser_python

    python = denoiser_python()
    if not Path(python).exists():
        raise RuntimeError(f"Denoiser environment missing at {python}. See apps/denoiser.")
    result = subprocess.run(
        [python, str(DENOISE_SCRIPT), arg],
        capture_output=True, text=True,
        timeout=DENOISE_TIMEOUT if arg == "--download" else 120,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr.strip().splitlines() or ["denoiser failed"])[-1][:300])
    return int(result.stdout.strip().splitlines()[-1])


_probe_cache: dict[str, tuple[float, int]] = {}


def _probe(e: Entry) -> int:
    """Bytes on disk for the row, 0 if absent. Raises RuntimeError if it cannot tell."""
    if e.kind == "files":
        return sum(m.path.stat().st_size for m in _models(e) if m.path.exists()) if all(
            m.path.exists() for m in _models(e)
        ) else 0
    if e.kind == "torchhub":
        try:
            import torch
        except ImportError as exc:
            raise RuntimeError("torch is not installed in this environment") from exc
        folder = Path(torch.hub.get_dir()) / TORCH_HUB_DIR
        return _dir_bytes(folder) if (folder / "hubconf.py").exists() else 0
    if e.kind == "hf":
        try:
            from huggingface_hub import snapshot_download

            from src.ai.segmentation_signal import TOPIC_MODEL

            snap = Path(snapshot_download(TOPIC_MODEL, local_files_only=True))
        except ImportError as exc:
            raise RuntimeError("huggingface_hub is not installed in this environment") from exc
        except Exception:  # not in the cache
            return 0
        return _dir_bytes(snap)
    if e.kind == "denoiser":
        cached = _probe_cache.get(e.key)
        if cached and time.monotonic() - cached[0] < _PROBE_TTL:
            return cached[1]
        size = _denoiser("--check")
        _probe_cache[e.key] = (time.monotonic(), size)
        return size
    raise LookupError(e.kind)


def _fetch(e: Entry) -> None:
    if e.kind == "files":
        for m in _models(e):
            if not m.path.exists():
                download(m)
    elif e.kind == "torchhub":
        import torch

        torch.hub.load(
            repo_or_dir=TORCH_HUB_REPO, model="silero_vad", force_reload=False, trust_repo=True
        )
    elif e.kind == "hf":
        from sentence_transformers import SentenceTransformer

        from src.ai.segmentation_signal import TOPIC_MODEL

        SentenceTransformer(TOPIC_MODEL, device="cpu")
    elif e.kind == "denoiser":
        _denoiser("--download")
    _probe_cache.pop(e.key, None)


def _remove(e: Entry) -> None:
    _probe_cache.pop(e.key, None)
    if e.kind == "files":
        for m in _models(e):
            # The segmentation model sits in its own folder; remove the whole folder.
            target = m.path.parent if m.archive else m.path
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink(missing_ok=True)
    elif e.kind == "torchhub":
        import torch

        from src.ai import vad

        vad._silero_vad_model = vad._silero_vad_utils = None
        shutil.rmtree(Path(torch.hub.get_dir()) / TORCH_HUB_DIR, ignore_errors=True)
    elif e.kind == "hf":
        from src.ai import segmentation_signal

        segmentation_signal.release_models()
        shutil.rmtree(_hf_dir(), ignore_errors=True)
    elif e.kind == "denoiser":
        _denoiser("--delete")


def status(key: str) -> dict:
    e = entry(key)
    job = _job(key)
    size = 0
    problem = None
    if job.state != "downloading":
        try:
            size = _probe(e)
        except Exception as exc:  # cannot tell, for example the environment is missing
            problem = str(exc)[:300]
    if job.state == "downloading":
        state = "downloading"
    elif size > 0:
        state = "ready"
    elif job.state == "error" or problem:
        state = "error"
    else:
        state = "not_downloaded"
    return {
        "key": e.key,
        "setting": e.setting,
        "group": e.group,
        "label": e.label,
        "note": e.note,
        "state": state,
        "approx_mb": e.approx_mb,
        "size_mb": round(size / (1024 * 1024), 1),
        "error": job.error or problem,
    }


def list_status(group: str = "speaker") -> list[dict]:
    return [status(e.key) for e in ENTRIES if e.group == group]


def is_ready(key: str) -> bool:
    return status(key)["state"] == "ready"


def _run(key: str) -> None:
    job = _job(key)
    try:
        _fetch(entry(key))
        job.state, job.error = "idle", None
    except Exception as exc:  # network or disk failures
        logger.exception("Model download failed: %s", key)
        job.state, job.error = "error", str(exc)[:300]


def start_download(key: str) -> dict:
    """Start a background download and return the status straight away."""
    e = entry(key)
    job = _job(key)
    with job.lock:
        if job.state == "downloading" or is_ready(key):
            return status(key)
        job.state, job.error = "downloading", None
        threading.Thread(target=_run, args=(e.key,), daemon=True).start()
    return status(key)


def delete_model(key: str, active_provider: str | None = None, active_settings=None) -> None:
    """Remove a row's files. Refused while it, or a row sharing its files, is selected."""
    e = entry(key)
    if active_provider == key:
        raise RuntimeError("This is the selected provider. Choose another first.")
    if active_settings is not None and e.models:
        for other in ENTRIES:
            if other.key != key and set(other.models) & set(e.models):
                if getattr(active_settings, other.setting, None) == other.key:
                    raise RuntimeError(
                        f"'{other.label}' is selected and uses the same files. "
                        "Choose another first."
                    )
    job = _job(key)
    if job.state == "downloading":
        raise RuntimeError("This model is downloading. Wait for it to finish.")
    _remove(e)
    job.state, job.error = "idle", None
