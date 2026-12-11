"""Measure metric distributions, then justify the pass thresholds.

A threshold picked by taste ("0.6 feels about right") is a guess wearing a
number. This module measures instead:

1. run the dataset in the faithful mode - the answers the mock is meant to give;
2. run it again in degraded modes (truncated, shuffled, replaced with an
   off-topic sentence, empty), which stand in for a model that stopped
   answering the question;
3. put each threshold at the measured 10th percentile of the faithful scores,
   so it accepts about nine in ten good answers by construction, and then
   report the pass rate each degraded condition actually achieves at that
   threshold.

That last number is the honest part. A threshold that lets 90% of good answers
through and also lets 60% of truncated answers through is a weak filter against
truncation, and the report says so instead of claiming clean separation. It
also shows where a metric is blind by construction: token F1 and TF-IDF cosine
are bag-of-words scores, so reordering an answer cannot move them, and the
shuffle rows show exactly that.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from .metrics import build_metrics, parse_metric_names
from .providers.mock import MockProvider
from .runner import RunConfig, Runner
from .types import Case, mean, percentile

DEFAULT_DEGRADED_VARIANTS = ("truncate", "shuffle", "noise", "empty")

#: Variants that remove or replace content, as opposed to reordering it. Only
#: these are pooled into the "does this answer still answer the question"
#: distribution; ``shuffle`` is shown on its own because it cannot move an
#: order-invariant metric.
CONTENT_DROPPING_VARIANTS = ("truncate", "noise", "empty")


@dataclass
class MetricDistribution:
    metric: str
    variant: str
    n: int
    mean: float
    p10: float
    p50: float
    p90: float
    min: float
    max: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric": self.metric,
            "variant": self.variant,
            "n": self.n,
            "mean": round(self.mean, 4),
            "p10": round(self.p10, 4),
            "p50": round(self.p50, 4),
            "p90": round(self.p90, 4),
            "min": round(self.min, 4),
            "max": round(self.max, 4),
        }


@dataclass
class ThresholdSuggestion:
    metric: str
    threshold: float | None
    faithful_p10: float
    faithful_pass_rate: float
    degraded_pass_rate: float
    pass_rate_by_variant: dict[str, float] = field(default_factory=dict)
    basis: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric": self.metric,
            "threshold": None if self.threshold is None else round(self.threshold, 4),
            "faithful_p10": round(self.faithful_p10, 4),
            "faithful_pass_rate": round(self.faithful_pass_rate, 4),
            "degraded_pass_rate": round(self.degraded_pass_rate, 4),
            "pass_rate_by_variant": {
                name: round(rate, 4) for name, rate in self.pass_rate_by_variant.items()
            },
            "basis": self.basis,
        }


@dataclass
class CalibrationReport:
    dataset: str
    cases: int
    metrics: list[str]
    variants: list[str]
    distributions: list[MetricDistribution] = field(default_factory=list)
    suggestions: list[ThresholdSuggestion] = field(default_factory=list)
    seed: int = 7
    model: str = "mock-gpt-small"

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset": self.dataset,
            "cases": self.cases,
            "metrics": list(self.metrics),
            "variants": list(self.variants),
            "seed": self.seed,
            "model": self.model,
            "distributions": [d.to_dict() for d in self.distributions],
            "suggestions": [s.to_dict() for s in self.suggestions],
        }


def collect_scores(
    cases: Sequence[Case],
    script: Mapping[str, Any],
    metric_names: Sequence[str],
    variant: str,
    model: str = "mock-gpt-small",
    seed: int = 7,
) -> dict[str, list[float]]:
    """Run one variant and return per-metric score lists (scored cases only)."""

    provider = MockProvider(
        script,
        model=model,
        variant=variant,
        seed=seed,
        time_scale=0.0,  # calibration measures metrics, not latency
    )
    config = RunConfig(
        dataset="<calibration>",
        provider="mock",
        model=model,
        metrics=tuple(metric_names),
        max_attempts=1,
        timeout_s=30.0,
        variant=variant,
        mock_script="<calibration>",
        seed=seed,
    )
    runner = Runner(cases, provider, config, build_metrics(metric_names))
    result = runner.run()
    scores: dict[str, list[float]] = {name: [] for name in metric_names}
    for case_result in result.scored_cases:
        for name in metric_names:
            value = case_result.scores.get(name)
            if value is not None:
                scores[name].append(float(value))
    return scores


def _distribution(metric: str, variant: str, values: Sequence[float]) -> MetricDistribution:
    return MetricDistribution(
        metric=metric,
        variant=variant,
        n=len(values),
        mean=mean(values),
        p10=percentile(values, 10),
        p50=percentile(values, 50),
        p90=percentile(values, 90),
        min=min(values) if values else 0.0,
        max=max(values) if values else 0.0,
    )


def pass_rate_at(values: Sequence[float], threshold: float) -> float:
    if not values:
        return 0.0
    return sum(1 for value in values if value >= threshold) / len(values)


def _round_to(value: float, step: float = 0.05) -> float:
    return round(round(value / step) * step, 2)


def suggest_threshold(
    metric: str,
    faithful: Sequence[float],
    degraded_by_variant: Mapping[str, Sequence[float]],
) -> ThresholdSuggestion:
    """Pick the threshold from measured faithful scores, then report what it does."""

    faithful_p10 = percentile(faithful, 10)
    pooled = [
        value
        for variant in CONTENT_DROPPING_VARIANTS
        for value in degraded_by_variant.get(variant, [])
    ]

    if metric == "exact_match":
        threshold = 1.0
        basis = (
            "binary metric: only an exact match counts, so the threshold is the "
            "metric's only positive value"
        )
    elif metric == "rubric":
        threshold = 0.99
        basis = (
            "rubric scores are the fraction of binary checks passed; a pass means "
            "every check passed, so anything short of all checks is a fail"
        )
    else:
        threshold = _round_to(faithful_p10)
        if threshold <= 0:
            threshold = None
            basis = (
                "faithful p10 measured at 0, so no positive threshold accepts most "
                "faithful answers; no threshold proposed"
            )
        else:
            basis = (
                f"measured faithful p10 ({faithful_p10:.3f}), rounded to {threshold:.2f}"
            )

    if threshold is None:
        return ThresholdSuggestion(
            metric=metric,
            threshold=None,
            faithful_p10=faithful_p10,
            faithful_pass_rate=0.0,
            degraded_pass_rate=0.0,
            pass_rate_by_variant={},
            basis=basis,
        )

    return ThresholdSuggestion(
        metric=metric,
        threshold=threshold,
        faithful_p10=faithful_p10,
        faithful_pass_rate=pass_rate_at(faithful, threshold),
        degraded_pass_rate=pass_rate_at(pooled, threshold),
        pass_rate_by_variant={
            variant: pass_rate_at(values, threshold)
            for variant, values in degraded_by_variant.items()
        },
        basis=basis,
    )


def calibrate(
    cases: Sequence[Case],
    script: Mapping[str, Any],
    metric_names: Sequence[str] | None = None,
    variants: Sequence[str] = DEFAULT_DEGRADED_VARIANTS,
    model: str = "mock-gpt-small",
    seed: int = 7,
    dataset_label: str = "",
) -> CalibrationReport:
    names = parse_metric_names(metric_names)
    report = CalibrationReport(
        dataset=dataset_label,
        cases=len(cases),
        metrics=names,
        variants=["faithful", *variants],
        seed=seed,
        model=model,
    )

    faithful = collect_scores(cases, script, names, "faithful", model=model, seed=seed)
    degraded_by_variant = {
        variant: collect_scores(cases, script, names, variant, model=model, seed=seed)
        for variant in variants
    }

    for name in names:
        report.distributions.append(_distribution(name, "faithful", faithful[name]))
        for variant in variants:
            report.distributions.append(
                _distribution(name, variant, degraded_by_variant[variant][name])
            )
        report.suggestions.append(
            suggest_threshold(
                name,
                faithful[name],
                {variant: degraded_by_variant[variant][name] for variant in variants},
            )
        )
    return report


def render_calibration_markdown(report: CalibrationReport) -> str:
    lines: list[str] = []
    lines.append("# Metric thresholds, measured")
    lines.append("")
    lines.append(
        "Generated by `python -m evalharness calibrate`. Do not edit by hand: "
        "re-run it after changing the dataset, the mock script or a metric."
    )
    lines.append("")
    lines.append(
        f"Dataset `{report.dataset}` ({report.cases} cases), model `{report.model}`, "
        f"seed {report.seed}."
    )
    lines.append("")
    lines.append(
        "Conditions: `faithful` is the canned answer as written. The others "
        "degrade it on purpose - `truncate` keeps the first half of the words, "
        "`shuffle` reorders the words, `noise` replaces the answer with an "
        "off-topic sentence, `empty` returns nothing."
    )
    lines.append("")
    lines.append("## Distributions")
    lines.append("")
    lines.append("| metric | condition | n | mean | p10 | p50 | p90 | min | max |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for distribution in report.distributions:
        lines.append(
            f"| {distribution.metric} | {distribution.variant} | {distribution.n} | "
            f"{distribution.mean:.3f} | {distribution.p10:.3f} | {distribution.p50:.3f} | "
            f"{distribution.p90:.3f} | {distribution.min:.3f} | {distribution.max:.3f} |"
        )
    lines.append("")
    lines.append("## Thresholds and what they let through")
    lines.append("")
    header = "| metric | threshold | basis | faithful pass | degraded pass | "
    header += " | ".join(report.variants[1:]) + " |"
    lines.append(header)
    lines.append("|---|---:|---|---:|---:|" + "---:|" * (len(report.variants) - 1))
    for suggestion in report.suggestions:
        threshold = "-" if suggestion.threshold is None else f"{suggestion.threshold:.2f}"
        per_variant = " | ".join(
            f"{suggestion.pass_rate_by_variant.get(variant, 0.0) * 100:.1f}%"
            for variant in report.variants[1:]
        )
        lines.append(
            f"| {suggestion.metric} | {threshold} | {suggestion.basis} | "
            f"{suggestion.faithful_pass_rate * 100:.1f}% | "
            f"{suggestion.degraded_pass_rate * 100:.1f}% | {per_variant} |"
        )
    lines.append("")
    lines.append(
        "`degraded pass` pools the content-dropping conditions (truncate, noise, "
        "empty). `shuffle` is reported separately because token F1 and TF-IDF "
        "cosine are bag-of-words scores: reordering words cannot move them, so "
        "their shuffle pass rate equals their faithful pass rate by construction. "
        "That is a limit of the metric, not a property of the answers."
    )
    lines.append("")
    lines.append("## What this does and does not show")
    lines.append("")
    lines.append(
        "The degraded conditions are mechanical corruptions of canned answers, "
        "not outputs from a real model. They show where each metric stops "
        "separating an answer from a non-answer on this dataset, and how much a "
        "threshold lets through. They do not show that the same thresholds "
        "transfer to a real provider, and the harness does not claim they do. "
        "The measured pass rates above are why a single metric is not treated as "
        "a verdict: exact match and the rubric are strict, while the two text "
        "similarity metrics are generous."
    )
    lines.append("")
    return "\n".join(lines)
