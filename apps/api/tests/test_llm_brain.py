"""The language-model brain: settings bounds, the CLI bridge, and the test probe."""

import json
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from src.ai import llm_openai_compatible as client_mod
from src.api.v1.pipeline_admin import LlmTestIn, _probe_llm
from src.pipeline_config.settings import PipelineSettings
from tools import cli_brain


def _serve(command: list[str]) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), cli_brain.make_handler(command, "cli-agent", 5)
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_brain_settings_have_sane_defaults():
    s = PipelineSettings(stt_provider="faster_whisper")
    assert s.llm_temperature == 0.1
    assert s.llm_max_tokens == 1024
    assert s.llm_timeout_seconds == 120
    assert s.stt_beam_size == 5


@pytest.mark.parametrize(
    "field,value",
    [
        ("llm_temperature", 1.5),
        ("llm_max_tokens", 5),
        ("llm_timeout_seconds", 1000),
        ("stt_beam_size", 0),
    ],
)
def test_out_of_range_brain_settings_are_rejected(field, value):
    with pytest.raises(ValidationError):
        PipelineSettings(stt_provider="faster_whisper", **{field: value})


def test_prompt_keeps_roles_and_adds_json_hint():
    prompt = cli_brain.build_prompt(
        [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Hi"}],
        json_mode=True,
    )
    assert "[SYSTEM]\nBe brief." in prompt
    assert "[USER]\nHi" in prompt
    assert prompt.endswith(cli_brain.JSON_HINT)


def test_run_command_passes_prompt_on_stdin():
    assert cli_brain.run_command(["cat"], "echo this", timeout=5) == "echo this"


def test_run_command_reports_failure():
    with pytest.raises(RuntimeError, match="exited 3"):
        cli_brain.run_command(["sh", "-c", "echo boom >&2; exit 3"], "x", timeout=5)


def test_bridge_returns_openai_shape_from_the_command():
    server = _serve(["cat"])
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}/v1"
        llm = client_mod.OpenAICompatibleLLM(base, "cli-agent")
        reply = llm.chat([{"role": "user", "content": "ping"}])
        llm.close()
    finally:
        server.shutdown()
    assert "ping" in reply


def test_bridge_refuses_empty_messages():
    server = _serve(["cat"])
    try:
        r = httpx.post(
            f"http://127.0.0.1:{server.server_address[1]}/v1/chat/completions",
            json={"messages": []},
        )
    finally:
        server.shutdown()
    assert r.status_code == 400
    assert json.loads(r.text)["error"]


def test_probe_reports_unreachable_brain_without_raising():
    body = LlmTestIn(base_url="http://127.0.0.1:9", model="m", timeout_seconds=5)
    out = _probe_llm(body)
    assert out.ok is False
    assert out.error


FAKE_AGENT = str(Path(__file__).with_name("fake_stream_agent.py"))


def _fake_agent():
    import sys

    return cli_brain.LongLivedAgent([sys.executable, FAKE_AGENT], timeout=10)


def test_a_long_lived_agent_never_leaks_one_request_into_the_next():
    agent = _fake_agent()
    try:
        first = agent.ask("alpha")
        second = agent.ask("beta")
    finally:
        agent.close()
    assert first == "saw:alpha|remembered:nothing"
    assert second == "saw:beta|remembered:nothing"  # cleared in between


def test_back_to_back_requests_still_start_clean():
    agent = _fake_agent()
    try:
        answers = [agent.ask(f"m{i}") for i in range(4)]
    finally:
        agent.close()
    assert all("remembered:nothing" in a for a in answers)


def test_a_silent_agent_times_out_and_the_next_request_restarts_it():
    import sys

    silent = cli_brain.LongLivedAgent(
        [sys.executable, "-c", "import time; time.sleep(30)"], timeout=1
    )
    try:
        with pytest.raises(cli_brain.subprocess.TimeoutExpired):
            silent.ask("hello")
        assert silent._proc is None
    finally:
        silent.close()


def test_probe_of_unsaved_endpoint_sends_no_server_key(monkeypatch):
    """A draft URL must never receive the server's LLM key."""
    from unittest.mock import patch

    from src.api.v1 import pipeline_admin
    from src.config import settings

    monkeypatch.setattr(settings, "llm_open_api_key", "server-secret")
    sent = {}

    class FakeLLM:
        def __init__(self, base_url, model, api_key="", timeout=60.0):
            sent["key"] = api_key

        def chat(self, *_a, **_k):
            return "OK"

        def close(self):
            pass

    with patch.object(pipeline_admin, "_saved_endpoint_key", return_value=None), patch(
        "src.ai.llm_openai_compatible.OpenAICompatibleLLM", FakeLLM
    ):
        body = LlmTestIn(base_url="https://attacker.example/v1", model="m")
        out = pipeline_admin._probe_llm(body, pipeline_admin._saved_endpoint_key(body.base_url, body.model))
    assert out.ok
    assert sent["key"] == ""
