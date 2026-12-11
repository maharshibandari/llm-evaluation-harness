"""Core data types shared by providers, metrics and the runner.

Everything in this module is plain standard library: dataclasses, typing and
small helpers. The types are frozen where possible so a run record cannot be
mutated by accident while it is being scored or reported.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

#: How the harness classifies provider failures, and whether a retry can help.
RETRYABLE_ERROR_KINDS: Mapping[str, bool] = {
    "rate_limit": True,
    "server_error": True,
    "timeout": True,
    "network": True,
    "auth": False,
    "bad_request": False,
}

SYSTEM_PROMPT = (
    "You are a precise assistant answering evaluation questions. "
    "Answer in as few words as possible unless the question asks for a list, "
    "JSON or code. Never invent facts."
)


def estimate_tokens(text: str) -> int:
    """A deterministic, deliberately crude token estimate.

    The mock provider uses this so that token counts are reproducible. It is
    not a tokenizer: token counts in a mock run are simulated inputs, and the
    README says so.
    """

    if not text:
        return 0
    words = len(text.split())
    return max(1, int(round(words * 1.3)))


@dataclass(frozen=True)
class Message:
    role: str
    content: str

    def to_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}


@dataclass(frozen=True)
class ChatRequest:
    """One provider call. ``case_id`` travels with the request so a mock or a
    logging proxy can answer deterministically."""

    case_id: str
    model: str
    messages: tuple[Message, ...]
    temperature: float = 0.0
    max_tokens: int = 512

    @classmethod
    def for_case(
        cls,
        case: "Case",
        model: str,
        max_tokens: int = 512,
        system_prompt: str = SYSTEM_PROMPT,
    ) -> "ChatRequest":
        messages = (
            Message("system", system_prompt),
            Message("user", case.prompt),
        )
        return cls(
            case_id=case.id,
            model=model,
            messages=messages,
            max_tokens=max_tokens,
        )

    def to_openai_body(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": [m.to_dict() for m in self.messages],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

    def prompt_text(self) -> str:
        return "\n".join(m.content for m in self.messages)


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
        )

    def to_dict(self) -> dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass(frozen=True)
class Completion:
    text: str
    usage: Usage = Usage()
    model: str = ""
    latency_ms: float = 0.0
    finish_reason: str = "stop"


class ProviderError(Exception):
    """A provider call that did not produce a usable completion.

    ``kind`` is one of :data:`RETRYABLE_ERROR_KINDS`. ``usage`` carries tokens
    the provider billed for before failing, when it reports them, so cost
    accounting does not quietly drop a paid attempt.
    """

    def __init__(
        self,
        message: str,
        kind: str = "server_error",
        retryable: bool | None = None,
        usage: Usage | None = None,
        status: int | None = None,
    ) -> None:
        super().__init__(message)
        if kind not in RETRYABLE_ERROR_KINDS:
            raise ValueError(f"unknown error kind: {kind!r}")
        self.kind = kind
        self.retryable = (
            RETRYABLE_ERROR_KINDS[kind] if retryable is None else bool(retryable)
        )
        self.usage = usage or Usage()
        self.status = status

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "retryable": self.retryable,
            "message": str(self),
            "status": self.status,
        }


RUBRIC_CHECK_KINDS = (
    "contains_any",
    "contains_all",
    "not_contains",
    "regex",
    "max_words",
    "min_words",
    "json_keys",
    "starts_with",
)


@dataclass(frozen=True)
class RubricCheck:
    """One binary rubric item attached to a case."""

    kind: str
    params: Mapping[str, Any]
    check_id: str = ""

    def label(self) -> str:
        return self.check_id or f"{self.kind}:{_short_params(self.params)}"


def _short_params(params: Mapping[str, Any]) -> str:
    parts = []
    for key in sorted(params):
        value = params[key]
        if isinstance(value, (list, tuple)):
            rendered = "|".join(str(v) for v in value)
        else:
            rendered = str(value)
        parts.append(f"{key}={rendered}")
    return ",".join(parts)[:80]


@dataclass(frozen=True)
class Case:
    """One evaluation case: a prompt, a gold reference and optional rubric."""

    id: str
    category: str
    prompt: str
    reference: str
    rubric: tuple[RubricCheck, ...] = ()
    tags: tuple[str, ...] = ()

    def has_rubric(self) -> bool:
        return bool(self.rubric)


@dataclass
class Attempt:
    """A single provider call for a case, successful or not."""

    index: int
    ok: bool
    error_kind: str | None = None
    retryable: bool | None = None
    error_message: str | None = None
    usage: Usage = field(default_factory=Usage)
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    backoff_s: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "ok": self.ok,
            "error_kind": self.error_kind,
            "retryable": self.retryable,
            "error_message": self.error_message,
            "usage": self.usage.to_dict(),
            "cost_usd": round(self.cost_usd, 8),
            "latency_ms": round(self.latency_ms, 2),
            "backoff_s": round(self.backoff_s, 4),
        }


@dataclass
class CaseResult:
    """Everything the harness knows about one case after a run."""

    case_id: str
    category: str
    status: str = "pending"  # pending | ok | error
    output: str | None = None
    attempts: list[Attempt] = field(default_factory=list)
    scores: dict[str, float | None] = field(default_factory=dict)
    rubric_detail: list[dict[str, Any]] = field(default_factory=list)
    error_kind: str | None = None
    error_message: str | None = None
    duration_ms: float = 0.0

    @property
    def usage(self) -> Usage:
        total = Usage()
        for attempt in self.attempts:
            total = total + attempt.usage
        return total

    @property
    def cost_usd(self) -> float:
        return sum(attempt.cost_usd for attempt in self.attempts)

    @property
    def retries(self) -> int:
        return max(0, len(self.attempts) - 1)

    @property
    def is_scored(self) -> bool:
        """Errored cases are never scored. This property is the single place
        that rule is expressed."""

        return self.status == "ok" and self.output is not None

    def to_dict(self, output_preview_chars: int | None = None) -> dict[str, Any]:
        output = self.output
        if output is not None and output_preview_chars is not None:
            output = output[:output_preview_chars]
        payload: dict[str, Any] = {
            "case_id": self.case_id,
            "category": self.category,
            "status": self.status,
            "scored": self.is_scored,
            "output": output,
            "attempts": [a.to_dict() for a in self.attempts],
            "retries": self.retries,
            "usage": self.usage.to_dict(),
            "cost_usd": round(self.cost_usd, 8),
            "duration_ms": round(self.duration_ms, 2),
            "scores": {
                name: (None if score is None else round(score, 6))
                for name, score in self.scores.items()
            },
            "error": (
                None
                if self.status == "ok"
                else {"kind": self.error_kind, "message": self.error_message}
            ),
        }
        if self.rubric_detail:
            payload["rubric_detail"] = self.rubric_detail
        return payload


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def percentile(values: Sequence[float], q: float) -> float:
    """Linear-interpolated percentile, q in [0, 100]. Small and explicit so
    reported distributions can be checked by hand."""

    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * (q / 100.0)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    return ordered[low] * (1 - frac) + ordered[high] * frac
