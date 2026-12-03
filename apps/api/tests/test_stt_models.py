"""Local STT model downloads: repo mapping, cache status, download and removal."""

import time
from unittest.mock import patch

import pytest
from huggingface_hub import constants

from src.services import stt_models


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(constants, "HF_HUB_CACHE", str(tmp_path))
    monkeypatch.setattr(stt_models, "_jobs", {})
    return tmp_path


def test_repo_mapping_for_both_engines():
    fw = stt_models.repo_for("faster_whisper", "small")
    assert fw == "Systran/faster-whisper-small"
    assert stt_models.repo_for("mlx_whisper", "base") == (
        "mlx-community/whisper-base-mlx"
    )


def test_unknown_size_or_engine_is_rejected():
    with pytest.raises(ValueError):
        stt_models.repo_for("faster_whisper", "huge")
    with pytest.raises(ValueError):
        stt_models.repo_for("deepgram", "base")


def test_not_downloaded_until_snapshot_exists(cache):
    before = stt_models.status("faster_whisper", "small")
    assert before["state"] == "not_downloaded"
    folder = cache / "models--Systran--faster-whisper-small"
    snap = folder / "snapshots" / "abc"
    snap.mkdir(parents=True)
    (snap / "model.bin").write_bytes(b"x" * (2 * 1024 * 1024))
    st = stt_models.status("faster_whisper", "small")
    assert st["state"] == "downloaded"
    assert st["downloaded_mb"] > 0


def test_download_runs_in_background_and_reports_done(cache):
    def fake_download(repo_id):
        snap = cache / ("models--" + repo_id.replace("/", "--")) / "snapshots" / "rev"
        snap.mkdir(parents=True)
        (snap / "model.bin").write_bytes(b"y")

    with patch.object(stt_models, "snapshot_download", side_effect=fake_download):
        first = stt_models.start_download("faster_whisper", "medium")
        assert first["state"] in ("downloading", "downloaded")
        for _ in range(100):
            if stt_models.status("faster_whisper", "medium")["state"] == "downloaded":
                break
            time.sleep(0.02)
    assert stt_models.status("faster_whisper", "medium")["state"] == "downloaded"


def test_failed_download_reports_the_error(cache):
    failing = OSError("no network")
    with patch.object(stt_models, "snapshot_download", side_effect=failing):
        stt_models.start_download("faster_whisper", "large-v3")
        for _ in range(100):
            if stt_models.status("faster_whisper", "large-v3")["state"] == "error":
                break
            time.sleep(0.02)
    st = stt_models.status("faster_whisper", "large-v3")
    assert st["state"] == "error"
    assert "no network" in st["error"]


def test_delete_removes_the_cache_folder(cache):
    folder = cache / "models--Systran--faster-whisper-tiny"
    (folder / "snapshots" / "r").mkdir(parents=True)
    stt_models.delete_model("faster_whisper", "tiny")
    assert not folder.exists()
