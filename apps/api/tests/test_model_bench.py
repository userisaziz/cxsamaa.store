"""Word error rate for the model bench."""

import pytest

from src.services.model_bench import REFERENCE, word_error_rate


def test_identical_text_has_no_errors():
    assert word_error_rate("Good morning, welcome.", "good morning welcome") == 0.0


def test_one_substitution_in_four_words_is_a_quarter():
    assert word_error_rate("a b c d", "a b x d") == pytest.approx(0.25)


def test_a_missing_word_and_an_extra_word_count():
    assert word_error_rate("a b c", "a c") == pytest.approx(1 / 3)
    assert word_error_rate("a b c", "a b c d") == pytest.approx(1 / 3)


def test_empty_reference_and_hypothesis():
    assert word_error_rate("", "") == 0.0
    assert word_error_rate("", "word") == 1.0


def test_the_reference_text_ships_with_the_clip():
    assert "welcome to our store" in REFERENCE.read_text().lower()


def test_verify_files_flags_a_corrupt_file(tmp_path):
    import hashlib

    from src.services.speech_catalog import verify_files

    good = tmp_path / "model.bin"
    good.write_bytes(b"weights")
    bad = tmp_path / "tokens.txt"
    bad.write_bytes(b"changed")
    expected = {
        "model.bin": hashlib.sha256(b"weights").hexdigest(),
        "tokens.txt": hashlib.sha256(b"original").hexdigest(),
    }
    verified, mismatched = verify_files(expected, tmp_path)
    assert verified is False
    assert mismatched == ["tokens.txt"]


def test_verified_only_when_something_was_actually_checked(tmp_path):
    from src.services.speech_catalog import verify_files

    assert verify_files({}, tmp_path) == (False, [])
    (tmp_path / "model.bin").write_bytes(b"x")
    import hashlib

    ok = {"model.bin": hashlib.sha256(b"x").hexdigest()}
    assert verify_files(ok, tmp_path) == (True, [])
