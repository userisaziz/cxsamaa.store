"""Speech models the admin adds from a Hugging Face repository.

Adding a model creates a catalog row, then downloads the repository in a
background thread. The download is checked against the files its family needs.
A model that fails the check is kept with status "error" and the reason.

Families, and the files each one must contain:
  whisper    faster-whisper / CTranslate2 export: model.bin
  transducer NeMo transducer (Parakeet TDT, Parakeet Unified): encoder, decoder,
             joiner, tokens
  moonshine  Moonshine: preprocess, encode, uncached_decode, cached_decode, tokens
  canary     NeMo Canary: encoder, decoder, tokens
"""

from __future__ import annotations

import fnmatch
import hashlib
import logging
import re
import uuid
from pathlib import Path

from sqlalchemy import select

from src.models.model_catalog import SpeechModel

logger = logging.getLogger(__name__)

FAMILIES: dict[str, list[str]] = {
    "whisper": ["model.bin"],
    "transducer": ["encoder*.onnx", "decoder*.onnx", "joiner*.onnx", "tokens.txt"],
    "moonshine": [
        "preprocess.onnx",
        "encode*.onnx",
        "uncached_decode*.onnx",
        "cached_decode*.onnx",
        "tokens.txt",
    ],
    "canary": ["encoder*.onnx", "decoder*.onnx", "tokens.txt"],
    # transcribe.cpp models (Handy's format): one quantised .gguf file.
    "gguf": ["*.gguf"],
}
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,78}[a-z0-9]$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")


class CatalogError(Exception):
    """A request that is not allowed; the message says why."""


def validate_request(name: str, source_repo: str, family: str) -> None:
    if not NAME_RE.match(name):
        raise CatalogError(
            "Name: 3 to 80 lower-case letters, digits, dots, dashes or underscores"
        )
    if not REPO_RE.match(source_repo):
        raise CatalogError("Source must look like owner/repository, as on Hugging Face")
    if family not in FAMILIES:
        raise CatalogError(f"Family must be one of: {', '.join(FAMILIES)}")


def missing_files(snapshot: Path, family: str) -> list[str]:
    """Patterns the family needs that no file in the snapshot matches."""
    names = (
        [p.name for p in snapshot.rglob("*") if p.is_file()]
        if snapshot.exists()
        else []
    )
    return [
        pat
        for pat in FAMILIES[family]
        if not any(fnmatch.fnmatch(n, pat) for n in names)
    ]


def cache_dir(source_repo: str) -> Path:
    from huggingface_hub import constants

    return Path(constants.HF_HUB_CACHE) / ("models--" + source_repo.replace("/", "--"))


def folder_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(
        f.stat().st_size for f in path.rglob("*") if f.is_file() and not f.is_symlink()
    )


def snapshot_path(source_repo: str) -> Path | None:
    """The newest snapshot folder of a downloaded repository, or None."""
    snaps = cache_dir(source_repo) / "snapshots"
    if not snaps.exists():
        return None
    folders = [p for p in snaps.iterdir() if p.is_dir()]
    return max(folders, key=lambda p: p.stat().st_mtime) if folders else None


def _update(model_id: uuid.UUID, **fields) -> None:
    from src.services.pipeline_settings import _sync_session_factory

    with _sync_session_factory()() as session:
        row = session.get(SpeechModel, model_id)
        if row is None:
            return
        for key, value in fields.items():
            setattr(row, key, value)
        session.commit()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(8 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_files(expected: dict[str, str], snapshot: Path) -> tuple[bool, list[str]]:
    """Check each downloaded file that has a known SHA-256.

    Returns (verified, mismatched names). ``verified`` is True only when at least
    one file was checked and none differed. Small files stored without a checksum
    are not covered, so a repository with no large files is never "verified".
    """
    checked = 0
    mismatched = []
    for name, digest in expected.items():
        path = snapshot / name
        if not path.exists():
            continue
        checked += 1
        if sha256_file(path) != digest.lower():
            mismatched.append(name)
    return checked > 0 and not mismatched, mismatched


def run_download(model_id: uuid.UUID) -> None:
    """Download, verify and measure one catalog model. Runs in the worker.

    Steps: pin the repository commit; download that commit; check the family's
    files are present; check every large file against Hugging Face's checksum;
    mark the model ready; then measure its speed and word error rate. A failed
    measurement never fails the model.
    """
    from huggingface_hub import HfApi, snapshot_download

    from src.services.pipeline_settings import _sync_session_factory

    with _sync_session_factory()() as session:
        row = session.get(SpeechModel, model_id)
        if row is None:
            return
        name, repo, family = row.name, row.source_repo, row.family
    try:
        info = HfApi().model_info(repo, files_metadata=True)
        revision = info.sha
        hashes = {s.rfilename: s.lfs.sha256 for s in info.siblings if s.lfs}
        patterns = None
        if family == "gguf":
            # A repository holds every quantisation; download only the preferred one.
            from src.ai.gguf_engine import pick_quant_file

            chosen = pick_quant_file([s.rfilename for s in info.siblings])
            if chosen is None:
                raise RuntimeError("No .gguf file in this repository")
            patterns = [chosen, "*.json", "LICENSE*", "NOTICE*"]
        snapshot_download(repo_id=repo, revision=revision, allow_patterns=patterns)
        snap = snapshot_path(repo)
        missing = missing_files(snap, family) if snap else FAMILIES[family]
        if missing:
            reason = ", ".join(missing)
            _update(
                model_id,
                status="error",
                error=f"Not a {family} model. Missing: {reason}",
            )
            return
        verified, bad = verify_files(hashes, snap)
        if bad:
            names = ", ".join(bad)
            message = f"Checksum mismatch: {names}. Delete the model and add it again."
            _update(model_id, status="error", error=message)
            return
        _update(
            model_id,
            status="ready",
            error=None,
            revision=revision,
            verified=verified,
            size_bytes=folder_bytes(cache_dir(repo)),
        )
    except Exception as exc:  # network, auth, disk
        logger.exception("Speech model download failed: %s", repo)
        _update(model_id, status="error", error=str(exc)[:300])
        return

    try:
        from src.services.model_bench import measure

        result = measure(name)
        _update(
            model_id,
            bench_rtf=result["rtf"],
            bench_wer=result["wer"],
            bench_note=result["note"],
        )
    except Exception as exc:
        logger.warning("Bench failed for %s: %s", name, exc)
        _update(model_id, bench_note=f"Not measured: {str(exc)[:150]}")


def add_model(name: str, source_repo: str, family: str) -> SpeechModel:
    """Create the catalog row and queue the download on the worker."""
    from src.services.pipeline_settings import _sync_session_factory

    validate_request(name, source_repo, family)
    with _sync_session_factory()() as session:
        if session.execute(
            select(SpeechModel).where(
                (SpeechModel.name == name) | (SpeechModel.source_repo == source_repo)
            )
        ).first():
            raise CatalogError(
                "A model with this name or source is already in the catalog"
            )
        row = SpeechModel(
            id=uuid.uuid4(),
            name=name,
            source_repo=source_repo,
            family=family,
            status="downloading",
        )
        session.add(row)
        session.commit()
        model_id = row.id
        result = SpeechModel(
            id=model_id,
            name=name,
            source_repo=source_repo,
            family=family,
            status="downloading",
        )
    try:
        from src.workers.model_download import download_speech_model

        download_speech_model.delay(str(model_id))
    except Exception as exc:  # broker down
        _update(
            model_id,
            status="error",
            error=f"Could not queue the download: {str(exc)[:150]}",
        )
        result.status = "error"
        result.error = "Could not queue the download. Is the worker running?"
    return result


def delete_model(model_id: uuid.UUID, active_name: str | None) -> None:
    """Remove a model and its files. Refused while it is active or downloading."""
    from src.services.pipeline_settings import _sync_session_factory

    with _sync_session_factory()() as session:
        row = session.get(SpeechModel, model_id)
        if row is None:
            raise LookupError("Model not found")
        if row.status == "downloading":
            raise CatalogError(
                "This model is still downloading. Wait for it to finish."
            )
        if active_name == row.name:
            raise CatalogError(
                "This is the active speech model. Select another model first."
            )
        path = cache_dir(row.source_repo)
        if path.exists():
            import shutil

            shutil.rmtree(path)
        session.delete(row)
        session.commit()
