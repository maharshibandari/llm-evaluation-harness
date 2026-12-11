"""Run comparison: alignment, deltas, flips, regressions, status changes."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from evalharness.compare import compare_paths, compare_runs


def case(case_id: str, token_f1: float | None, status: str = "ok") -> dict:
    scores = {"token_f1": token_f1, "exact_match": 1.0 if token_f1 == 1.0 else 0.0}
    if status != "ok":
        scores = {"token_f1": None, "exact_match": None}
    return {"case_id": case_id, "category": "test", "status": status, "scores": scores}


def make_run(cases, label="run", totals=None) -> dict:
    return {
        "run_label": label,
        "cases": cases,
        "metrics": [{"metric": "token_f1"}, {"metric": "exact_match"}],
        "thresholds": {"token_f1": 0.5, "exact_match": 1.0},
        "totals": totals or {"cases": len(cases), "scored": len(cases), "errored": 0},
    }


class DeltaTests(unittest.TestCase):
    def setUp(self):
        self.run_a = make_run(
            [case("c1", 1.0), case("c2", 0.8), case("c3", 0.2)], label="A"
        )
        self.run_b = make_run(
            [case("c1", 1.0), case("c2", 0.3), case("c3", 0.9)], label="B"
        )
        self.comparison = compare_runs(self.run_a, self.run_b, "A", "B")

    def test_mean_delta_is_computed_over_shared_cases(self):
        delta = [m for m in self.comparison.metrics if m.metric == "token_f1"][0]
        self.assertEqual(delta.n_pairs, 3)
        self.assertAlmostEqual(delta.mean_a, (1.0 + 0.8 + 0.2) / 3)
        self.assertAlmostEqual(delta.mean_b, (1.0 + 0.3 + 0.9) / 3)
        self.assertAlmostEqual(delta.delta, delta.mean_b - delta.mean_a)

    def test_improved_regressed_ties(self):
        delta = [m for m in self.comparison.metrics if m.metric == "token_f1"][0]
        self.assertEqual(delta.improved, 1)
        self.assertEqual(delta.regressed, 1)
        self.assertEqual(delta.ties, 1)

    def test_flips_are_reported_against_the_primary_threshold(self):
        flips = {flip["case_id"]: flip["direction"] for flip in self.comparison.flips}
        self.assertEqual(flips["c2"], "pass -> fail")
        self.assertEqual(flips["c3"], "fail -> pass")
        self.assertNotIn("c1", flips)

    def test_regressions_are_listed_with_their_delta(self):
        self.assertEqual(len(self.comparison.regressions), 1)
        regression = self.comparison.regressions[0]
        self.assertEqual(regression.case_id, "c2")
        self.assertAlmostEqual(regression.delta, -0.5)

    def test_has_regressions(self):
        self.assertTrue(self.comparison.has_regressions())

    def test_no_regression_when_b_is_not_worse(self):
        comparison = compare_runs(self.run_a, self.run_a, "A", "A")
        self.assertFalse(comparison.has_regressions())
        self.assertEqual(comparison.flips, [])
        self.assertEqual(comparison.regressions, [])

    def test_tolerance_suppresses_small_drops(self):
        comparison = compare_runs(self.run_a, self.run_b, "A", "B", tolerance=0.6)
        self.assertEqual(comparison.regressions, [])

    def test_markdown_names_the_verdict(self):
        text = self.comparison.render_markdown()
        self.assertIn("REGRESSIONS FOUND", text)
        self.assertIn("pass -> fail", text)
        self.assertIn("c2", text)


class AlignmentTests(unittest.TestCase):
    def test_cases_only_in_one_run_are_excluded_from_deltas(self):
        run_a = make_run([case("c1", 1.0), case("old", 0.1)], label="A")
        run_b = make_run([case("c1", 1.0), case("new", 0.1)], label="B")
        comparison = compare_runs(run_a, run_b, "A", "B")
        delta = [m for m in comparison.metrics if m.metric == "token_f1"][0]
        self.assertEqual(delta.n_pairs, 1)
        self.assertEqual(comparison.added_cases, ["new"])
        self.assertEqual(comparison.removed_cases, ["old"])
        self.assertIn("Added in B", comparison.render_markdown())

    def test_a_case_that_errored_is_a_status_change_not_a_zero(self):
        run_a = make_run([case("c1", 1.0), case("c2", 0.9)], label="A")
        run_b = make_run([case("c1", 1.0), case("c2", None, status="error")], label="B")
        comparison = compare_runs(run_a, run_b, "A", "B")
        delta = [m for m in comparison.metrics if m.metric == "token_f1"][0]
        self.assertEqual(delta.n_pairs, 1)
        self.assertEqual(len(comparison.status_changes), 1)
        self.assertTrue(comparison.status_changes[0].is_regression)
        self.assertTrue(comparison.has_regressions())

    def test_recovery_is_reported_but_is_not_a_regression(self):
        run_a = make_run([case("c1", 1.0), case("c2", None, status="error")], label="A")
        run_b = make_run([case("c1", 1.0), case("c2", 0.4)], label="B")
        comparison = compare_runs(run_a, run_b, "A", "B")
        self.assertEqual(len(comparison.status_changes), 1)
        self.assertFalse(comparison.status_changes[0].is_regression)
        self.assertFalse(comparison.has_regressions())

    def test_unknown_primary_metric_is_rejected(self):
        run_a = make_run([case("c1", 1.0)], label="A")
        with self.assertRaises(ValueError):
            compare_runs(run_a, run_a, primary_metric="nope")

    def test_negative_tolerance_is_rejected(self):
        run_a = make_run([case("c1", 1.0)], label="A")
        with self.assertRaises(ValueError):
            compare_runs(run_a, run_a, tolerance=-0.1)

    def test_to_dict_is_json_serialisable(self):
        run_a = make_run([case("c1", 1.0), case("c2", 0.9)], label="A")
        run_b = make_run([case("c1", 1.0), case("c2", 0.2)], label="B")
        payload = compare_runs(run_a, run_b, "A", "B").to_dict()
        json.dumps(payload)
        self.assertTrue(payload["has_regressions"])
        self.assertEqual(payload["label_a"], "A")


class PathTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def write_run(self, name: str, cases) -> Path:
        directory = self.dir / name
        directory.mkdir()
        (directory / "results.json").write_text(
            json.dumps(make_run(cases, label=name)), encoding="utf-8"
        )
        return directory

    def test_compare_paths_reads_run_directories(self):
        a = self.write_run("a", [case("c1", 1.0), case("c2", 0.9)])
        b = self.write_run("b", [case("c1", 1.0), case("c2", 0.2)])
        comparison = compare_paths(a, b)
        self.assertEqual(comparison.label_a, "a")
        self.assertEqual(comparison.label_b, "b")
        self.assertTrue(comparison.has_regressions())

    def test_missing_run_directory(self):
        a = self.write_run("a", [case("c1", 1.0)])
        with self.assertRaises(FileNotFoundError):
            compare_paths(a, self.dir / "missing")


if __name__ == "__main__":
    unittest.main()
