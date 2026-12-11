"""Run artifacts: what lands on disk and what the summary actually says."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from evalharness.report import (
    EMPTY,
    fmt_pct,
    fmt_score,
    fmt_usd,
    load_run,
    render_metric_table,
    render_per_case_table,
    render_summary_markdown,
    render_totals_table,
    write_run_artifacts,
)
from evalharness.runner import RunConfig, Runner
from evalharness.types import Case, Completion, ProviderError, Usage


class FakeProvider:
    name = "fake"
    model = "mock-gpt-small"

    def __init__(self, outcomes):
        self.outcomes = outcomes
        self.calls = []

    def complete(self, request, timeout_s=None):
        self.calls.append(request.case_id)
        outcome = self.outcomes[request.case_id]
        if isinstance(outcome, Exception):
            raise outcome
        return Completion(
            text=outcome, usage=Usage(100, 10), model=self.model, latency_ms=4.0
        )

    def describe(self):
        return {"provider": self.name, "model": self.model}


def build_result(tmp_dir: Path):
    cases = [
        Case(id="c1", category="factual", prompt="p1", reference="The Kestrel River."),
        Case(id="c2", category="factual", prompt="p2", reference="Copper."),
        Case(id="c3", category="ops", prompt="p3", reference="Nine."),
    ]
    provider = FakeProvider(
        {
            "c1": "The Kestrel River.",
            "c2": "Tin.",
            "c3": ProviderError("401 bad key", kind="auth"),
        }
    )
    config = RunConfig(
        dataset="data/eval_core.jsonl",
        out_dir=str(tmp_dir),
        metrics=("exact_match", "token_f1", "tfidf_cosine", "rubric"),
        provider="mock",
        mock_script="data/mock_responses.json",
        run_label="unit-run",
    )
    return Runner(cases, provider, config, sleep=lambda seconds: None).run()


class FormattingTests(unittest.TestCase):
    def test_score_formatting(self):
        self.assertEqual(fmt_score(None), EMPTY)
        self.assertEqual(fmt_score(0.5), "0.500")

    def test_pct_and_usd(self):
        self.assertEqual(fmt_pct(0.256), "25.6%")
        self.assertEqual(fmt_usd(0.0000123), "$0.000012")


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.result = build_result(self.dir)
        self.artifacts = write_run_artifacts(self.result, self.dir / "run")

    def test_three_files_are_written(self):
        for path in self.artifacts.as_list():
            self.assertTrue(path.exists(), path)
        self.assertEqual(
            sorted(p.name for p in self.artifacts.as_list()),
            ["per_case.csv", "results.json", "summary.md"],
        )

    def test_results_json_round_trips(self):
        payload = json.loads(self.artifacts.results_json.read_text(encoding="utf-8"))
        self.assertEqual(payload["run_label"], "unit-run")
        self.assertEqual(len(payload["cases"]), 3)
        self.assertEqual(payload["totals"]["errored"], 1)
        self.assertEqual(payload["errored_case_ids"], ["c3"])
        self.assertIn("thresholds", payload)
        self.assertIn("metrics", payload)
        case = payload["cases"][0]
        for key in ("case_id", "status", "attempts", "scores", "usage", "cost_usd"):
            self.assertIn(key, case)

    def test_errored_case_has_no_scores_in_json(self):
        payload = json.loads(self.artifacts.results_json.read_text(encoding="utf-8"))
        errored = [c for c in payload["cases"] if c["case_id"] == "c3"][0]
        self.assertEqual(errored["status"], "error")
        self.assertFalse(errored["scored"])
        self.assertTrue(all(value is None for value in errored["scores"].values()))
        self.assertEqual(errored["error"]["kind"], "auth")

    def test_per_case_csv_shape(self):
        with self.artifacts.per_case_csv.open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 3)
        header = rows[0].keys()
        for column in ("case_id", "status", "attempts", "cost_usd", "exact_match", "rubric"):
            self.assertIn(column, header)
        errored = [row for row in rows if row["case_id"] == "c3"][0]
        self.assertEqual(errored["status"], "error")
        self.assertEqual(errored["error_kind"], "auth")
        self.assertEqual(errored["exact_match"], "")

    def test_summary_states_the_mock_is_not_a_model(self):
        text = self.artifacts.summary_md.read_text(encoding="utf-8")
        self.assertIn("The mock is not a model", text)
        self.assertIn("simulated inputs", text)
        self.assertIn("## Metrics", text)
        self.assertIn("## Per-case results", text)

    def test_summary_reports_errors_separately(self):
        text = self.artifacts.summary_md.read_text(encoding="utf-8")
        self.assertIn("not scored", text)
        self.assertIn("c3", text)
        self.assertIn("auth", text)

    def test_load_run_accepts_a_directory_or_a_file(self):
        from_dir = load_run(self.artifacts.out_dir)
        from_file = load_run(self.artifacts.results_json)
        self.assertEqual(from_dir["totals"], from_file["totals"])

    def test_load_run_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            load_run(self.dir / "nothing-here")


class TableTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.result = build_result(Path(self._tmp.name))

    def test_totals_table_lists_counts(self):
        table = render_totals_table(self.result)
        self.assertIn("| cases | 3 |", table)
        self.assertIn("errored (not scored) | 1", table)

    def test_metric_table_has_a_row_per_metric(self):
        table = render_metric_table(self.result)
        for metric in ("exact_match", "token_f1", "tfidf_cosine", "rubric"):
            self.assertIn(metric, table)

    def test_metric_with_no_applicable_case_shows_dashes(self):
        # No case in this run has a rubric, so n = 0 and the stats are blank.
        table = render_metric_table(self.result)
        rubric_line = [line for line in table.splitlines() if line.startswith("| rubric")][0]
        cells = [cell.strip() for cell in rubric_line.split("|")]
        self.assertEqual(cells[2], "0")
        self.assertEqual(cells[3], "-")

    def test_per_case_table_marks_errors(self):
        table = render_per_case_table(self.result)
        error_line = [line for line in table.splitlines() if line.startswith("| c3")][0]
        self.assertIn("error", error_line)

    def test_summary_markdown_ends_with_a_newline(self):
        text = render_summary_markdown(self.result)
        self.assertTrue(text.endswith("\n"))


if __name__ == "__main__":
    unittest.main()
