"""Run artifacts: ``results.json``, ``summary.md`` and ``per_case.csv``.

Three files, three jobs:

* ``results.json`` is the full record - every attempt, every score, the config
  and the thresholds. It is what ``compare`` reads and what makes a run
  reproducible.
* ``summary.md`` is the human view: headline counts, metric distributions,
  retry and error detail, then the per-case table.
* ``per_case.csv`` is for spreadsheets and ``diff``: one row per case, one
  column per metric.

Errored cases appear in all three with an explicit ``error`` status and empty
scores. They are never rendered as a zero.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

from .runner import RunResult
from .types import CaseResult

RESULTS_JSON = "results.json"
SUMMARY_MD = "summary.md"
PER_CASE_CSV = "per_case.csv"

EMPTY = "-"


@dataclass(frozen=True)
class RunArtifacts:
    out_dir: Path
    results_json: Path
    summary_md: Path
    per_case_csv: Path

    def as_list(self) -> list[Path]:
        return [self.results_json, self.summary_md, self.per_case_csv]


# -- formatting helpers -----------------------------------------------------
def fmt_score(value: float | None) -> str:
    if value is None:
        return EMPTY
    return f"{value:.3f}"


def fmt_pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def fmt_usd(value: float) -> str:
    return f"${value:.6f}"


def fmt_int(value: int) -> str:
    return f"{value:,}"


def _table(
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    align_right_from: int | None = None,
) -> str:
    """Render a GitHub-flavoured markdown table."""

    header_cells = list(headers)
    separator = []
    for index, _ in enumerate(header_cells):
        if align_right_from is not None and index >= align_right_from:
            separator.append("---:")
        else:
            separator.append("---")
    lines = [
        "| " + " | ".join(header_cells) + " |",
        "|" + "|".join(separator) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _preview(text: str | None, limit: int = 80) -> str:
    if not text:
        return EMPTY
    flat = " ".join(text.split())
    if len(flat) <= limit:
        return flat
    return flat[: limit - 1] + "\u2026"


# -- tables -----------------------------------------------------------------
def render_totals_table(result: RunResult) -> str:
    totals = result.totals()
    rows = [
        ("cases", totals["cases"]),
        ("scored", totals["scored"]),
        ("errored (not scored)", totals["errored"]),
        ("error rate", fmt_pct(totals["error_rate"])),
        ("provider calls", totals["attempts"]),
        ("retries", totals["retries"]),
        ("prompt tokens", fmt_int(totals["prompt_tokens"])),
        ("completion tokens", fmt_int(totals["completion_tokens"])),
        ("total tokens", fmt_int(totals["total_tokens"])),
        ("cost", fmt_usd(totals["cost_usd"])),
        ("wall clock", f"{totals['duration_s']:.2f}s"),
    ]
    return _table(("measure", "value"), rows, align_right_from=1)


def render_metric_table(result: RunResult) -> str:
    rows = []
    for summary in result.metric_summaries():
        threshold = summary["pass_threshold"]
        scored = summary["n"] > 0
        rows.append(
            (
                summary["metric"],
                summary["n"],
                fmt_score(summary["mean"]) if scored else EMPTY,
                fmt_score(summary["p10"]) if scored else EMPTY,
                fmt_score(summary["median"]) if scored else EMPTY,
                fmt_score(summary["p90"]) if scored else EMPTY,
                fmt_score(summary["min"]) if scored else EMPTY,
                fmt_score(summary["max"]) if scored else EMPTY,
                EMPTY if threshold is None else f"{threshold:.2f}",
                fmt_pct(summary["pass_rate"]) if scored else EMPTY,
            )
        )
    return _table(
        (
            "metric",
            "n",
            "mean",
            "p10",
            "p50",
            "p90",
            "min",
            "max",
            "pass at",
            "pass rate",
        ),
        rows,
        align_right_from=1,
    )


def render_category_table(result: RunResult) -> str:
    metric_names = [m["name"] for m in result.metrics]
    headers = ["category", "cases", "scored", "errors"] + metric_names
    rows = []
    for row in result.category_summaries():
        rows.append(
            [row["category"], row["cases"], row["scored"], row["errored"]]
            + [fmt_score(row.get(name)) for name in metric_names]
        )
    return _table(headers, rows, align_right_from=1)


def render_per_case_table(result: RunResult, preview_chars: int = 60) -> str:
    metric_names = [m["name"] for m in result.metrics]
    headers = ["case", "category", "status", "tries", "tok in/out", "cost", "ms"] + metric_names
    rows = []
    for case_result in result.cases:
        usage = case_result.usage
        rows.append(
            [
                case_result.case_id,
                case_result.category,
                case_result.status,
                len(case_result.attempts),
                f"{usage.prompt_tokens}/{usage.completion_tokens}",
                fmt_usd(case_result.cost_usd),
                f"{case_result.duration_ms:.0f}",
            ]
            + [fmt_score(case_result.scores.get(name)) for name in metric_names]
        )
    return _table(headers, rows, align_right_from=3)


def render_error_section(result: RunResult) -> str:
    totals = result.totals()
    lines = ["## Retries and errors", ""]
    if not totals["errors_by_kind"] and not totals["retries"]:
        lines.append("No retries and no errored cases in this run.")
        return "\n".join(lines)

    lines.append(
        f"{totals['retries']} retries across {totals['attempts']} provider calls; "
        f"{totals['errored']} case(s) ended in error and were **not scored**."
    )
    lines.append("")
    if totals["errors_by_kind"]:
        rows = [(kind, count) for kind, count in totals["errors_by_kind"].items()]
        lines.append(_table(("final error kind", "cases"), rows, align_right_from=1))
        lines.append("")

    if result.errored_cases:
        rows = []
        for case_result in result.errored_cases:
            rows.append(
                (
                    case_result.case_id,
                    case_result.error_kind or "unknown",
                    len(case_result.attempts),
                    _preview(case_result.error_message, 70),
                )
            )
        lines.append(_table(("case", "error kind", "attempts", "message"), rows, align_right_from=2))
        lines.append("")

    if result.retry_log:
        rows = [
            (entry["case_id"], entry["attempt"], entry["error_kind"], f"{entry['backoff_s']:.3f}s")
            for entry in result.retry_log
        ]
        lines.append(_table(("case", "after attempt", "error kind", "backoff"), rows, align_right_from=1))
    return "\n".join(lines).rstrip()


# -- summary.md -------------------------------------------------------------
def render_summary_markdown(result: RunResult) -> str:
    config = result.config
    totals = result.totals()
    lines: list[str] = []
    label = config.get("run_label") or config.get("out_dir") or "run"
    lines.append(f"# Run summary: {label}")
    lines.append("")
    for note in result.notes:
        lines.append(f"> {note}")
        if note:
            lines.append("")
    lines.append(
        f"Run started {result.started_at} with harness {result.harness_version}. "
        f"Provider `{result.provider.get('provider')}`, model "
        f"`{result.provider.get('model')}`, dataset `{result.dataset.get('path')}` "
        f"({result.dataset.get('cases')} cases)."
    )
    lines.append("")
    lines.append("## Headline")
    lines.append("")
    lines.append(render_totals_table(result))
    lines.append("")
    lines.append("## Metrics")
    lines.append("")
    lines.append(
        f"Distributions over the {totals['scored']} scored cases. "
        "`n` is smaller than the case count when a metric does not apply to every "
        "case (a case with no rubric has no rubric score); errored cases are "
        "excluded from every column here."
    )
    lines.append("")
    lines.append(render_metric_table(result))
    lines.append("")
    lines.append("## By category")
    lines.append("")
    lines.append(render_category_table(result))
    lines.append("")
    lines.append(render_error_section(result))
    lines.append("")
    lines.append("## Per-case results")
    lines.append("")
    lines.append(render_per_case_table(result))
    lines.append("")
    lines.append("## Run configuration")
    lines.append("")
    rows = []
    for key in sorted(config):
        value = config[key]
        if isinstance(value, (list, tuple)):
            value = ", ".join(str(v) for v in value)
        if value in ("", None):
            continue
        rows.append((key, value))
    lines.append(_table(("setting", "value"), rows))
    lines.append("")
    lines.append("## Artifacts")
    lines.append("")
    lines.append("- `results.json`: full record, every attempt and score")
    lines.append("- `summary.md`: this file")
    lines.append("- `per_case.csv`: one row per case")
    lines.append("")
    return "\n".join(lines)


# -- csv --------------------------------------------------------------------
def _csv_row(result: RunResult, case_result: CaseResult) -> dict[str, Any]:
    metric_names = [m["name"] for m in result.metrics]
    usage = case_result.usage
    row: dict[str, Any] = {
        "case_id": case_result.case_id,
        "category": case_result.category,
        "status": case_result.status,
        "attempts": len(case_result.attempts),
        "retries": case_result.retries,
        "prompt_tokens": usage.prompt_tokens,
        "completion_tokens": usage.completion_tokens,
        "cost_usd": f"{case_result.cost_usd:.8f}",
        "duration_ms": f"{case_result.duration_ms:.1f}",
        "error_kind": case_result.error_kind or "",
        "output_preview": _preview(case_result.output, 120) if case_result.is_scored else "",
    }
    for name in metric_names:
        score = case_result.scores.get(name)
        row[name] = "" if score is None else f"{score:.4f}"
    return row


def write_per_case_csv(result: RunResult, path: Path) -> None:
    metric_names = [m["name"] for m in result.metrics]
    fieldnames = [
        "case_id",
        "category",
        "status",
        "attempts",
        "retries",
        "prompt_tokens",
        "completion_tokens",
        "cost_usd",
        "duration_ms",
        "error_kind",
    ] + metric_names + ["output_preview"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for case_result in result.cases:
            writer.writerow(_csv_row(result, case_result))


def write_run_artifacts(
    result: RunResult,
    out_dir: str | Path,
    output_preview_chars: int | None = None,
) -> RunArtifacts:
    """Write all three artifacts and return their paths."""

    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    results_path = directory / RESULTS_JSON
    summary_path = directory / SUMMARY_MD
    csv_path = directory / PER_CASE_CSV

    payload = result.to_dict()
    results_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    summary_path.write_text(render_summary_markdown(result), encoding="utf-8")
    write_per_case_csv(result, csv_path)
    return RunArtifacts(
        out_dir=directory,
        results_json=results_path,
        summary_md=summary_path,
        per_case_csv=csv_path,
    )


def load_run(path: str | Path) -> dict[str, Any]:
    """Load ``results.json`` from a run directory or a direct file path."""

    candidate = Path(path)
    if candidate.is_dir():
        candidate = candidate / RESULTS_JSON
    if not candidate.exists():
        raise FileNotFoundError(f"no {RESULTS_JSON} at {candidate}")
    return json.loads(candidate.read_text(encoding="utf-8"))
