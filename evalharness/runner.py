"""The runner: execute every case, then score what came back.

Two phases, deliberately:

1. **execute** - call the provider for each case, retrying retryable failures
   with exponential backoff and a per-attempt timeout, and record every attempt
   with its tokens and cost. Nothing is scored yet.
2. **score** - after every output exists, fit corpus-level metrics (TF-IDF
   needs document frequencies from the whole run) and score each case.

The rule that shapes the whole design: **an errored case is never scored**. A
provider failure is not a wrong answer, so it gets ``status="error"``, no
scores, and it is counted in its own bucket. Metric means are computed over
scored cases only, and every report shows both counts so the difference is
visible rather than averaged away.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from ._version import __version__ as harness_version
from .cost import Price, UnknownModelError, resolve_price
from .metrics import DEFAULT_METRICS, Metric, build_metrics
from .types import (
    Attempt,
    Case,
    CaseResult,
    ChatRequest,
    ProviderError,
    Usage,
    mean,
    percentile,
)
from .thresholds import THRESHOLDS

PROVIDER_NAMES = ("mock", "openai")


@dataclass
class RunConfig:
    """Everything that changes what a run does. Recorded in ``results.json`` so
    a run can be reproduced from its own artifacts."""

    dataset: str = ""
    out_dir: str = ""
    provider: str = "mock"
    model: str = "mock-gpt-small"
    metrics: tuple[str, ...] = DEFAULT_METRICS
    max_attempts: int = 3
    timeout_s: float = 2.0
    backoff_base_s: float = 0.25
    backoff_factor: float = 2.0
    jitter: float = 0.1
    seed: int = 7
    variant: str = "faithful"
    mock_script: str = ""
    base_url: str = ""
    price_in: float | None = None
    price_out: float | None = None
    run_label: str = ""

    def validate(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if self.timeout_s <= 0:
            raise ValueError("timeout_s must be positive")
        if self.backoff_base_s < 0 or self.backoff_factor < 1:
            raise ValueError("backoff_base_s must be >= 0 and backoff_factor >= 1")
        if not 0 <= self.jitter <= 1:
            raise ValueError("jitter must be between 0 and 1")
        if self.provider not in PROVIDER_NAMES:
            raise ValueError(
                f"unknown provider {self.provider!r}; expected one of {PROVIDER_NAMES}"
            )
        if self.provider == "mock" and not self.mock_script:
            raise ValueError("the mock provider needs a mock script")

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset": self.dataset,
            "out_dir": self.out_dir,
            "provider": self.provider,
            "model": self.model,
            "metrics": list(self.metrics),
            "max_attempts": self.max_attempts,
            "timeout_s": self.timeout_s,
            "backoff_base_s": self.backoff_base_s,
            "backoff_factor": self.backoff_factor,
            "jitter": self.jitter,
            "seed": self.seed,
            "variant": self.variant,
            "mock_script": self.mock_script,
            "base_url": self.base_url,
            "price_in": self.price_in,
            "price_out": self.price_out,
            "run_label": self.run_label,
        }


@dataclass
class RunResult:
    """A complete run, ready to be written out or compared."""

    config: dict[str, Any]
    provider: dict[str, Any]
    dataset: dict[str, Any]
    cases: list[CaseResult]
    metrics: list[dict[str, Any]]
    thresholds: dict[str, float]
    started_at: str
    duration_s: float
    harness_version: str = harness_version
    notes: list[str] = field(default_factory=list)
    retry_log: list[dict[str, Any]] = field(default_factory=list)

    # -- derived views ------------------------------------------------------
    @property
    def scored_cases(self) -> list[CaseResult]:
        return [r for r in self.cases if r.is_scored]

    @property
    def errored_cases(self) -> list[CaseResult]:
        return [r for r in self.cases if not r.is_scored]

    def totals(self) -> dict[str, Any]:
        scored = self.scored_cases
        errored = self.errored_cases
        prompt_tokens = sum(r.usage.prompt_tokens for r in self.cases)
        completion_tokens = sum(r.usage.completion_tokens for r in self.cases)
        attempts = sum(len(r.attempts) for r in self.cases)
        errors_by_kind: dict[str, int] = {}
        for result in errored:
            kind = result.error_kind or "unknown"
            errors_by_kind[kind] = errors_by_kind.get(kind, 0) + 1
        return {
            "cases": len(self.cases),
            "scored": len(scored),
            "errored": len(errored),
            "error_rate": (len(errored) / len(self.cases)) if self.cases else 0.0,
            "attempts": attempts,
            "retries": attempts - len(self.cases),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "cost_usd": sum(r.cost_usd for r in self.cases),
            "duration_s": self.duration_s,
            "errors_by_kind": dict(sorted(errors_by_kind.items())),
        }

    def metric_summaries(self) -> list[dict[str, Any]]:
        summaries: list[dict[str, Any]] = []
        for metric in self.metrics:
            name = metric["name"]
            values = [
                r.scores[name]
                for r in self.scored_cases
                if r.scores.get(name) is not None
            ]
            threshold = THRESHOLDS.get(name)
            passing = (
                sum(1 for v in values if threshold is not None and v >= threshold)
                if threshold is not None
                else 0
            )
            summaries.append(
                {
                    "metric": name,
                    "n": len(values),
                    "mean": mean(values),
                    "median": percentile(values, 50),
                    "p10": percentile(values, 10),
                    "p90": percentile(values, 90),
                    "min": min(values) if values else 0.0,
                    "max": max(values) if values else 0.0,
                    "pass_threshold": threshold,
                    "pass_count": passing,
                    "pass_rate": (passing / len(values)) if values else 0.0,
                }
            )
        return summaries

    def category_summaries(self) -> list[dict[str, Any]]:
        categories: dict[str, list[CaseResult]] = {}
        for result in self.cases:
            categories.setdefault(result.category, []).append(result)
        rows: list[dict[str, Any]] = []
        for category in sorted(categories):
            results = categories[category]
            row: dict[str, Any] = {
                "category": category,
                "cases": len(results),
                "scored": sum(1 for r in results if r.is_scored),
                "errored": sum(1 for r in results if not r.is_scored),
            }
            for metric in self.metrics:
                name = metric["name"]
                values = [
                    r.scores[name]
                    for r in results
                    if r.is_scored and r.scores.get(name) is not None
                ]
                row[name] = mean(values) if values else None
            rows.append(row)
        return rows

    def to_dict(self) -> dict[str, Any]:
        return {
            "harness_version": self.harness_version,
            "run_label": self.config.get("run_label", ""),
            "started_at": self.started_at,
            "duration_s": round(self.duration_s, 3),
            "config": self.config,
            "provider": self.provider,
            "dataset": self.dataset,
            "notes": list(self.notes),
            "thresholds": dict(self.thresholds),
            "totals": self.totals(),
            "metrics": self.metric_summaries(),
            "categories": self.category_summaries(),
            "retry_log": list(self.retry_log),
            "cases": [r.to_dict() for r in self.cases],
            "errored_case_ids": [r.case_id for r in self.errored_cases],
        }


class Runner:
    """Executes and scores one run. Deterministic given the same inputs."""

    def __init__(
        self,
        cases: Sequence[Case],
        provider: Any,
        config: RunConfig,
        metrics: Sequence[Metric] | None = None,
        sleep: Callable[[float], None] | None = None,
        clock: Callable[[], float] | None = None,
        on_case: Callable[[CaseResult], None] | None = None,
    ) -> None:
        config.validate()
        self.cases = list(cases)
        self.provider = provider
        self.config = config
        self.metrics = list(metrics) if metrics is not None else build_metrics(config.metrics)
        self._sleep = sleep or time.sleep
        self._clock = clock or time.perf_counter
        self._on_case = on_case
        self.results: list[CaseResult] = []
        self.retry_log: list[dict[str, Any]] = []
        self._cases_by_id = {case.id: case for case in self.cases}
        try:
            self._price: Price = resolve_price(
                config.model, config.price_in, config.price_out
            )
        except UnknownModelError:
            raise

    # -- phases -------------------------------------------------------------
    def execute(self) -> list[CaseResult]:
        self.results = []
        for case in self.cases:
            result = self._run_case(case)
            self.results.append(result)
            if self._on_case is not None:
                self._on_case(result)
        return self.results

    def score(self) -> None:
        scored = [r for r in self.results if r.is_scored]
        corpus_cases = [self._cases_by_id[r.case_id] for r in scored]
        corpus_outputs = [r.output or "" for r in scored]

        for metric in self.metrics:
            if metric.requires_corpus:
                metric.fit(corpus_cases, corpus_outputs)

        for result in self.results:
            result.scores = {}
            if not result.is_scored:
                # An errored case is never scored: no zeros, no guesses, just
                # an explicit empty score set.
                for metric in self.metrics:
                    result.scores[metric.name] = None
                continue
            case = self._cases_by_id[result.case_id]
            output = result.output or ""
            for metric in self.metrics:
                result.scores[metric.name] = metric.score(case, output)
                if metric.produces_detail:
                    result.rubric_detail = metric.detail(case, output)

    def run(self) -> RunResult:
        started_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        start = self._clock()
        self.execute()
        self.score()
        duration = self._clock() - start
        return RunResult(
            config=self.config.to_dict(),
            provider=self._describe_provider(),
            dataset={
                "path": self.config.dataset,
                "cases": len(self.cases),
                "categories": _category_counts(self.cases),
            },
            cases=self.results,
            metrics=[metric.describe() for metric in self.metrics],
            thresholds=dict(THRESHOLDS),
            started_at=started_at,
            duration_s=duration,
            notes=self._notes(),
            retry_log=self.retry_log,
        )

    # -- one case -----------------------------------------------------------
    def _run_case(self, case: Case) -> CaseResult:
        request = ChatRequest.for_case(case, self.provider.model)
        result = CaseResult(case_id=case.id, category=case.category)
        case_start = self._clock()
        attempt_no = 0

        while attempt_no < self.config.max_attempts:
            attempt_no += 1
            attempt_start = self._clock()
            try:
                completion = self.provider.complete(
                    request, timeout_s=self.config.timeout_s
                )
            except ProviderError as exc:
                latency_ms = (self._clock() - attempt_start) * 1000.0
                attempt = Attempt(
                    index=attempt_no,
                    ok=False,
                    error_kind=exc.kind,
                    retryable=exc.retryable,
                    error_message=str(exc),
                    usage=exc.usage,
                    cost_usd=self._price.cost(exc.usage),
                    latency_ms=latency_ms,
                )
                result.attempts.append(attempt)
                if exc.retryable and attempt_no < self.config.max_attempts:
                    backoff = self._backoff_for(case.id, attempt_no)
                    attempt.backoff_s = backoff
                    self.retry_log.append(
                        {
                            "case_id": case.id,
                            "attempt": attempt_no,
                            "error_kind": exc.kind,
                            "backoff_s": round(backoff, 4),
                        }
                    )
                    self._sleep(backoff)
                    continue
                result.status = "error"
                result.error_kind = exc.kind
                result.error_message = str(exc)
                break
            else:
                measured_ms = (self._clock() - attempt_start) * 1000.0
                latency_ms = measured_ms if measured_ms > 0 else completion.latency_ms
                result.attempts.append(
                    Attempt(
                        index=attempt_no,
                        ok=True,
                        usage=completion.usage,
                        cost_usd=self._price.cost(completion.usage),
                        latency_ms=latency_ms,
                    )
                )
                result.status = "ok"
                result.output = completion.text
                break

        result.duration_ms = (self._clock() - case_start) * 1000.0
        return result

    def _backoff_for(self, case_id: str, attempt_no: int) -> float:
        """Exponential backoff with deterministic jitter.

        ``base * factor**(attempt-1)``, then multiplied by ``1 + jitter*r`` with
        ``r`` in [0, 1) drawn from a hash of the run seed, the case and the
        attempt. Jitter only ever lengthens the wait, so the schedule never
        collapses to zero and two runs of the same inputs back off identically.
        """

        raw = self.config.backoff_base_s * (self.config.backoff_factor ** (attempt_no - 1))
        rng = random.Random(f"{self.config.seed}:{case_id}:{attempt_no}")
        return raw * (1.0 + self.config.jitter * rng.random())

    # -- helpers ------------------------------------------------------------
    def _describe_provider(self) -> dict[str, Any]:
        describe = getattr(self.provider, "describe", None)
        if callable(describe):
            return dict(describe())
        return {"provider": getattr(self.provider, "name", "unknown"), "model": self.provider.model}

    def _notes(self) -> list[str]:
        notes: list[str] = []
        if self.config.provider == "mock":
            notes.append(
                "Offline mock provider: answers are canned per case. The mock is "
                "not a model; latency, token counts and prices are simulated inputs."
            )
        if self.config.variant != "faithful":
            notes.append(
                f"Mock variant {self.config.variant!r}: answers were degraded on "
                "purpose. This mode exists for threshold calibration."
            )
        return notes


def _category_counts(cases: Sequence[Case]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for case in cases:
        counts[case.category] = counts.get(case.category, 0) + 1
    return dict(sorted(counts.items()))


def total_usage(result: RunResult) -> Usage:
    total = Usage()
    for case_result in result.cases:
        total = total + case_result.usage
    return total
