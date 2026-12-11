"""Metric registry.

Names are stable strings because they appear in ``results.json``, in
``per_case.csv`` and in comparison output. Adding a metric means adding a class
and one registry entry; nothing else in the harness changes.
"""

from __future__ import annotations

from typing import Iterable, Sequence

from .base import Metric, normalize_answer, normalize_text, tokenize
from .exact_match import ExactMatch
from .rubric import Rubric
from .tfidf_cosine import TfidfCosine
from .token_f1 import TokenF1, token_f1

#: Metric name -> class. Order here is the default metric order in a report.
METRIC_REGISTRY: dict[str, type[Metric]] = {
    "exact_match": ExactMatch,
    "token_f1": TokenF1,
    "tfidf_cosine": TfidfCosine,
    "rubric": Rubric,
}

DEFAULT_METRICS: tuple[str, ...] = (
    "exact_match",
    "token_f1",
    "tfidf_cosine",
    "rubric",
)


class UnknownMetricError(KeyError):
    pass


def build_metrics(names: Iterable[str] | None = None) -> list[Metric]:
    """Instantiate metrics by name, in the order requested."""

    chosen = list(names) if names else list(DEFAULT_METRICS)
    if not chosen:
        raise UnknownMetricError("no metrics requested")
    metrics: list[Metric] = []
    for name in chosen:
        try:
            metrics.append(METRIC_REGISTRY[name]())
        except KeyError as exc:
            known = ", ".join(METRIC_REGISTRY)
            raise UnknownMetricError(
                f"unknown metric {name!r}; known metrics: {known}"
            ) from exc
    return metrics


def parse_metric_names(spec: str | Sequence[str] | None) -> list[str]:
    """Accept ``"a,b"``, ``["a", "b"]`` or ``None`` (defaults)."""

    if spec is None:
        return list(DEFAULT_METRICS)
    if isinstance(spec, str):
        names = [part.strip() for part in spec.split(",") if part.strip()]
    else:
        names = [str(part).strip() for part in spec if str(part).strip()]
    return names or list(DEFAULT_METRICS)


__all__ = [
    "DEFAULT_METRICS",
    "ExactMatch",
    "METRIC_REGISTRY",
    "Metric",
    "Rubric",
    "TfidfCosine",
    "TokenF1",
    "UnknownMetricError",
    "build_metrics",
    "normalize_answer",
    "normalize_text",
    "parse_metric_names",
    "token_f1",
    "tokenize",
]
