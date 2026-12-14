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
    "gguf-diarizer": ["*.gguf"],
    "gguf-vad": ["*.gguf"],
    # A speaker-embedding model in ONNX form, for sherpa-onnx. Needs a file name.
    "onnx-embedding": ["*.onnx"],
    # A sentence-transformers repository.
    "st-embedding": ["modules.json", "config.json"],
}

# Which pipeline step each family serves. Adding a model to a family that exists
# needs no code; a new family needs a loader.
KINDS: dict[str, tuple[str, ...]] = {
    "stt": ("whisper", "transducer", "moonshine", "canary", "gguf"),
    "diarizer": ("gguf-diarizer",),
    "vad": ("gguf-vad",),
    "voiceprint": ("onnx-embedding",),
    "text-embedding": ("st-embedding",),
}
FILE_RE = re.compile(r"^[A-Za-z0-9._/-]{1,200}$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,78}[a-z0-9]$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")


class CatalogError(Exception):
    """A request that is not allowed; the message says why."""


def validate_request(
    name: str,
    source_repo: str,
    family: str,
    kind: str = "stt",
    file: str | None = None,
) -> None:
    if not NAME_RE.match(name):
        raise CatalogError(
            "Name: 3 to 80 lower-case letters, digits, dots, dashes or underscores"
        )
    if not REPO_RE.match(source_repo):
        raise CatalogError("Source must look like owner/repository, as on Hugging Face")
    if kind not in KINDS:
        raise CatalogError(f"Kind must be one of: {', '.join(KINDS)}")
    if family not in KINDS[kind]:
        raise CatalogError(
            f"For {kind}, the type must be one of: {', '.join(KINDS[kind])}"
        )
    if file and (not FILE_RE.match(file) or ".." in file):
        raise CatalogError("The file name has characters that are not allowed")
    if family == "onnx-embedding" and not file:
        raise CatalogError("Name the .onnx file to use inside the repository")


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


def download_patterns(
    family: str, file: str | None, filenames: list[str]
) -> list[str] | None:
    """Which files of a repository to download for a family.

    Repositories often hold many models or every quantisation, so only the files
    the model needs are fetched. ``None`` means the whole repository.
    """
    if family in ("gguf", "gguf-diarizer", "gguf-vad"):
        from src.ai.gguf_engine import pick_quant_file

        chosen = file or pick_quant_file(filenames)
        if chosen is None or chosen not in filenames:
            raise RuntimeError("No matching .gguf file in this repository")
        return [chosen, "*.json", "LICENSE*", "NOTICE*"]
    if family == "onnx-embedding":
        if file not in filenames:
            raise RuntimeError(f"{file} is not in this repository")
        return [str(file)]
    if family == "st-embedding":
        weights = (
            "*.safetensors"
            if any(f.endswith(".safetensors") for f in filenames)
            else "*.bin"
        )
        return ["*.json", "*.txt", "1_Pooling/*", "*.model", "tokenizer*", weights]
    return None


def catalog_snapshot(name: str, kind: str) -> tuple[str, Path, str | None]:
    """Family, files folder and file name of a ready catalog model of this kind."""
    from src.services.pipeline_settings import _sync_session_factory

    with _sync_session_factory()() as session:
        row = session.execute(
            select(SpeechModel).where(SpeechModel.name == name)
        ).scalar_one_or_none()
        if row is None or row.kind != kind:
            raise LookupError(f"No {kind} model called '{name}' in the catalog")
        if row.status != "ready":
            raise RuntimeError(f"Model '{name}' is not ready ({row.status})")
        family, repo, file = row.family, row.source_repo, row.file
    snap = snapshot_path(repo)
    if snap is None:
        raise RuntimeError(f"{repo} is not downloaded")
    return family, snap, file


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
        kind, file = row.kind, row.file
    try:
        info = HfApi().model_info(repo, files_metadata=True)
        revision = info.sha
        hashes = {s.rfilename: s.lfs.sha256 for s in info.siblings if s.lfs}
        patterns = download_patterns(family, file, [x.rfilename for x in info.siblings])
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

    if kind != "stt":
        return  # speed and word errors only make sense for speech models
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


def add_model(
    name: str,
    source_repo: str,
    family: str,
    kind: str = "stt",
    file: str | None = None,
) -> SpeechModel:
    """Create the catalog row and queue the download on the worker."""
    from src.services.pipeline_settings import _sync_session_factory

    validate_request(name, source_repo, family, kind, file)
    with _sync_session_factory()() as session:
        same = select(SpeechModel).where(
            (SpeechModel.name == name)
            | (
                (SpeechModel.source_repo == source_repo)
                & (SpeechModel.file.is_not_distinct_from(file))
            )
        )
        if session.execute(same).first():
            raise CatalogError(
                "A model with this name or source is already in the catalog"
            )
        row = SpeechModel(
            id=uuid.uuid4(),
            name=name,
            source_repo=source_repo,
            family=family,
            kind=kind,
            file=file,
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
            kind=kind,
            file=file,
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


def delete_model(model_id: uuid.UUID, active_names: set[str]) -> None:
    """Remove a model and its files. Refused while it is in use or downloading."""
    from src.services.pipeline_settings import _sync_session_factory

    with _sync_session_factory()() as session:
        row = session.get(SpeechModel, model_id)
        if row is None:
            raise LookupError("Model not found")
        if row.status == "downloading":
            raise CatalogError(
                "This model is still downloading. Wait for it to finish."
            )
        if row.name in active_names:
            raise CatalogError("This model is in use. Select another model first.")
        others = session.execute(
            select(SpeechModel).where(
                SpeechModel.source_repo == row.source_repo, SpeechModel.id != row.id
            )
        ).first()
        path = cache_dir(row.source_repo)
        if path.exists():
            import shutil

            if others is None:
                shutil.rmtree(path)
            elif row.file:
                # Other models share this repository: remove only this model's file.
                snap = snapshot_path(row.source_repo)
                if snap and (snap / row.file).exists():
                    (snap / row.file).unlink()
        session.delete(row)
        session.commit()
