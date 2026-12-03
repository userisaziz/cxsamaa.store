"""Tests for speaker diarization logic (AI-04)."""
import pytest

from src.ai.diarizer import (
    _aggregate_word_segments,
    _fallback_speaker_assignment,
    _normalize_speaker_labels,
    assign_speaker_labels,
)


class TestAssignSpeakerLabels:
    def test_empty_transcript(self):
        assert assign_speaker_labels([], []) == []

    def test_no_diarization_uses_fallback(self):
        """When diarization returns empty, fallback alternates speakers."""
        transcript = [
            {"start": 0.0, "end": 5.0, "text": "Hello."},
            {"start": 10.0, "end": 15.0, "text": "Hi there."},  # 5s gap > 2s threshold
            {"start": 16.0, "end": 20.0, "text": "How are you?"},  # small gap
        ]
        result = assign_speaker_labels(transcript, [])
        assert len(result) == 3
        assert result[0]["speaker"] == "Speaker_A"
        assert result[1]["speaker"] == "Speaker_B"  # switched on gap
        assert result[2]["speaker"] == "Speaker_B"  # no gap, same speaker

    def test_diarization_overlap_assignment(self):
        """Speaker is assigned based on temporal overlap."""
        transcript = [
            {"start": 0.0, "end": 5.0, "text": "Welcome."},
            {"start": 5.5, "end": 10.0, "text": "Thanks."},
        ]
        speaker_segments = [
            {"start": 0.0, "end": 5.2, "speaker": "SPEAKER_00"},
            {"start": 5.3, "end": 10.0, "speaker": "SPEAKER_01"},
        ]
        result = assign_speaker_labels(transcript, speaker_segments)
        assert result[0]["speaker"] == "Speaker_A"
        assert result[1]["speaker"] == "Speaker_B"

    def test_normalizes_speaker_labels(self):
        """Raw speaker labels are normalized to Speaker_A, Speaker_B, etc."""
        transcript = [
            {"start": 0.0, "end": 5.0, "text": "A"},
            {"start": 5.0, "end": 10.0, "text": "B"},
            {"start": 10.0, "end": 15.0, "text": "A again"},
        ]
        speaker_segments = [
            {"start": 0.0, "end": 5.0, "speaker": "SPEAKER_01"},
            {"start": 5.0, "end": 10.0, "speaker": "SPEAKER_00"},
            {"start": 10.0, "end": 15.0, "speaker": "SPEAKER_01"},
        ]
        result = assign_speaker_labels(transcript, speaker_segments)
        # Same raw speaker should get same normalized label
        assert result[0]["speaker"] == result[2]["speaker"]
        assert result[0]["speaker"] != result[1]["speaker"]


class TestAggregateWordSegments:
    def test_empty_words(self):
        assert _aggregate_word_segments([]) == []

    def test_single_speaker(self):
        words = [
            {"start": 0.0, "end": 0.5, "speaker": "SPEAKER_00", "word": "hello"},
            {"start": 0.6, "end": 1.0, "speaker": "SPEAKER_00", "word": "world"},
        ]
        result = _aggregate_word_segments(words)
        assert len(result) == 1
        assert result[0]["speaker"] == "SPEAKER_00"
        assert result[0]["start"] == 0.0
        assert result[0]["end"] == 1.0

    def test_speaker_change(self):
        words = [
            {"start": 0.0, "end": 1.0, "speaker": "SPEAKER_00", "word": "hi"},
            {"start": 1.5, "end": 2.5, "speaker": "SPEAKER_01", "word": "hello"},
            {"start": 3.0, "end": 4.0, "speaker": "SPEAKER_00", "word": "bye"},
        ]
        result = _aggregate_word_segments(words)
        assert len(result) == 3


class TestFallbackSpeakerAssignment:
    def test_empty(self):
        assert _fallback_speaker_assignment([]) == []

    def test_alternates_on_gaps(self):
        segments = [
            {"start": 0.0, "end": 5.0, "text": "A"},
            {"start": 10.0, "end": 15.0, "text": "B"},  # 5s gap
            {"start": 16.0, "end": 20.0, "text": "C"},  # 1s gap
        ]
        result = _fallback_speaker_assignment(segments)
        assert result[0]["speaker"] == "Speaker_A"
        assert result[1]["speaker"] == "Speaker_B"
        assert result[2]["speaker"] == "Speaker_B"  # small gap, no switch


class TestProviderRouting:
    def test_sherpa_provider_returns_its_segments(self, monkeypatch):
        from src.ai import diarization_sherpa, diarizer

        seen = {}

        def fake(audio, return_embeddings=False, **kw):
            seen["emb"] = return_embeddings
            return [{"start": 0.0, "end": 1.0, "speaker": "SPEAKER_0"}]

        monkeypatch.setattr(diarization_sherpa, "diarize_segments", fake)
        out = diarizer.diarize_audio(b"x", provider="3dspeaker_cam", return_embeddings=True)
        assert out == [{"start": 0.0, "end": 1.0, "speaker": "SPEAKER_0"}]
        assert seen["emb"] is True

    def test_sherpa_failure_returns_empty(self, monkeypatch):
        from src.ai import diarization_sherpa, diarizer

        def boom(*a, **k):
            raise RuntimeError("model missing")

        monkeypatch.setattr(diarization_sherpa, "diarize_segments", boom)
        assert diarizer.diarize_audio(b"x", provider="3dspeaker_cam") == []

    def test_unrouted_provider_skips_pyannote(self, monkeypatch):
        from src.ai import diarizer

        monkeypatch.setattr(diarizer, "_get_pyannote_diarizer", lambda: pytest.fail("pyannote used"))
        assert diarizer.diarize_audio(b"x", provider="nvidia_nim_diarization") == []


def test_sherpa_provider_is_selectable():
    from src.pipeline_config.registry import Component, get_provider

    assert get_provider(Component.DIARIZATION, "3dspeaker_cam").implemented


def test_cam_provider_uses_tighter_reconciliation_threshold():
    from src.ai.speaker_reconciliation import RECONCILIATION_THRESHOLD, threshold_for

    assert threshold_for("3dspeaker_cam") < threshold_for("pyannote_community_1")
    assert threshold_for(None) == RECONCILIATION_THRESHOLD


def test_voiceprint_provider_maps_to_engine_and_is_selectable():
    from src.ai.voiceprint import engine_for_provider
    from src.pipeline_config.registry import Component, get_provider

    assert engine_for_provider("wespeaker_resnet293") == "wespeaker_resnet293"
    assert engine_for_provider("pyannote_embedding") == "pyannote"
    for key in ("3dspeaker_eres2netv2", "wespeaker_resnet293"):
        assert get_provider(Component.VOICEPRINT, key).implemented


def test_missing_model_fails_loudly_and_names_the_download_command(monkeypatch, tmp_path):
    from src.ai import diarization_sherpa, diarizer
    from src.ai.model_downloads import ModelNotDownloaded

    monkeypatch.setattr(diarization_sherpa, "SEGMENTATION_FILE", tmp_path / "nope.onnx")
    with pytest.raises(ModelNotDownloaded, match="model_downloads"):
        diarizer.diarize_audio(b"x", provider="3dspeaker_cam")


def test_download_catalog_lists_every_speaker_model():
    from src.ai.model_downloads import catalog

    assert set(catalog()) == {
        "pyannote_segmentation", "campplus", "3dspeaker_eres2netv2", "wespeaker_resnet293", "sortformer_4spk_v2",
    }


class TestSortformer:
    def test_features_shape_and_range(self):
        import numpy as np
        from src.ai import diarization_sortformer as sf

        feats = sf.log_mel(np.random.default_rng(0).normal(0, 0.1, 16000).astype(np.float32))
        assert feats.shape == (101, 128)
        assert np.isfinite(feats).all()

    def test_mel_filterbank_is_slaney_normalised(self):
        from src.ai import diarization_sortformer as sf

        basis = sf._mel_basis()
        assert basis.shape == (128, 257)
        assert (basis >= 0).all() and (basis.sum(axis=1) > 0).all()

    def test_regions_use_onset_and_minimum_length(self):
        import numpy as np
        from src.ai import diarization_sortformer as sf

        preds = np.zeros((40, 4), dtype=np.float32)
        preds[5:20, 1] = 0.9   # 15 frames = 1.2 s
        preds[30:32, 2] = 0.9  # 2 frames = 0.16 s, too short
        spans = sf.window_regions(preds, offset_seconds=10.0)
        assert list(spans) == [1]
        assert spans[1][0] == pytest.approx((10.4, 11.6))

    def test_routing_and_missing_model(self, monkeypatch, tmp_path):
        from src.ai import diarization_sortformer as sf, diarizer
        from src.ai.model_downloads import ModelNotDownloaded

        monkeypatch.setattr(sf, "diarize_segments", lambda a, return_embeddings=False: [{"start": 0, "end": 1, "speaker": "SPEAKER_0"}])
        assert diarizer.diarize_audio(b"x", provider="nemo_sortformer")[0]["speaker"] == "SPEAKER_0"
        monkeypatch.undo()
        monkeypatch.setattr(sf, "MODEL_FILE", tmp_path / "missing.onnx")
        monkeypatch.setattr(sf, "_session", None)
        with pytest.raises(ModelNotDownloaded):
            sf._get_session()

    def test_sortformer_in_download_catalog_and_selectable(self):
        from src.ai.model_downloads import catalog
        from src.pipeline_config.registry import Component, get_provider
        from src.services import speaker_models

        assert "sortformer_4spk_v2" in catalog()
        assert get_provider(Component.DIARIZATION, "nemo_sortformer").implemented
        assert speaker_models.entry("nemo_sortformer").setting == "diarization_provider"


def test_sortformer_folds_stray_speakers_into_the_closest_real_one():
    import numpy as np
    from src.ai.diarization_sortformer import _fold_small_speakers

    a, b, stray = [1.0, 0.0], [0.0, 1.0], [0.1, 0.9]
    seg = lambda sp, d, v: {"start": 0.0, "end": d, "speaker": sp, "embedding": v}
    windows = [[seg("S0", 30, a), seg("S1", 20, b), seg("S2", 1, stray)]]
    mapping = {"0:S0": "Speaker_A", "0:S1": "Speaker_B", "0:S2": "Speaker_C"}
    assert _fold_small_speakers(windows, mapping)["0:S2"] == "Speaker_B"
