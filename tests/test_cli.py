"""End-to-end CLI tests: run, compare and calibrate through ``main``.

Everything here is small and fast: two-case datasets and canned responses with
1 ms simulated latency, so the suite stays under a second.
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from evalharness.cli import EXIT_CONFIG, EXIT_OK, EXIT_REGRESSION, main

DATASET = [
    {
        "id": "c1",
        "category": "factual",
        "prompt": "Which river feeds the harbour at Vellamar?",
        "reference": "The Kestrel River.",
    },
    {
        "id": "c2",
        "category": "formatting",
        "prompt": "Answer with one word: which ore?",
        "reference": "Copper.",
        "rubric": [{"kind": "max_words", "limit": 1, "id": "one_word"}],
    },
]


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.dataset = self.dir / "set.jsonl"
        with self.dataset.open("w", encoding="utf-8") as handle:
            for record in DATASET:
                handle.write(json.dumps(record) + "\n")
        self.script = self.dir / "mock.json"
        self.script.write_text(
            json.dumps(
                {
                    "meta": {"latency_ms_range": [1, 2]},
                    "cases": {
                        "c1": [{"text": "The Kestrel River.", "latency_ms": 1}],
                        "c2": [{"text": "Copper", "latency_ms": 1}],
                    },
                }
            ),
            encoding="utf-8",
        )

    def call(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def run_command(self, out_name="run", *extra):
        return self.call(
            "run",
            "--dataset",
            str(self.dataset),
            "--mock",
            str(self.script),
            "--out",
            str(self.dir / out_name),
            "--timeout",
            "1.0",
            *extra,
        )


class RunCommandTests(CliTestCase):
    def test_run_writes_artifacts_and_exits_zero(self):
        code, out, _ = self.run_command()
        self.assertEqual(code, EXIT_OK)
        run_dir = self.dir / "run"
        for name in ("results.json", "summary.md", "per_case.csv"):
            self.assertTrue((run_dir / name).exists(), name)
        self.assertIn("run complete", out)
        self.assertIn("artifacts:", out)

    def test_run_prints_a_line_per_case(self):
        _, out, _ = self.run_command()
        self.assertIn("[1/2] c1", out)
        self.assertIn("[2/2] c2", out)

    def test_quiet_run_prints_only_the_summary(self):
        _, out, _ = self.run_command("quiet-run", "--quiet")
        self.assertNotIn("[1/2]", out)
        self.assertIn("run complete", out)

    def test_json_output_carries_the_totals(self):
        code, out, _ = self.run_command("json-run", "--json", "--quiet")
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(out)
        self.assertEqual(payload["totals"]["cases"], 2)
        self.assertEqual(payload["totals"]["errored"], 0)
        self.assertEqual(len(payload["artifacts"]), 3)

    def test_missing_dataset_is_a_config_error(self):
        code, _, err = self.call(
            "run",
            "--dataset",
            str(self.dir / "nope.jsonl"),
            "--mock",
            str(self.script),
            "--out",
            str(self.dir / "x"),
        )
        self.assertEqual(code, EXIT_CONFIG)
        self.assertIn("error:", err)

    def test_unknown_metric_is_a_config_error(self):
        code, _, err = self.run_command("bad-metric", "--metrics", "vibes")
        self.assertEqual(code, EXIT_CONFIG)
        self.assertIn("unknown metric", err)

    def test_mock_provider_without_a_script_is_a_config_error(self):
        code, _, err = self.call(
            "run", "--dataset", str(self.dataset), "--out", str(self.dir / "no-script")
        )
        self.assertEqual(code, EXIT_CONFIG)
        self.assertIn("--mock", err)

    def test_variant_run_scores_lower(self):
        self.run_command("faithful")
        self.run_command("truncated", "--variant", "truncate", "--quiet")
        faithful = json.loads((self.dir / "faithful" / "results.json").read_text())
        truncated = json.loads((self.dir / "truncated" / "results.json").read_text())
        self.assertLessEqual(
            truncated["metrics"][0]["mean"], faithful["metrics"][0]["mean"]
        )


class CompareCommandTests(CliTestCase):
    def test_identical_runs_exit_zero(self):
        self.run_command("a")
        self.run_command("b")
        code, out, _ = self.call(
            "compare", str(self.dir / "a"), str(self.dir / "b"), "--fail-on-regression"
        )
        self.assertEqual(code, EXIT_OK)
        self.assertIn("no regressions", out)

    def test_regression_trips_the_gate(self):
        self.run_command("good")
        self.run_command("degraded", "--variant", "noise", "--quiet")
        code, out, _ = self.call(
            "compare",
            str(self.dir / "good"),
            str(self.dir / "degraded"),
            "--primary-metric",
            "token_f1",
            "--fail-on-regression",
        )
        self.assertEqual(code, EXIT_REGRESSION)
        self.assertIn("REGRESSIONS FOUND", out)

    def test_without_the_flag_a_regression_still_exits_zero(self):
        self.run_command("good2")
        self.run_command("degraded2", "--variant", "noise", "--quiet")
        code, _, _ = self.call("compare", str(self.dir / "good2"), str(self.dir / "degraded2"))
        self.assertEqual(code, EXIT_OK)

    def test_out_writes_the_markdown(self):
        self.run_command("a2")
        self.run_command("b2")
        target = self.dir / "cmp.md"
        self.call("compare", str(self.dir / "a2"), str(self.dir / "b2"), "--out", str(target))
        self.assertIn("Run comparison", target.read_text(encoding="utf-8"))

    def test_missing_run_is_a_config_error(self):
        self.run_command("only")
        code, _, err = self.call("compare", str(self.dir / "only"), str(self.dir / "nope"))
        self.assertEqual(code, EXIT_CONFIG)
        self.assertIn("error:", err)


class CalibrateCommandTests(CliTestCase):
    def test_calibrate_writes_the_threshold_report(self):
        target = self.dir / "docs" / "thresholds.md"
        code, out, _ = self.call(
            "calibrate",
            "--dataset",
            str(self.dataset),
            "--mock",
            str(self.script),
            "--out",
            str(target),
        )
        self.assertEqual(code, EXIT_OK)
        text = target.read_text(encoding="utf-8")
        self.assertIn("Metric thresholds, measured", text)
        self.assertIn("token_f1", text)
        self.assertIn("## Thresholds and what they let through", text)

    def test_calibrate_json_is_parseable(self):
        code, out, _ = self.call(
            "calibrate",
            "--dataset",
            str(self.dataset),
            "--mock",
            str(self.script),
            "--out",
            str(self.dir / "t.md"),
            "--json",
        )
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(out)
        self.assertEqual(payload["cases"], 2)
        self.assertIn("suggestions", payload)

    def test_calibrate_with_a_broken_dataset_is_a_config_error(self):
        code, _, err = self.call(
            "calibrate",
            "--dataset",
            str(self.dir / "missing.jsonl"),
            "--mock",
            str(self.script),
        )
        self.assertEqual(code, EXIT_CONFIG)
        self.assertIn("error:", err)


class HelpTests(unittest.TestCase):
    def test_help_lists_the_three_commands(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit):
                main(["--help"])
        text = out.getvalue()
        for command in ("run", "compare", "calibrate"):
            self.assertIn(command, text)


if __name__ == "__main__":
    unittest.main()
