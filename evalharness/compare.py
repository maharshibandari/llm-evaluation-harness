"""Compare two runs case by case.

A run-level mean can hide the thing you care about: two cases improved and two
broke, and the mean did not move. So the comparison aligns runs on ``case_id``
and reports, per metric:

* the mean delta over cases scored in **both** runs (a case that errored in one
  run is not a zero, it is a status change, reported separately);
* how many cases improved, regressed or stayed level;
* flips across the metric's pass threshold - the cases that changed verdict;
* regressions beyond a tolerance, which is what ``--fail-on-regression`` gates
  on.

Cases that exist in only one run are listed as added or removed and excluded
from every delta, so a dataset edit cannot masquerade as a quality change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .report import load_run
from .thresholds import THRESHOLDS


@dataclass
class MetricDelta:
    metric: str
    n_pairs: int
    mean_a: float
    mean_b: float
    delta: float
    improved: int
    regressed: int
    ties: int
    threshold: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric": self.metric,
            "n_pairs": self.n_pairs,
            "mean_a": round(self.mean_a, 6),
            "mean_b": round(self.mean_b, 6),
            "delta": round(self.delta, 6),
            "improved": self.improved,
            "regressed": self.regressed,
            "ties": self.ties,
            "threshold": self.threshold,
        }


@dataclass
class CaseDelta:
    case_id: str
    metric: str
    a: float
    b: float
    delta: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "metric": self.metric,
            "a": round(self.a, 6),
            "b": round(self.b, 6),
            "delta": round(self.delta, 6),
        }


@dataclass
class StatusChange:
    case_id: str
    a: str
    b: str

    @property
    def is_regression(self) -> bool:
        return self.a == "ok" and self.b == "error"

    def to_dict(self) -> dict[str, Any]:
        return {"case_id": self.case_id, "a": self.a, "b": self.b}


@dataclass
class Comparison:
    label_a: str
    label_b: str
    primary_metric: str
    tolerance: float
    metrics: list[MetricDelta] = field(default_factory=list)
    flips: list[dict[str, Any]] = field(default_factory=list)
    regressions: list[CaseDelta] = field(default_factory=list)
    status_changes: list[StatusChange] = field(default_factory=list)
    added_cases: list[str] = field(default_factory=list)
    removed_cases: list[str] = field(default_factory=list)
    totals_a: dict[str, Any] = field(default_factory=dict)
    totals_b: dict[str, Any] = field(default_factory=dict)

    @property
    def severe_regressions(self) -> list[StatusChange]:
        return [change for change in self.status_changes if change.is_regression]

    def has_regressions(self) -> bool:
        return bool(self.regressions) or bool(self.severe_regressions)

    def to_dict(self) -> dict[str, Any]:
        return {
            "label_a": self.label_a,
            "label_b": self.label_b,
            "primary_metric": self.primary_metric,
            "tolerance": self.tolerance,
            "metrics": [m.to_dict() for m in self.metrics],
            "flips": list(self.flips),
            "regressions": [r.to_dict() for r in self.regressions],
            "status_changes": [s.to_dict() for s in self.status_changes],
            "added_cases": list(self.added_cases),
            "removed_cases": list(self.removed_cases),
            "totals_a": self.totals_a,
            "totals_b": self.totals_b,
            "has_regressions": self.has_regressions(),
        }

    def render_markdown(self) -> str:
        lines: list[str] = []
        lines.append(f"# Run comparison: {self.label_a} -> {self.label_b}")
        lines.append("")
        verdict = "REGRESSIONS FOUND" if self.has_regressions() else "no regressions"
        lines.append(
            f"Primary metric `{self.primary_metric}`, tolerance {self.tolerance:.3f}. "
            f"Verdict: **{verdict}**."
        )
        lines.append("")

        lines.append("## Metric deltas")
        lines.append("")
        lines.append(
            "| metric | n | mean A | mean B | delta | improved | regressed | ties |"
        )
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
        for metric in self.metrics:
            lines.append(
                f"| {metric.metric} | {metric.n_pairs} | {metric.mean_a:.3f} | "
                f"{metric.mean_b:.3f} | {metric.delta:+.3f} | {metric.improved} | "
                f"{metric.regressed} | {metric.ties} |"
            )
        lines.append("")

        lines.append(f"## Verdict flips on `{self.primary_metric}`")
        lines.append("")
        if self.flips:
            lines.append("| case | direction | A | B |")
            lines.append("|---|---|---:|---:|")
            for flip in self.flips:
                lines.append(
                    f"| {flip['case_id']} | {flip['direction']} | "
                    f"{flip['a']:.3f} | {flip['b']:.3f} |"
                )
        else:
            lines.append("No case changed its pass/fail verdict.")
        lines.append("")

        lines.append("## Regressions beyond tolerance")
        lines.append("")
        if self.regressions:
            lines.append("| case | metric | A | B | delta |")
            lines.append("|---|---|---:|---:|---:|")
            for regression in self.regressions:
                lines.append(
                    f"| {regression.case_id} | {regression.metric} | "
                    f"{regression.a:.3f} | {regression.b:.3f} | {regression.delta:+.3f} |"
                )
        else:
            lines.append("None.")
        lines.append("")

        lines.append("## Status changes")
        lines.append("")
        if self.status_changes:
            lines.append("| case | A | B | note |")
            lines.append("|---|---|---|---|")
            for change in self.status_changes:
                note = "regression: was scored, now errored" if change.is_regression else "recovered"
                lines.append(f"| {change.case_id} | {change.a} | {change.b} | {note} |")
        else:
            lines.append("No case changed status.")
        lines.append("")

        lines.append("## Cases only in one run")
        lines.append("")
        if self.added_cases or self.removed_cases:
            lines.append(
                f"Added in B ({len(self.added_cases)}): "
                + (", ".join(self.added_cases) if self.added_cases else "none")
            )
            lines.append("")
            lines.append(
                f"Removed from A ({len(self.removed_cases)}): "
                + (", ".join(self.removed_cases) if self.removed_cases else "none")
            )
        else:
            lines.append("Both runs cover the same cases.")
        lines.append("")

        lines.append("## Headline counts")
        lines.append("")
        lines.append("| measure | A | B |")
        lines.append("|---|---:|---:|")
        for key in ("cases", "scored", "errored", "retries", "total_tokens", "cost_usd"):
            a_value = self.totals_a.get(key)
            b_value = self.totals_b.get(key)
            if isinstance(a_value, float) and key == "cost_usd":
                lines.append(f"| {key} | ${a_value:.6f} | ${b_value:.6f} |")
            else:
                lines.append(f"| {key} | {a_value} | {b_value} |")
        lines.append("")
        return "\n".join(lines)


def _index_cases(run: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    cases = run.get("cases") or []
    indexed: dict[str, dict[str, Any]] = {}
    for case in cases:
        case_id = case.get("case_id")
        if not case_id:
            raise ValueError("results.json has a case without case_id")
        indexed[str(case_id)] = case
    return indexed


def _metric_name(entry: Mapping[str, Any]) -> str:
    """Artifacts record the name under ``metric``; older records used ``name``."""

    return str(entry.get("metric") or entry.get("name") or "")


def _score(case: Mapping[str, Any], metric: str) -> float | None:
    if case.get("status") != "ok":
        return None
    value = (case.get("scores") or {}).get(metric)
    return None if value is None else float(value)


def _label(run: Mapping[str, Any], path: str | Path) -> str:
    return str(run.get("run_label") or Path(path).name or path)


def compare_runs(
    run_a: Mapping[str, Any],
    run_b: Mapping[str, Any],
    label_a: str = "A",
    label_b: str = "B",
    primary_metric: str = "token_f1",
    tolerance: float = 0.0,
    thresholds: Mapping[str, float] | None = None,
) -> Comparison:
    """Align two run records and compute deltas, flips and regressions."""

    if tolerance < 0:
        raise ValueError("tolerance must be >= 0")
    threshold_map = dict(thresholds or {})
    threshold_map.update(run_b.get("thresholds") or {})
    threshold_map.update(run_a.get("thresholds") or {})
    for name, value in THRESHOLDS.items():
        threshold_map.setdefault(name, value)

    cases_a = _index_cases(run_a)
    cases_b = _index_cases(run_b)
    shared = sorted(set(cases_a) & set(cases_b))
    comparison = Comparison(
        label_a=label_a,
        label_b=label_b,
        primary_metric=primary_metric,
        tolerance=tolerance,
        added_cases=sorted(set(cases_b) - set(cases_a)),
        removed_cases=sorted(set(cases_a) - set(cases_b)),
        totals_a=dict(run_a.get("totals") or {}),
        totals_b=dict(run_b.get("totals") or {}),
    )

    names_a = {_metric_name(entry) for entry in (run_a.get("metrics") or [])}
    metric_names = [
        name
        for name in (_metric_name(entry) for entry in (run_b.get("metrics") or []))
        if name and name in names_a
    ]
    if primary_metric not in metric_names and metric_names:
        raise ValueError(
            f"primary metric {primary_metric!r} is not present in both runs; "
            f"available: {', '.join(metric_names)}"
        )

    for name in metric_names:
        pairs = [
            (case_id, _score(cases_a[case_id], name), _score(cases_b[case_id], name))
            for case_id in shared
        ]
        pairs = [(case_id, a, b) for case_id, a, b in pairs if a is not None and b is not None]
        if not pairs:
            comparison.metrics.append(
                MetricDelta(name, 0, 0.0, 0.0, 0.0, 0, 0, 0, threshold_map.get(name))
            )
            continue
        mean_a = sum(a for _, a, _ in pairs) / len(pairs)
        mean_b = sum(b for _, _, b in pairs) / len(pairs)
        improved = sum(1 for _, a, b in pairs if b > a + 1e-12)
        regressed = sum(1 for _, a, b in pairs if b < a - 1e-12)
        ties = len(pairs) - improved - regressed
        threshold = threshold_map.get(name)
        comparison.metrics.append(
            MetricDelta(
                metric=name,
                n_pairs=len(pairs),
                mean_a=mean_a,
                mean_b=mean_b,
                delta=mean_b - mean_a,
                improved=improved,
                regressed=regressed,
                ties=ties,
                threshold=threshold,
            )
        )
        for case_id, a, b in pairs:
            if b < a - tolerance - 1e-12:
                comparison.regressions.append(
                    CaseDelta(case_id=case_id, metric=name, a=a, b=b, delta=b - a)
                )

    for case_id in shared:
        status_a = cases_a[case_id].get("status", "ok")
        status_b = cases_b[case_id].get("status", "ok")
        if status_a != status_b:
            comparison.status_changes.append(
                StatusChange(case_id=case_id, a=str(status_a), b=str(status_b))
            )

    primary_threshold = threshold_map.get(primary_metric)
    if primary_threshold is not None:
        for case_id in shared:
            a = _score(cases_a[case_id], primary_metric)
            b = _score(cases_b[case_id], primary_metric)
            if a is None or b is None:
                continue
            pass_a = a >= primary_threshold
            pass_b = b >= primary_threshold
            if pass_a == pass_b:
                continue
            comparison.flips.append(
                {
                    "case_id": case_id,
                    "direction": "pass -> fail" if pass_a else "fail -> pass",
                    "a": a,
                    "b": b,
                }
            )
    comparison.flips.sort(key=lambda flip: (flip["direction"], flip["case_id"]))
    comparison.regressions.sort(key=lambda regression: (regression.delta, regression.case_id))
    return comparison


def compare_paths(
    path_a: str | Path,
    path_b: str | Path,
    primary_metric: str = "token_f1",
    tolerance: float = 0.0,
) -> Comparison:
    run_a = load_run(path_a)
    run_b = load_run(path_b)
    return compare_runs(
        run_a,
        run_b,
        label_a=_label(run_a, path_a),
        label_b=_label(run_b, path_b),
        primary_metric=primary_metric,
        tolerance=tolerance,
    )
