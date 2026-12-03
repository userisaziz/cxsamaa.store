"""Format names fit the recordings.format column and stay readable."""

from src.services.audio_format import short_format


def test_mime_subtypes_are_shortened():
    assert short_format("audio/x-wav") == "wav"
    assert short_format("audio/mpeg") == "mp3"
    assert short_format("audio/mp4") == "mp4"


def test_falls_back_to_extension_then_unknown():
    assert short_format("application/octet-stream", "call.M4A") == "m4a"
    assert short_format(None, None) == "unknown"


def test_never_longer_than_the_column():
    assert (
        len(
            short_format(
                "application/x-something-very-long", "file.averyveryverylongext"
            )
        )
        <= 10
    )
