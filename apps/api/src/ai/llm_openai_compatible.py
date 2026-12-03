"""OpenAI-compatible chat client for open-weight LLMs (decision D27).

Works with any server that speaks POST {base_url}/chat/completions: vLLM,
Ollama (its /v1 endpoint), llama.cpp server, LM Studio. The base URL and model
come from the admin settings, so no code change is needed to switch models.
"""

from __future__ import annotations

import httpx


class LLMError(Exception):
    """The LLM server failed or returned something unusable."""


class OpenAICompatibleLLM:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout: float = 120.0,
        transport: httpx.BaseTransport | None = None,
        default_temperature: float = 0.1,
        default_max_tokens: int = 1024,
    ):
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("base_url must start with http:// or https://")
        if not model:
            raise ValueError("model is required")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.default_temperature = default_temperature
        self.default_max_tokens = default_max_tokens
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self._client = httpx.Client(
            base_url=self.base_url,
            headers=headers,
            timeout=timeout,
            transport=transport,
        )

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.1,
        max_tokens: int = 1024,
        response_format: dict | None = None,
    ) -> str:
        payload: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format:
            payload["response_format"] = response_format
        try:
            resp = self._client.post("/chat/completions", json=payload)
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM server unreachable: {exc}") from exc
        if resp.status_code != 200:
            raise LLMError(
                f"LLM server returned HTTP {resp.status_code}: {resp.text[:200]}"
            )
        try:
            return resp.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMError("LLM response had no message content") from exc

    def close(self) -> None:
        self._client.close()
