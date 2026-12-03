"""Local bridge that lets a command-line agent act as the pipeline's language model.

It serves the OpenAI chat-completions shape on 127.0.0.1, so the admin setting
"open-weight model" can point at it. Each request runs one fixed command (for
example ``claude -p`` or another agent CLI that reads a prompt on stdin) and
returns its output as the assistant message.

Security: the command comes only from the server's environment, never from a
request. The server binds to loopback. Prompts (which can include transcript
text) are sent to whatever service the CLI uses, so check that service's terms
before pointing real recordings at it.

    CLI_BRAIN_COMMAND="claude -p" CLI_BRAIN_PORT=8765 python tools/cli_brain.py
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROLE_LABELS = {"system": "SYSTEM", "user": "USER", "assistant": "ASSISTANT"}
JSON_HINT = "Respond with only valid JSON. No prose, no code fences."


def build_prompt(messages: list[dict], json_mode: bool = False) -> str:
    """Flatten chat messages into one prompt the CLI can read from stdin."""
    parts = []
    for m in messages:
        role = ROLE_LABELS.get(str(m.get("role", "user")), "USER")
        parts.append(f"[{role}]\n{m.get('content', '')}")
    if json_mode:
        parts.append(f"[INSTRUCTION]\n{JSON_HINT}")
    return "\n\n".join(parts)


def run_command(command: list[str], prompt: str, timeout: float) -> str:
    """Run the fixed command with the prompt on stdin and return its stdout."""
    proc = subprocess.run(
        command,
        input=prompt,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"command exited {proc.returncode}: {proc.stderr.strip()[:300]}"
        )
    return proc.stdout.strip()


class LongLivedAgent:
    """One command-line agent kept running, so each request skips the start-up cost.

    The agent speaks stream-json on stdin and stdout (Claude Code does). It keeps
    its conversation between messages, which would leak one request into the next,
    so it is cleared after every answer. The clear runs in the background right
    away; a request that arrives before it finishes clears first, so no request ever
    sees an earlier one.

    A timeout or a broken pipe kills the process; the next request starts a new one.
    """

    def __init__(self, command: list[str], timeout: float):
        self.command = command
        self.timeout = timeout
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._needs_clear = False

    def _start(self) -> None:
        self._proc = subprocess.Popen(
            self.command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        self._needs_clear = False

    def _stop(self) -> None:
        proc, self._proc = self._proc, None
        if proc is not None:
            try:
                proc.kill()
            except OSError:
                pass

    def _send(self, text: str) -> str:
        """Send one message and read until its result. The lock must be held."""
        if self._proc is None or self._proc.poll() is not None:
            self._start()
        assert self._proc is not None and self._proc.stdin and self._proc.stdout
        message = {
            "type": "user",
            "message": {"role": "user", "content": [{"type": "text", "text": text}]},
        }
        self._proc.stdin.write(json.dumps(message) + "\n")
        self._proc.stdin.flush()
        deadline = time.monotonic() + self.timeout
        result_box: list[str] = []

        def reader() -> None:
            assert self._proc and self._proc.stdout
            for line in self._proc.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get("type") == "result":
                    result_box.append(str(event.get("result", "")))
                    return

        thread = threading.Thread(target=reader, daemon=True)
        thread.start()
        thread.join(max(0.0, deadline - time.monotonic()))
        if not result_box:
            self._stop()
            raise subprocess.TimeoutExpired(self.command, self.timeout)
        return result_box[0].strip()

    def _clear_if_needed(self) -> None:
        if self._needs_clear:
            self._send("/clear")
            self._needs_clear = False

    def _background_clear(self) -> None:
        with self._lock:
            try:
                self._clear_if_needed()
            except (subprocess.TimeoutExpired, OSError, AssertionError):
                self._stop()

    def ask(self, prompt: str) -> str:
        with self._lock:
            try:
                self._clear_if_needed()
                answer = self._send(prompt)
            except (OSError, AssertionError) as exc:
                self._stop()
                raise RuntimeError(f"agent process failed: {exc}") from exc
            self._needs_clear = True
        threading.Thread(target=self._background_clear, daemon=True).start()
        return answer

    def close(self) -> None:
        with self._lock:
            self._stop()


def completion_body(model: str, content: str) -> dict:
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:24]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def make_handler(
    command: list[str],
    model_name: str,
    timeout: float,
    agent: "LongLivedAgent | None" = None,
):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802 - http.server naming
            if self.path.rstrip("/") == "/v1/models":
                self._send(
                    200,
                    {"object": "list", "data": [{"id": model_name, "object": "model"}]},
                )
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path.rstrip("/") != "/v1/chat/completions":
                self._send(404, {"error": "not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                req = json.loads(self.rfile.read(length) or b"{}")
                messages = req.get("messages") or []
                if not messages:
                    self._send(400, {"error": "messages is required"})
                    return
                json_mode = (req.get("response_format") or {}).get(
                    "type"
                ) == "json_object"
                prompt = build_prompt(messages, json_mode=json_mode)
                content = (
                    agent.ask(prompt)
                    if agent
                    else run_command(command, prompt, timeout)
                )
            except subprocess.TimeoutExpired:
                self._send(504, {"error": f"command timed out after {timeout:.0f}s"})
                return
            except (ValueError, RuntimeError, OSError) as exc:
                self._send(502, {"error": str(exc)})
                return
            self._send(200, completion_body(req.get("model") or model_name, content))

        def log_message(self, fmt: str, *args) -> None:  # keep the console quiet
            return

    return Handler


def serve() -> None:
    command = shlex.split(os.environ.get("CLI_BRAIN_COMMAND", "claude -p"))
    host = os.environ.get("CLI_BRAIN_HOST", "127.0.0.1")
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit("CLI_BRAIN_HOST must be a loopback address")
    port = int(os.environ.get("CLI_BRAIN_PORT", "8765"))
    timeout = float(os.environ.get("CLI_BRAIN_TIMEOUT", "180"))
    model_name = os.environ.get("CLI_BRAIN_MODEL_NAME", "cli-agent")
    # CLI_BRAIN_PERSISTENT=1 keeps one agent running between requests. It needs an
    # agent that speaks stream-json (Claude Code does), so it is off by default and
    # any other command runs once per request.
    agent = None
    if os.environ.get("CLI_BRAIN_PERSISTENT") == "1":
        stream_command = command + [
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--verbose",
        ]
        agent = LongLivedAgent(stream_command, timeout)
    server = ThreadingHTTPServer(
        (host, port), make_handler(command, model_name, timeout, agent)
    )
    mode = "persistent" if agent else "one process per request"
    print(f"CLI brain on http://{host}:{port}/v1 running: {' '.join(command)} ({mode})")
    server.serve_forever()


if __name__ == "__main__":
    serve()
