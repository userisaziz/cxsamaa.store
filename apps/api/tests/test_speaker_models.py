"""Speaker model downloads for the admin app (no network)."""
import pytest

from src.ai import model_downloads
from src.services import speaker_models


@pytest.fixture
def fake_models(tmp_path, monkeypatch):
    def fake_catalog():
        return {
            k: model_downloads.Model(k, "x", "http://x", tmp_path / k / "m.onnx", archive=(k == "pyannote_segmentation"))
            for k in ("pyannote_segmentation", "campplus", "3dspeaker_eres2netv2", "wespeaker_resnet293")
        }

    monkeypatch.setattr(speaker_models, "catalog", fake_catalog)
    monkeypatch.setattr(speaker_models, "_jobs", {})
    return tmp_path


def _fake_download(m):
    m.path.parent.mkdir(parents=True, exist_ok=True)
    m.path.write_bytes(b"1234")


def test_not_downloaded_until_every_file_is_there(fake_models):
    assert speaker_models.status("3dspeaker_cam")["state"] == "not_downloaded"
    (fake_models / "campplus").mkdir()
    (fake_models / "campplus" / "m.onnx").write_bytes(b"x")
    assert speaker_models.status("3dspeaker_cam")["state"] == "not_downloaded"  # segmentation missing


def test_download_then_ready_then_delete(fake_models, monkeypatch):
    monkeypatch.setattr(speaker_models, "download", _fake_download)
    speaker_models._run("3dspeaker_cam")
    assert speaker_models.status("3dspeaker_cam")["state"] == "ready"
    speaker_models.delete_model("3dspeaker_cam")
    assert speaker_models.status("3dspeaker_cam")["state"] == "not_downloaded"


def test_failed_download_reports_error(fake_models, monkeypatch):
    def boom(m):
        raise OSError("no network")

    monkeypatch.setattr(speaker_models, "download", boom)
    speaker_models._run("wespeaker_resnet293")
    s = speaker_models.status("wespeaker_resnet293")
    assert s["state"] == "error" and "no network" in s["error"]


def test_cannot_delete_the_selected_provider(fake_models):
    with pytest.raises(RuntimeError, match="selected"):
        speaker_models.delete_model("wespeaker_resnet293", active_provider="wespeaker_resnet293")


def test_unknown_key():
    with pytest.raises(LookupError):
        speaker_models.status("nope")


def test_group_listing_is_separate(fake_models, monkeypatch):
    monkeypatch.setattr(speaker_models, "_probe", lambda e: 0)
    assert {r["key"] for r in speaker_models.list_status()} == {
        "3dspeaker_cam", "nemo_sortformer", "3dspeaker_eres2netv2", "wespeaker_resnet293"
    }
    assert {r["key"] for r in speaker_models.list_status("segmentation")} == {
        "pyannote_segmentation_3", "sentence_transformers_multilingual"
    }
    assert {r["key"] for r in speaker_models.list_status("preprocess")} == {"deepfilternet3", "silero_v5"}


def test_cannot_delete_files_another_selected_provider_needs(fake_models, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(speaker_models, "download", _fake_download)
    speaker_models._run("3dspeaker_cam")
    active = SimpleNamespace(diarization_provider="3dspeaker_cam", segmentation_signal_provider="none")
    with pytest.raises(RuntimeError, match="same files"):
        speaker_models.delete_model("pyannote_segmentation_3", None, active)
    assert speaker_models.status("3dspeaker_cam")["state"] == "ready"
    active.diarization_provider = "none"
    speaker_models.delete_model("pyannote_segmentation_3", None, active)


def test_unreadable_environment_shows_error_not_missing(fake_models, monkeypatch):
    def boom(e):
        raise RuntimeError("Denoiser environment missing at /x")

    monkeypatch.setattr(speaker_models, "_probe", boom)
    s = speaker_models.status("deepfilternet3")
    assert s["state"] == "error" and "missing" in s["error"]
