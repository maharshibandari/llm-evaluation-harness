"""Offline mock provider.

The mock is **not a model**. It replays hand-written canned answers, one
sequence of steps per case, and it simulates the things a real API charges you
for or fails at:

* latency, from the step's ``latency_ms`` or a deterministic hash of
  ``(case_id, attempt)`` inside a configured range;
* failures, from a step's ``error`` kind (``rate_limit``, ``server_error``,
  ``timeout``, ``auth``, ``bad_request``, ``network``);
* token counts, estimated with a fixed rule, and therefore simulated.

Because latency and failures come from the script, a run is reproducible: the
same dataset plus the same script produce the same outputs, retries and costs.
"""

from __future__ import annotations

import hashlib
import json
import random
import time
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from ..types import (
    RETRYABLE_ERROR_KINDS,
    ChatRequest,
    Completion,
    ProviderError,
    Usage,
    estimate_tokens,
)

#: Variants exist so threshold calibration can measure how each metric behaves
#: on degraded answers. ``faithful`` is the only variant a normal run uses.
VARIANTS = ("faithful", "truncate", "shuffle", "noise", "empty")

_NOISE_SENTENCE = "I am not able to answer that from the information available."


class MockScriptError(ValueError):
    """The canned-response script is malformed or missing a case."""


def load_mock_script(path: str | Path) -> dict[str, Any]:
    """Load a canned-response script.

    Shape::

        {
          "meta": {"latency_ms_range": [40, 160]},
          "cases": {
            "core-fact-01": [{"text": "The Kestrel River."}],
            "ops-retry-01": [{"error": "rate_limit"}, {"text": "..."}]
          }
        }

    Each case maps to an ordered list of steps, consumed one per attempt. The
    last step repeats if a case is attempted more times than it has steps.
    """

    path = Path(path)
    if not path.exists():
        raise MockScriptError(f"{path}: mock script not found")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise MockScriptError(f"{path}: invalid JSON ({exc.msg})") from exc
    if not isinstance(raw, dict) or not isinstance(raw.get("cases"), dict):
        raise MockScriptError(f"{path}: expected an object with a 'cases' mapping")
    for case_id, steps in raw["cases"].items():
        if not isinstance(steps, list) or not steps:
            raise MockScriptError(f"{path}: case {case_id!r} needs a non-empty step list")
        for index, step in enumerate(steps, start=1):
            if not isinstance(step, dict):
                raise MockScriptError(f"{path}: {case_id} step {index} must be an object")
            if "error" in step:
                kind = step["error"]
                if kind not in RETRYABLE_ERROR_KINDS:
                    raise MockScriptError(
                        f"{path}: {case_id} step {index} has unknown error kind {kind!r}"
                    )
            elif "text" not in step:
                raise MockScriptError(
                    f"{path}: {case_id} step {index} needs 'text' or 'error'"
                )
    raw.setdefault("meta", {})
    return raw


class MockProvider:
    """Replays canned answers and simulates latency, failures and tokens."""

    name = "mock"

    def __init__(
        self,
        script: Mapping[str, Any],
        model: str = "mock-gpt-small",
        variant: str = "faithful",
        seed: int = 7,
        time_scale: float = 1.0,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        if variant not in VARIANTS:
            raise ValueError(f"unknown variant {variant!r}; expected one of {VARIANTS}")
        self.model = model
        self.variant = variant
        self.seed = seed
        self.time_scale = float(time_scale)
        self._sleep_fn = sleep or time.sleep
        self._cases: dict[str, list[dict[str, Any]]] = {
            case_id: list(steps) for case_id, steps in script["cases"].items()
        }
        meta = script.get("meta") or {}
        low, high = meta.get("latency_ms_range", (40, 160))
        self._latency_range = (int(low), int(high))
        self._calls: dict[str, int] = {}
        #: Every call the harness made, in order. Tests and debugging read this.
        self.calls: list[dict[str, Any]] = []

    # -- provider interface -------------------------------------------------
    def describe(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "model": self.model,
            "variant": self.variant,
            "seed": self.seed,
            "simulated": True,
            "latency_ms_range": list(self._latency_range),
            "cases_in_script": len(self._cases),
        }

    def complete(
        self, request: ChatRequest, timeout_s: float | None = None
    ) -> Completion:
        steps = self._cases.get(request.case_id)
        if not steps:
            raise ProviderError(
                f"mock has no canned response for case {request.case_id!r}",
                kind="bad_request",
            )
        attempt = self._calls.get(request.case_id, 0) + 1
        self._calls[request.case_id] = attempt
        step = steps[min(attempt - 1, len(steps) - 1)]
        latency_ms = float(step.get("latency_ms") or self._latency_for(request.case_id, attempt))
        usage = self._usage_for(step, request, step.get("text", ""))

        record: dict[str, Any] = {
            "case_id": request.case_id,
            "attempt": attempt,
            "latency_ms": latency_ms,
            "timeout_s": timeout_s,
        }
        self.calls.append(record)

        if timeout_s is not None and latency_ms > timeout_s * 1000.0:
            # The client waits the whole timeout, then gives up. Nothing is
            # billed: the answer never arrived.
            self._sleep(timeout_s)
            record["error"] = "timeout"
            raise ProviderError(
                f"simulated timeout: {latency_ms:.0f}ms latency exceeded "
                f"{timeout_s * 1000:.0f}ms budget",
                kind="timeout",
            )

        self._sleep(latency_ms / 1000.0)

        if "error" in step:
            kind = step["error"]
            record["error"] = kind
            raise ProviderError(
                step.get("message") or f"simulated {kind} failure",
                kind=kind,
                retryable=step.get("retryable"),
                usage=usage if step.get("bill_failed") else Usage(),
            )

        text = self._render(step.get("text", ""))
        record["text"] = text
        return Completion(
            text=text,
            usage=usage,
            model=self.model,
            latency_ms=latency_ms,
            finish_reason=step.get("finish_reason", "stop"),
        )

    # -- internals ----------------------------------------------------------
    def _sleep(self, seconds: float) -> None:
        if self.time_scale <= 0 or seconds <= 0:
            return
        self._sleep_fn(seconds * self.time_scale)

    def _latency_for(self, case_id: str, attempt: int) -> int:
        digest = hashlib.sha256(f"{self.seed}:{case_id}:{attempt}".encode()).digest()
        span = self._latency_range[1] - self._latency_range[0] + 1
        return self._latency_range[0] + int.from_bytes(digest[:4], "big") % span

    def _usage_for(
        self, step: Mapping[str, Any], request: ChatRequest, text: str
    ) -> Usage:
        explicit = step.get("usage")
        if explicit:
            return Usage(
                prompt_tokens=int(explicit.get("prompt_tokens", 0)),
                completion_tokens=int(explicit.get("completion_tokens", 0)),
            )
        return Usage(
            prompt_tokens=estimate_tokens(request.prompt_text()),
            completion_tokens=estimate_tokens(text),
        )

    def _render(self, text: str) -> str:
        """Apply the calibration variant to a canned answer."""

        if self.variant == "faithful":
            return text
        if self.variant == "empty":
            return ""
        words = text.split()
        if not words:
            return text
        if self.variant == "truncate":
            keep = max(1, len(words) // 2)
            return " ".join(words[:keep])
        if self.variant == "shuffle":
            shuffled = list(words)
            random.Random(self.seed).shuffle(shuffled)
            return " ".join(shuffled)
        if self.variant == "noise":
            return _NOISE_SENTENCE
        raise AssertionError(f"unhandled variant {self.variant!r}")


def script_from_answers(
    answers: Mapping[str, Sequence[str | Mapping[str, Any]]],
    latency_ms_range: tuple[int, int] = (40, 160),
) -> dict[str, Any]:
    """Build a script from ``{case_id: [answer, ...]}``; strings become text
    steps. Used by tests and by ``scripts/build_mock_script.py``."""

    cases: dict[str, list[dict[str, Any]]] = {}
    for case_id, steps in answers.items():
        converted: list[dict[str, Any]] = []
        for step in steps:
            converted.append({"text": step} if isinstance(step, str) else dict(step))
        cases[case_id] = converted
    return {"meta": {"latency_ms_range": list(latency_ms_range)}, "cases": cases}
