"""A minimal OpenAI-compatible chat client built on ``urllib``.

No SDK, no third-party dependency. It speaks the ``/chat/completions`` shape
that OpenAI, vLLM, llama.cpp, Ollama's OpenAI shim, OpenRouter and friends all
accept, and it maps HTTP failures onto the harness error kinds so retry policy
lives in one place.

    provider = OpenAICompatibleProvider(
        base_url="http://localhost:8000/v1",
        model="my-model",
        api_key=os.environ.get("OPENAI_API_KEY"),
    )

The API key is read from the environment by the CLI (``--api-key-env``); it is
never written into a run artifact.
"""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from typing import Any, Mapping

from ..types import ChatRequest, Completion, ProviderError, Usage

DEFAULT_TIMEOUT_S = 30.0
MAX_ERROR_BODY = 400


def classify_status(status: int) -> str:
    """Map an HTTP status onto a harness error kind."""

    if status == 429:
        return "rate_limit"
    if status == 408:
        return "timeout"
    if status in (401, 403):
        return "auth"
    if 500 <= status <= 599:
        return "server_error"
    return "bad_request"


class OpenAICompatibleProvider:
    name = "openai-compatible"

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        extra_headers: Mapping[str, str] | None = None,
        user_agent: str = "llm-evaluation-harness/0.1",
    ) -> None:
        if not base_url:
            raise ValueError("base_url is required")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout_s = timeout_s
        self.extra_headers = dict(extra_headers or {})
        self.user_agent = user_agent

    @property
    def endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    def describe(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "model": self.model,
            "base_url": self.base_url,
            "authenticated": bool(self.api_key),
            "simulated": False,
        }

    def complete(
        self, request: ChatRequest, timeout_s: float | None = None
    ) -> Completion:
        body = request.to_openai_body()
        body["model"] = self.model
        payload = json.dumps(body).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": self.user_agent,
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        headers.update(self.extra_headers)

        http_request = urllib.request.Request(
            self.endpoint, data=payload, headers=headers, method="POST"
        )
        timeout = timeout_s if timeout_s is not None else self.timeout_s
        try:
            with urllib.request.urlopen(http_request, timeout=timeout) as response:
                raw = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = _read_error_body(exc)
            kind = classify_status(exc.code)
            raise ProviderError(
                f"HTTP {exc.code} from {self.endpoint}: {detail}",
                kind=kind,
                status=exc.code,
            ) from exc
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            kind = "timeout" if isinstance(reason, (TimeoutError, socket.timeout)) else "network"
            raise ProviderError(f"network error calling {self.endpoint}: {reason}", kind=kind) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise ProviderError(
                f"request to {self.endpoint} timed out after {timeout}s", kind="timeout"
            ) from exc

        return parse_completion(raw, model=self.model)


def _read_error_body(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read().decode("utf-8", errors="replace")
    except Exception:  # pragma: no cover - body already consumed or unreadable
        return "<no body>"
    text = " ".join(raw.split())
    return text[:MAX_ERROR_BODY] or "<empty body>"


def parse_completion(raw: str, model: str) -> Completion:
    """Parse an OpenAI-compatible response body.

    A malformed body is a provider failure, not an empty answer: scoring it as
    a wrong answer would hide a broken endpoint.
    """

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProviderError(
            f"response was not JSON: {exc.msg}", kind="server_error"
        ) from exc
    if not isinstance(payload, dict):
        raise ProviderError("response JSON was not an object", kind="server_error")

    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ProviderError("response had no choices", kind="server_error")
    first = choices[0] if isinstance(choices[0], dict) else {}
    message = first.get("message")
    if isinstance(message, dict):
        text = message.get("content")
    else:
        text = first.get("text")
    if not isinstance(text, str):
        raise ProviderError(
            "response choice had no string content", kind="server_error"
        )

    usage_raw = payload.get("usage") or {}
    usage = Usage(
        prompt_tokens=int(usage_raw.get("prompt_tokens") or 0),
        completion_tokens=int(usage_raw.get("completion_tokens") or 0),
    )
    return Completion(
        text=text,
        usage=usage,
        model=str(payload.get("model") or model),
        latency_ms=0.0,
        finish_reason=str(first.get("finish_reason") or "stop"),
    )
