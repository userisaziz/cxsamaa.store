"""Parakeet output shaping: tokens to words, words to sentences, confidence."""

import math

from src.ai.stt_parakeet import group_words, split_segments


def test_leading_space_starts_a_new_word():
    words = group_words(
        [" G", "ood", " m", "or", "ning"], [0.0, 0.2, 0.4, 0.5, 0.7], None, 1.0
    )
    assert [w["word"] for w in words] == ["Good", "morning"]
    assert words[0]["start"] == 0.0 and words[0]["end"] == 0.4
    assert words[1]["start"] == 0.4 and words[1]["end"] == 1.0


def test_confidence_is_exp_of_mean_token_logprob():
    logps = [math.log(0.9), math.log(0.5)]
    words = group_words([" hi", "!"], [0.0, 0.3], logps, 0.6)
    expected = math.exp((math.log(0.9) + math.log(0.5)) / 2)
    assert math.isclose(words[0]["confidence"], expected, rel_tol=1e-6)


def test_confidence_is_none_without_token_probabilities():
    words = group_words([" hi"], [0.0], None, 0.5)
    assert words[0]["confidence"] is None


def test_sentences_split_after_terminal_punctuation():
    words = group_words(
        [" Good", " morning", ".", " How", " are", " you", "?"],
        [0.0, 0.3, 0.6, 1.0, 1.2, 1.4, 1.6],
        None,
        2.0,
    )
    segments = split_segments(words)
    assert [s["text"] for s in segments] == ["Good morning.", "How are you?"]
    assert segments[0]["start"] == 0.0 and segments[1]["end"] == 1.6


def test_trailing_words_without_punctuation_form_a_segment():
    words = group_words([" no", " stop"], [0.0, 0.2], None, 0.4)
    assert split_segments(words)[0]["text"] == "no stop"


def test_a_word_before_a_long_silence_does_not_stretch_across_it():
    tokens = [" bye", ".", " hello"]
    words = group_words(tokens, [0.0, 0.2, 30.0], None, 31.0)
    assert words[0]["start"] == 0.0
    assert words[0]["end"] <= 0.2 + 0.4 + 1e-6  # not 30.0
    assert words[1]["start"] == 30.0


def test_trailing_punctuation_stamped_after_a_silence_does_not_move_the_word_end():
    # The model emits the "." only when speech resumes, 40 seconds later.
    tokens = [" bye", ".", " hello"]
    words = group_words(tokens, [0.0, 40.0, 41.0], None, 42.0)
    assert words[0]["word"] == "bye."
    assert words[0]["end"] <= 0.4 + 1e-6
    assert words[1]["start"] == 41.0
