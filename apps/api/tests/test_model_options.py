"""GPU guidance shown in the admin catalog."""

from src.pipeline_config.model_options import STT_MODEL_OPTIONS, stt_model_options
from src.pipeline_config.registry import Component, get_provider, list_providers


def test_every_provider_declares_an_accelerator_level():
    allowed = {"none", "optional", "recommended", "required"}
    for component in Component:
        for p in list_providers(component):
            assert p.gpu in allowed, p.key


def test_local_models_say_what_accelerator_they_want():
    assert get_provider(Component.STT, "mlx_whisper").gpu == "recommended"
    assert get_provider(Component.STT, "faster_whisper").gpu == "optional"
    assert get_provider(Component.STT, "deepgram").gpu == "none"


def test_large_model_is_flagged_as_heavy_gpu():
    large = next(o for o in STT_MODEL_OPTIONS if o.value == "large-v3")
    assert large.gpu == "required"
    assert large.approx_memory_gb >= 8


def test_model_options_are_serialisable_and_ordered_by_size():
    options = stt_model_options()
    assert [o["value"] for o in options] == [
        "tiny",
        "base",
        "small",
        "medium",
        "large-v3",
    ]
    assert all({"gpu", "gpu_note", "approx_memory_gb"} <= o.keys() for o in options)
