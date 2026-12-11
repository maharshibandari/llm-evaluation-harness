"""Command line interface.

    evalharness run --dataset data/eval_core.jsonl --mock data/mock_responses.json --out runs/core
    evalharness compare runs/core runs/core-degraded --fail-on-regression
    evalharness calibrate --out docs/thresholds.md

Exit codes: 0 success, 1 regression gate tripped, 2 configuration or data error.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Sequence

from ._version import __version__
from .calibrate import DEFAULT_DEGRADED_VARIANTS, calibrate, render_calibration_markdown
from .compare import compare_paths
from .cost import UnknownModelError
from .dataset import DatasetError, category_counts, load_dataset
from .metrics import METRIC_REGISTRY, UnknownMetricError, parse_metric_names
from .providers.mock import MockProvider, MockScriptError, load_mock_script
from .providers.openai_compat import OpenAICompatibleProvider
from .report import write_run_artifacts
from .runner import PROVIDER_NAMES, RunConfig, Runner
from .types import CaseResult

EXIT_OK = 0
EXIT_REGRESSION = 1
EXIT_CONFIG = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="evalharness",
        description="Run, score, report and compare LLM evaluations. Standard library only.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run = subparsers.add_parser("run", help="execute a dataset and write run artifacts")
    run.add_argument("--dataset", required=True, help="JSONL dataset path")
    run.add_argument("--out", required=True, help="directory for results.json, summary.md, per_case.csv")
    run.add_argument("--provider", default="mock", choices=PROVIDER_NAMES)
    run.add_argument("--model", default="mock-gpt-small")
    run.add_argument(
        "--metrics",
        default=",".join(METRIC_REGISTRY),
        help=f"comma-separated metric names (known: {', '.join(METRIC_REGISTRY)})",
    )
    run.add_argument("--mock", default="", help="canned-response script for the mock provider")
    run.add_argument("--variant", default="faithful", help="mock answer variant (calibration only)")
    run.add_argument("--max-attempts", type=int, default=3)
    run.add_argument("--timeout", type=float, default=2.0, help="per-attempt timeout in seconds")
    run.add_argument("--backoff-base", type=float, default=0.25, help="first backoff in seconds")
    run.add_argument("--backoff-factor", type=float, default=2.0)
    run.add_argument("--jitter", type=float, default=0.1, help="extra backoff as a fraction of the schedule")
    run.add_argument("--seed", type=int, default=7)
    run.add_argument("--base-url", default="", help="OpenAI-compatible base URL, e.g. http://localhost:8000/v1")
    run.add_argument("--api-key-env", default="OPENAI_API_KEY", help="environment variable holding the API key")
    run.add_argument("--price-in", type=float, default=None, help="USD per 1M prompt tokens")
    run.add_argument("--price-out", type=float, default=None, help="USD per 1M completion tokens")
    run.add_argument("--label", default="", help="short run label recorded in the artifacts")
    run.add_argument("--quiet", action="store_true", help="only print the final summary")
    run.add_argument("--json", action="store_true", help="print the run totals as JSON")

    compare = subparsers.add_parser("compare", help="compare two runs case by case")
    compare.add_argument("run_a")
    compare.add_argument("run_b")
    compare.add_argument("--primary-metric", default="token_f1")
    compare.add_argument("--tolerance", type=float, default=0.0, help="allowed per-case drop before it counts as a regression")
    compare.add_argument("--fail-on-regression", action="store_true", help="exit 1 if any case regressed")
    compare.add_argument("--out", default="", help="write the markdown comparison here")
    compare.add_argument("--json", action="store_true", help="print the comparison as JSON")

    cal = subparsers.add_parser("calibrate", help="measure metric distributions and suggest thresholds")
    cal.add_argument("--dataset", default="data/eval_core.jsonl")
    cal.add_argument("--mock", default="data/mock_responses.json")
    cal.add_argument("--model", default="mock-gpt-small")
    cal.add_argument("--metrics", default=",".join(METRIC_REGISTRY))
    cal.add_argument("--variants", default=",".join(DEFAULT_DEGRADED_VARIANTS))
    cal.add_argument("--seed", type=int, default=7)
    cal.add_argument("--out", default="docs/thresholds.md")
    cal.add_argument("--json", action="store_true")
    return parser


# -- terminal rendering -----------------------------------------------------
def _text_table(headers: Sequence[str], rows: Sequence[Sequence[str]], right_from: int = 1) -> str:
    widths = [len(str(h)) for h in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(str(cell)))
    out = []
    header_cells = []
    for index, header in enumerate(headers):
        header_cells.append(
            str(header).rjust(widths[index]) if index >= right_from else str(header).ljust(widths[index])
        )
    out.append("  ".join(header_cells).rstrip())
    out.append("  ".join("-" * widths[index] for index in range(len(headers))).rstrip())
    for row in rows:
        cells = []
        for index, cell in enumerate(row):
            text = str(cell)
            cells.append(text.rjust(widths[index]) if index >= right_from else text.ljust(widths[index]))
        out.append("  ".join(cells).rstrip())
    return "\n".join(out)


def _progress_line(position: int, total: int, result: CaseResult) -> str:
    usage = result.usage
    if result.status == "ok":
        status = "ok"
        detail = (
            f"tries={len(result.attempts)} {result.duration_ms:>6.0f}ms "
            f"tok {usage.prompt_tokens}/{usage.completion_tokens} ${result.cost_usd:.6f}"
        )
    else:
        status = "error"
        detail = f"tries={len(result.attempts)} {result.error_kind} (not scored)"
    return f"[{position:>{len(str(total))}}/{total}] {result.case_id:<22} {status:<5} {detail}"


# -- commands ---------------------------------------------------------------
def _build_provider(args: argparse.Namespace):
    if args.provider == "mock":
        if not args.mock:
            raise ValueError("the mock provider needs --mock <script.json>")
        script = load_mock_script(args.mock)
        return MockProvider(script, model=args.model, variant=args.variant, seed=args.seed)
    if not args.base_url:
        raise ValueError("the openai provider needs --base-url")
    api_key = os.environ.get(args.api_key_env or "") or None
    return OpenAICompatibleProvider(base_url=args.base_url, model=args.model, api_key=api_key)


def cmd_run(args: argparse.Namespace) -> int:
    try:
        cases = load_dataset(args.dataset)
        provider = _build_provider(args)
        config = RunConfig(
            dataset=args.dataset,
            out_dir=args.out,
            provider=args.provider,
            model=args.model,
            metrics=tuple(parse_metric_names(args.metrics)),
            max_attempts=args.max_attempts,
            timeout_s=args.timeout,
            backoff_base_s=args.backoff_base,
            backoff_factor=args.backoff_factor,
            jitter=args.jitter,
            seed=args.seed,
            variant=args.variant,
            mock_script=args.mock,
            base_url=args.base_url,
            price_in=args.price_in,
            price_out=args.price_out,
            run_label=args.label or Path(args.out).name,
        )
        runner = Runner(cases, provider, config)

        if not args.quiet:
            counts = category_counts(cases)
            summary = ", ".join(f"{name} {count}" for name, count in counts.items())
            print(
                f"evalharness {__version__}  provider={args.provider}  model={args.model}  "
                f"cases={len(cases)}  ({summary})"
            )
            print(
                f"dataset={args.dataset}  metrics={','.join(config.metrics)}  "
                f"max_attempts={config.max_attempts}  timeout={config.timeout_s}s"
            )
            print("")

        position = {"n": 0}

        def on_case(result: CaseResult) -> None:
            position["n"] += 1
            if not args.quiet:
                print(_progress_line(position["n"], len(cases), result), flush=True)

        runner._on_case = on_case  # the CLI owns terminal progress, the runner owns the work
        result = runner.run()
        artifacts = write_run_artifacts(result, args.out)
        totals = result.totals()

        if args.json:
            print(
                json.dumps(
                    {"totals": totals, "artifacts": [str(p) for p in artifacts.as_list()]},
                    indent=2,
                )
            )
            return EXIT_OK

        if not args.quiet:
            print("")
        print(
            f"run complete in {totals['duration_s']:.2f}s: {totals['cases']} cases, "
            f"{totals['scored']} scored, {totals['errored']} error "
            f"({totals['error_rate'] * 100:.1f}%, not scored), {totals['retries']} retries, "
            f"{totals['total_tokens']} tokens, ${totals['cost_usd']:.6f}"
        )
        rows = []
        for summary in result.metric_summaries():
            threshold = summary["pass_threshold"]
            scored = summary["n"] > 0
            rows.append(
                [
                    summary["metric"],
                    str(summary["n"]),
                    f"{summary['mean']:.3f}" if scored else "-",
                    f"{summary['p10']:.3f}" if scored else "-",
                    f"{summary['median']:.3f}" if scored else "-",
                    f"{summary['p90']:.3f}" if scored else "-",
                    "-" if threshold is None else f"{threshold:.2f}",
                    f"{summary['pass_rate'] * 100:.1f}%" if scored else "-",
                ]
            )
        print("")
        print(_text_table(("metric", "n", "mean", "p10", "p50", "p90", "pass at", "pass rate"), rows))
        if totals["errors_by_kind"]:
            kinds = ", ".join(f"{kind} {count}" for kind, count in totals["errors_by_kind"].items())
            print("")
            print(f"errored cases by final error kind: {kinds}")
        print("")
        print("artifacts: " + ", ".join(str(path) for path in artifacts.as_list()))
        return EXIT_OK
    except (DatasetError, MockScriptError, UnknownMetricError, UnknownModelError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_CONFIG


def cmd_compare(args: argparse.Namespace) -> int:
    try:
        comparison = compare_paths(
            args.run_a,
            args.run_b,
            primary_metric=args.primary_metric,
            tolerance=args.tolerance,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_CONFIG

    if args.json:
        print(json.dumps(comparison.to_dict(), indent=2))
    else:
        print(comparison.render_markdown())
    if args.out:
        Path(args.out).write_text(comparison.render_markdown(), encoding="utf-8")
    if args.fail_on_regression and comparison.has_regressions():
        return EXIT_REGRESSION
    return EXIT_OK


def cmd_calibrate(args: argparse.Namespace) -> int:
    try:
        cases = load_dataset(args.dataset)
        script = load_mock_script(args.mock)
        variants = [v.strip() for v in args.variants.split(",") if v.strip()]
        report = calibrate(
            cases,
            script,
            metric_names=args.metrics,
            variants=variants,
            model=args.model,
            seed=args.seed,
            dataset_label=args.dataset,
        )
    except (DatasetError, MockScriptError, UnknownMetricError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_CONFIG

    markdown = render_calibration_markdown(report)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(markdown, encoding="utf-8")
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(markdown)
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "run":
        return cmd_run(args)
    if args.command == "compare":
        return cmd_compare(args)
    if args.command == "calibrate":
        return cmd_calibrate(args)
    parser.print_help()
    return EXIT_CONFIG


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
