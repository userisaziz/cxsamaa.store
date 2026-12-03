"""Download the local speaker models ahead of time. The app never downloads them.

Run once per machine or image build, from ``apps/api``::

    python -m src.ai.model_downloads            # every model
    python -m src.ai.model_downloads --list     # what is on disk
    python -m src.ai.model_downloads campplus wespeaker_resnet293

Diarization and voiceprint code only reads these files. If one is missing it
raises ``ModelNotDownloaded`` with the command to run.
"""

from __future__ import annotations

import argparse
import sys
import tarfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

_RELEASES = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
_SPEAKER = _RELEASES + "speaker-recongition-models/"
# ONNX export of nvidia/diar_streaming_sortformer_4spk-v2 (CC-BY-4.0), community mirror.
_SORTFORMER_URL = (
    "https://huggingface.co/Recogment/sortformer-4spk-v2-onnx/resolve/main/"
    "diar_streaming_sortformer_4spk-v2.onnx"
)


class ModelNotDownloaded(RuntimeError):
    """A model file the pipeline needs is not on disk."""


@dataclass(frozen=True)
class Model:
    key: str
    purpose: str
    url: str
    path: Path
    archive: bool = False  # a .tar.bz2 that unpacks next to ``path``


def catalog() -> dict[str, Model]:
    from src.ai import diarization_sherpa as dia
    from src.ai import voiceprint_sherpa as vp

    models = [
        Model("pyannote_segmentation", "diarization: who speaks when",
              dia.SEGMENTATION_URL, dia.SEGMENTATION_FILE, archive=True),
        Model("campplus", "diarization: speaker clustering",
              dia.EMBEDDING_URL, dia.EMBEDDING_FILE),
    ]
    for engine, filename in vp.MODELS.items():
        models.append(
            Model(engine, "voiceprint matching", _SPEAKER + filename, vp.MODEL_DIR / filename)
        )
    from src.ai import diarization_sortformer as sf

    models.append(
        Model("sortformer_4spk_v2", "diarization: Sortformer (470 MB)", _SORTFORMER_URL, sf.MODEL_FILE)
    )
    return {m.key: m for m in models}


def require(path: Path) -> Path:
    """Return ``path`` if the model is there, else tell the user how to get it."""
    if not path.exists():
        raise ModelNotDownloaded(
            f"Model file missing: {path}. Download it with "
            "`python -m src.ai.model_downloads` (run from apps/api)."
        )
    return path


def download(model: Model) -> None:
    model.path.parent.mkdir(parents=True, exist_ok=True)
    if model.archive:
        archive = model.path.parent.parent / f"{model.key}.tar.bz2"
        urllib.request.urlretrieve(model.url, archive)
        with tarfile.open(archive, "r:bz2") as tar:
            tar.extractall(model.path.parent.parent, filter="data")
        archive.unlink(missing_ok=True)
    else:
        partial = model.path.with_suffix(".part")
        urllib.request.urlretrieve(model.url, partial)
        partial.rename(model.path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("keys", nargs="*", help="models to fetch (default: all)")
    parser.add_argument("--list", action="store_true", help="show what is on disk")
    args = parser.parse_args(argv)
    models = catalog()
    if args.list:
        for m in models.values():
            print(f"{'ok     ' if m.path.exists() else 'missing'} {m.key:24} {m.purpose}")
        return 0
    unknown = [k for k in args.keys if k not in models]
    if unknown:
        print(f"Unknown model(s): {', '.join(unknown)}. Choices: {', '.join(models)}")
        return 2
    for key in args.keys or list(models):
        m = models[key]
        if m.path.exists():
            print(f"have {key}")
            continue
        print(f"downloading {key} ...", flush=True)
        download(m)
    return 0


if __name__ == "__main__":
    sys.exit(main())
