"""Route LLM calls to the provider the recording's run was pinned to.

Stage functions do not know the recording they serve, so the stage runner
sets a context variable around each stage. The shared LLM client asks this
module which LLM to use. With no context (tests, scripts) or with the
environment provider, it returns None and the existing client is used.
"""

from __future__ import annotations

import contextvars
import threading
from contextlib import contextmanager
from typing import Callable, Iterator

from src.ai.llm_openai_compatible import OpenAICompatibleLLM

_current_recording: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "llm_recording", default=None
)
_clients: dict[tuple[str, str], OpenAICompatibleLLM] = {}
_lock = threading.Lock()


@contextmanager
def llm_run_context(recording_id: str) -> Iterator[None]:
    token = _current_recording.set(recording_id)
    try:
        yield
    finally:
        _current_recording.reset(token)


def with_run_context(func: Callable[[str], None]) -> Callable[[str], None]:
    """Wrap a stage function so its LLM calls use this recording's pinned provider."""

    def wrapper(recording_id: str):
        with llm_run_context(recording_id):
            return func(recording_id)

    wrapper.__name__ = getattr(func, "__name__", "stage")
    return wrapper


def _make_client(
    base_url: str,
    model: str,
    api_key: str,
    *,
    timeout: float,
    temperature: float,
    max_tokens: int,
) -> OpenAICompatibleLLM:
    key = (base_url, model, timeout, temperature, max_tokens)
    with _lock:
        if key not in _clients:
            _clients[key] = OpenAICompatibleLLM(
                base_url,
                model,
                api_key=api_key,
                timeout=timeout,
                default_temperature=temperature,
                default_max_tokens=max_tokens,
            )
        return _clients[key]


def current_run_llm() -> OpenAICompatibleLLM | None:
    """The open-weight client for the current run, or None to use the default client."""
    recording_id = _current_recording.get()
    if recording_id is None:
        return None
    from src.services.llm_catalog import resolve_api_key
    from src.services.pipeline_settings import get_run_settings_sync

    active = get_run_settings_sync(recording_id)
    if active.llm_provider != "openai_compatible_open_weights":
        return None
    return _make_client(
        active.llm_base_url,
        active.llm_model,
        resolve_api_key(active.llm_base_url, active.llm_model),
        timeout=float(active.llm_timeout_seconds),
        temperature=active.llm_temperature,
        max_tokens=active.llm_max_tokens,
    )
