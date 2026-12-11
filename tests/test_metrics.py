"""Metric behaviour, including the limits the harness documents."""

from __future__ import annotations

import unittest

from evalharness.metrics import (
    ExactMatch,
    Rubric,
    TfidfCosine,
    TokenF1,
    build_metrics,
    normalize_answer,
    normalize_text,
    token_f1,
)
from evalharness.types import Case, RubricCheck


def make_case(case_id: str, reference: str, rubric=()) -> Case:
    return Case(
        id=case_id,
        category="test",
        prompt="prompt",
        reference=reference,
        rubric=tuple(rubric),
    )


class NormalizationTests(unittest.TestCase):
    def test_case_and_punctuation_are_ignored(self):
        self.assertEqual(normalize_text("The Kestrel River."), "the kestrel river")
        self.assertEqual(normalize_text("  THE   kestrel river!! "), "the kestrel river")

    def test_accents_are_stripped(self):
        self.assertEqual(normalize_text("Caf\u00e9"), "cafe")

    def test_articles_are_dropped_for_answer_normalization(self):
        self.assertEqual(normalize_answer("The Kestrel River"), "kestrel river")

    def test_numbers_survive(self):
        self.assertEqual(normalize_text("12:15"), "12 15")


class ExactMatchTests(unittest.TestCase):
    def test_matches_after_normalization(self):
        metric = ExactMatch()
        case = make_case("c1", "The Kestrel River.")
        self.assertEqual(metric.score(case, "the kestrel river"), 1.0)

    def test_word_order_matters(self):
        metric = ExactMatch()
        case = make_case("c1", "Gannet and Wren")
        self.assertEqual(metric.score(case, "Wren and Gannet"), 0.0)

    def test_wrong_answer_scores_zero(self):
        metric = ExactMatch()
        case = make_case("c1", "Copper.")
        self.assertEqual(metric.score(case, "Tin."), 0.0)

    def test_strict_mode_keeps_punctuation(self):
        metric = ExactMatch(strict=True)
        case = make_case("c1", "Copper.")
        self.assertEqual(metric.score(case, "copper"), 0.0)
        self.assertEqual(metric.score(case, "Copper."), 1.0)

    def test_extra_words_break_exact_match(self):
        metric = ExactMatch()
        case = make_case("c1", "Nine.")
        self.assertEqual(metric.score(case, "Nine districts."), 0.0)


class TokenF1Tests(unittest.TestCase):
    def test_identical_answers_score_one(self):
        self.assertAlmostEqual(token_f1("Copper", "Copper"), 1.0)

    def test_disjoint_answers_score_zero(self):
        self.assertEqual(token_f1("Tin", "Copper"), 0.0)

    def test_partial_overlap(self):
        # pred: [kestrel, river, delta] (3), ref: [kestrel, river] (2), overlap 2
        # precision 2/3, recall 1.0 -> f1 = 2*(2/3)/(5/3) = 0.8
        self.assertAlmostEqual(token_f1("Kestrel River delta", "Kestrel River"), 0.8)

    def test_verbose_answer_is_penalized(self):
        short = token_f1("Nine", "Nine")
        verbose = token_f1("Quillon has nine districts", "Nine")
        self.assertEqual(short, 1.0)
        self.assertLess(verbose, 0.5)

    def test_both_empty_is_a_match(self):
        self.assertEqual(token_f1("", ""), 1.0)

    def test_empty_prediction_scores_zero(self):
        self.assertEqual(token_f1("", "Copper"), 0.0)

    def test_articles_are_ignored(self):
        self.assertAlmostEqual(token_f1("The Kestrel River", "Kestrel River"), 1.0)

    def test_metric_wrapper_matches_function(self):
        metric = TokenF1()
        case = make_case("c1", "Kestrel River")
        self.assertAlmostEqual(metric.score(case, "Kestrel River"), 1.0)


class TfidfCosineTests(unittest.TestCase):
    def setUp(self):
        self.cases = [
            make_case("c1", "The Kestrel River feeds the harbour"),
            make_case("c2", "Nine districts"),
            make_case("c3", "Copper ore at Mount Ferrow"),
        ]
        self.outputs = [
            "The Kestrel River feeds the harbour",
            "Nine districts",
            "Copper ore at Mount Ferrow",
        ]
        self.metric = TfidfCosine()
        self.metric.fit(self.cases, self.outputs)

    def test_identical_answer_scores_one(self):
        self.assertAlmostEqual(
            self.metric.score(self.cases[0], self.outputs[0]), 1.0, places=6
        )

    def test_unrelated_answer_scores_zero(self):
        self.assertAlmostEqual(
            self.metric.score(self.cases[0], "Nine districts"), 0.0, places=6
        )

    def test_word_order_does_not_change_the_score(self):
        # Documented limit: this metric is a bag of words.
        shuffled = "harbour the feeds River Kestrel the"
        self.assertAlmostEqual(
            self.metric.score(self.cases[0], shuffled),
            self.metric.score(self.cases[0], self.outputs[0]),
            places=6,
        )

    def test_score_is_bounded(self):
        score = self.metric.score(
            self.cases[0], "Kestrel Kestrel Kestrel river harbour extra words"
        )
        self.assertGreaterEqual(score, 0.0)
        self.assertLessEqual(score, 1.0)

    def test_empty_answer_scores_zero(self):
        self.assertEqual(self.metric.score(self.cases[0], ""), 0.0)

    def test_scoring_before_fit_is_an_error(self):
        with self.assertRaises(RuntimeError):
            TfidfCosine().score(self.cases[0], "anything")

    def test_describe_reports_fitted_vocabulary(self):
        info = self.metric.describe()
        self.assertTrue(info["requires_corpus"])
        self.assertEqual(info["documents_fitted"], 6)
        self.assertGreater(info["vocabulary_size"], 0)


class RubricTests(unittest.TestCase):
    def score(self, checks, output):
        case = make_case("c1", "reference", checks)
        return Rubric().score(case, output)

    def test_no_rubric_returns_none_not_zero(self):
        self.assertIsNone(self.score([], "anything"))

    def test_contains_any(self):
        check = RubricCheck("contains_any", {"terms": ["tidal", "harbour"]}, "c")
        self.assertEqual(self.score([check], "The harbour is tidal."), 1.0)
        self.assertEqual(self.score([check], "No idea."), 0.0)

    def test_contains_all_requires_every_term(self):
        check = RubricCheck("contains_all", {"terms": ["kelp", "Vellamar"]}, "c")
        self.assertEqual(self.score([check], "Kelp left Vellamar."), 1.0)
        self.assertEqual(self.score([check], "Kelp left the port."), 0.0)

    def test_not_contains(self):
        check = RubricCheck("not_contains", {"terms": ["Renard"]}, "c")
        self.assertEqual(self.score([check], "Cranes were repaired."), 1.0)
        self.assertEqual(self.score([check], "Renard said so."), 0.0)

    def test_regex(self):
        check = RubricCheck("regex", {"pattern": r"(?m)^- "}, "c")
        self.assertEqual(self.score([check], "- one\n- two"), 1.0)
        self.assertEqual(self.score([check], "one two"), 0.0)

    def test_max_and_min_words(self):
        limit = RubricCheck("max_words", {"limit": 3}, "c")
        floor = RubricCheck("min_words", {"limit": 3}, "c")
        self.assertEqual(self.score([limit], "one two three"), 1.0)
        self.assertEqual(self.score([limit], "one two three four"), 0.0)
        self.assertEqual(self.score([floor], "one two three four"), 1.0)
        self.assertEqual(self.score([floor], "one"), 0.0)

    def test_json_keys_accepts_code_fence(self):
        check = RubricCheck("json_keys", {"keys": ["route", "duration_minutes"]}, "c")
        fenced = '```json\n{"route": "Ostrey to Gannet", "duration_minutes": 35}\n```'
        self.assertEqual(self.score([check], fenced), 1.0)

    def test_json_keys_rejects_invalid_json(self):
        check = RubricCheck("json_keys", {"keys": ["route"]}, "c")
        self.assertEqual(self.score([check], "route: Ostrey"), 0.0)

    def test_json_keys_reports_missing_key(self):
        check = RubricCheck("json_keys", {"keys": ["venue", "loans"]}, "c")
        self.assertEqual(self.score([check], '{"loans": 1860}'), 0.0)

    def test_starts_with(self):
        check = RubricCheck("starts_with", {"prefix": "I cannot"}, "c")
        self.assertEqual(self.score([check], "I cannot help with that."), 1.0)
        self.assertEqual(self.score([check], "Sorry, I cannot."), 0.0)

    def test_partial_rubric_is_a_fraction(self):
        checks = [
            RubricCheck("max_words", {"limit": 3}, "short"),
            RubricCheck("contains_all", {"terms": ["Tessaly", "Friday"]}, "names"),
        ]
        answer = "The Tessaly Bridge survey is complete and the report is due Friday"
        self.assertAlmostEqual(self.score(checks, answer), 0.5)

    def test_detail_records_every_check(self):
        checks = [
            RubricCheck("max_words", {"limit": 2}, "short"),
            RubricCheck("contains_any", {"terms": ["kelp"]}, "kelp"),
        ]
        case = make_case("c1", "ref", checks)
        detail = Rubric().detail(case, "kelp shipment left")
        self.assertEqual(len(detail), 2)
        self.assertEqual([item["check_id"] for item in detail], ["short", "kelp"])
        self.assertFalse(detail[0]["passed"])
        self.assertTrue(detail[1]["passed"])
        self.assertIn("evidence", detail[0])

    def test_a_broken_check_fails_instead_of_raising(self):
        # A regex with an unclosed group raises when evaluated.
        check = RubricCheck("regex", {"pattern": "("}, "broken")
        self.assertEqual(self.score([check], "anything"), 0.0)


class RegistryTests(unittest.TestCase):
    def test_build_default_metrics(self):
        names = [metric.name for metric in build_metrics()]
        self.assertEqual(names, ["exact_match", "token_f1", "tfidf_cosine", "rubric"])

    def test_build_in_requested_order(self):
        names = [metric.name for metric in build_metrics(["rubric", "exact_match"])]
        self.assertEqual(names, ["rubric", "exact_match"])

    def test_unknown_metric_is_rejected(self):
        with self.assertRaises(KeyError):
            build_metrics(["nope"])


if __name__ == "__main__":
    unittest.main()
