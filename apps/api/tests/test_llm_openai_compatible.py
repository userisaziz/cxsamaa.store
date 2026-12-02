"""Open-weight LLM client, tested with httpx.MockTransport (no network)."""

import json

import httpx
import pytest

from src.ai.llm_openai_compatible import LLMError, OpenAICompatibleLLM
from src.pipeline_config.registry import Component, get_provider
from src.pipeline_config.settings import PipelineSettings


def _client(handler, **kwargs):
    return OpenAICompatibleLLM(
        "http://llm.local:8000/v1/",
        "qwen2.5-7b-instruct",
        api_key=kwargs.pop("api_key", ""),
        transport=httpx.MockTransport(handler),
    )


def test_chat_posts_to_chat_completions_and_returns_content():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})

    out = _client(handler, api_key="k").chat([{"role": "user", "content": "x"}])
    assert out == "hi"
    assert seen["url"] == "http://llm.local:8000/v1/chat/completions"
    assert seen["body"]["model"] == "qwen2.5-7b-instruct"
    assert seen["auth"] == "Bearer k"


def test_no_auth_header_when_no_key():
    def handler(request):
        assert "authorization" not in request.headers
        return httpx.Response(200, json={"choices": [{"message": {"content": ""}}]})

    _client(handler).chat([{"role": "user", "content": "x"}])


def test_json_mode_is_passed_through():
    def handler(request):
        assert json.loads(request.content)["response_format"] == {"type": "json_object"}
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    _client(handler).chat(
        [{"role": "user", "content": "x"}], response_format={"type": "json_object"}
    )


def test_http_error_raises_llm_error():
    def handler(request):
        return httpx.Response(503, text="overloaded")

    with pytest.raises(LLMError, match="HTTP 503"):
        _client(handler).chat([{"role": "user", "content": "x"}])


def test_unreachable_server_raises_llm_error():
    def handler(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(LLMError, match="unreachable"):
        _client(handler).chat([{"role": "user", "content": "x"}])


def test_malformed_response_raises_llm_error():
    def handler(request):
        return httpx.Response(200, json={"choices": []})

    with pytest.raises(LLMError, match="no message content"):
        _client(handler).chat([{"role": "user", "content": "x"}])


def test_base_url_must_be_http():
    with pytest.raises(ValueError):
        OpenAICompatibleLLM("localhost:8000", "m")


def test_model_is_required():
    with pytest.raises(ValueError):
        OpenAICompatibleLLM("http://localhost:8000/v1", "")


def test_open_weights_provider_is_implemented():
    assert get_provider(Component.LLM, "openai_compatible_open_weights").implemented


def test_hosted_llm_can_be_turned_off_for_open_weights():
    settings = PipelineSettings(
        stt_provider="faster_whisper",
        llm_provider="openai_compatible_open_weights",
        llm_base_url="http://localhost:8000/v1",
        llm_model="qwen2.5-7b-instruct",
        allow_hosted_closed_providers=False,
    )
    assert settings.allow_hosted_closed_providers is False


def test_open_weights_llm_needs_url_and_model():
    with pytest.raises(ValueError, match="llm_base_url"):
        PipelineSettings(
            stt_provider="faster_whisper",
            llm_provider="openai_compatible_open_weights",
            llm_model="m",
            allow_hosted_closed_providers=False,
        )
    with pytest.raises(ValueError, match="llm_model"):
        PipelineSettings(
            stt_provider="faster_whisper",
            llm_provider="openai_compatible_open_weights",
            llm_base_url="http://localhost:8000/v1",
            allow_hosted_closed_providers=False,
        )
