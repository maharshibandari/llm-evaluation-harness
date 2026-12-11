"""Dataset loading and validation.

A dataset loader that silently drops a bad line turns a broken case into a
missing case, and the score looks fine. These tests pin the strictness.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from evalharness.dataset import (
    DatasetError,
    category_counts,
    load_dataset,
    write_dataset,
)
from evalharness.types import Case, RubricCheck


class DatasetTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def write_lines(self, records) -> Path:
        path = self.dir / "set.jsonl"
        with path.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record) + "\n")
        return path

    def base_record(self, **overrides):
        record = {
            "id": "case-1",
            "category": "factual",
            "prompt": "Which river?",
            "reference": "The Kestrel River.",
        }
        record.update(overrides)
        return record


class LoadTests(DatasetTestCase):
    def test_loads_cases_with_optional_fields(self):
        path = self.write_lines(
            [
                self.base_record(),
                self.base_record(
                    id="case-2",
                    rubric=[{"kind": "max_words", "limit": 10, "id": "short"}],
                    tags=["prose"],
                ),
            ]
        )
        cases = load_dataset(path)
        self.assertEqual([case.id for case in cases], ["case-1", "case-2"])
        self.assertEqual(cases[0].rubric, ())
        self.assertEqual(cases[1].rubric[0].kind, "max_words")
        self.assertEqual(cases[1].rubric[0].check_id, "short")
        self.assertEqual(cases[1].tags, ("prose",))

    def test_blank_lines_are_skipped(self):
        path = self.dir / "set.jsonl"
        path.write_text(
            json.dumps(self.base_record()) + "\n\n" + json.dumps(self.base_record(id="b")) + "\n",
            encoding="utf-8",
        )
        self.assertEqual(len(load_dataset(path)), 2)

    def test_missing_file(self):
        with self.assertRaises(DatasetError):
            load_dataset(self.dir / "nope.jsonl")

    def test_empty_file_is_an_error(self):
        path = self.dir / "empty.jsonl"
        path.write_text("\n\n", encoding="utf-8")
        with self.assertRaises(DatasetError):
            load_dataset(path)

    def test_invalid_json_names_the_line(self):
        path = self.dir / "bad.jsonl"
        path.write_text('{"id": "a", }\n', encoding="utf-8")
        with self.assertRaises(DatasetError) as caught:
            load_dataset(path)
        self.assertIn(":1:", str(caught.exception))

    def test_duplicate_ids_are_rejected(self):
        path = self.write_lines([self.base_record(), self.base_record()])
        with self.assertRaises(DatasetError) as caught:
            load_dataset(path)
        self.assertIn("duplicate id", str(caught.exception))

    def test_missing_required_field(self):
        record = self.base_record()
        del record["reference"]
        path = self.write_lines([record])
        with self.assertRaises(DatasetError) as caught:
            load_dataset(path)
        self.assertIn("reference", str(caught.exception))

    def test_empty_required_field_is_missing(self):
        path = self.write_lines([self.base_record(reference="")])
        with self.assertRaises(DatasetError):
            load_dataset(path)

    def test_unknown_rubric_kind(self):
        path = self.write_lines([self.base_record(rubric=[{"kind": "vibes"}])])
        with self.assertRaises(DatasetError) as caught:
            load_dataset(path)
        self.assertIn("unknown kind", str(caught.exception))

    def test_rubric_kind_missing_its_parameter(self):
        path = self.write_lines([self.base_record(rubric=[{"kind": "max_words"}])])
        with self.assertRaises(DatasetError) as caught:
            load_dataset(path)
        self.assertIn("limit", str(caught.exception))

    def test_rubric_limit_must_be_positive_integer(self):
        path = self.write_lines(
            [self.base_record(rubric=[{"kind": "max_words", "limit": 0}])]
        )
        with self.assertRaises(DatasetError):
            load_dataset(path)

    def test_rubric_terms_must_be_a_list(self):
        path = self.write_lines(
            [self.base_record(rubric=[{"kind": "contains_any", "terms": "kelp"}])]
        )
        with self.assertRaises(DatasetError):
            load_dataset(path)

    def test_rubric_must_be_a_list(self):
        path = self.write_lines([self.base_record(rubric={"kind": "max_words", "limit": 3})])
        with self.assertRaises(DatasetError):
            load_dataset(path)

    def test_tags_must_be_strings(self):
        path = self.write_lines([self.base_record(tags=[1, 2])])
        with self.assertRaises(DatasetError):
            load_dataset(path)


class RoundTripTests(DatasetTestCase):
    def test_write_then_load(self):
        cases = [
            Case(
                id="a",
                category="cat",
                prompt="p",
                reference="r",
                rubric=(RubricCheck("max_words", {"limit": 5}, "short"),),
                tags=("t",),
            ),
            Case(id="b", category="cat", prompt="p2", reference="r2"),
        ]
        path = self.dir / "out.jsonl"
        write_dataset(path, cases)
        loaded = load_dataset(path)
        self.assertEqual([case.id for case in loaded], ["a", "b"])
        self.assertEqual(loaded[0].rubric[0].params, {"limit": 5})
        self.assertEqual(loaded[1].rubric, ())

    def test_category_counts(self):
        cases = [
            Case(id="a", category="factual", prompt="p", reference="r"),
            Case(id="b", category="factual", prompt="p", reference="r"),
            Case(id="c", category="code", prompt="p", reference="r"),
        ]
        self.assertEqual(category_counts(cases), {"code": 1, "factual": 2})


class ShippedDatasetTests(unittest.TestCase):
    """The datasets that ship with the repo must stay loadable."""

    def test_core_dataset(self):
        cases = load_dataset("data/eval_core.jsonl")
        self.assertGreaterEqual(len(cases), 40)
        self.assertTrue(all(case.rubric for case in cases if case.category in ("formatting", "code")))

    def test_ops_dataset(self):
        cases = load_dataset("data/eval_ops.jsonl")
        self.assertGreaterEqual(len(cases), 8)

    def test_mock_script_covers_every_shipped_case(self):
        from evalharness.providers.mock import load_mock_script

        script = load_mock_script("data/mock_responses.json")
        for path in ("data/eval_core.jsonl", "data/eval_ops.jsonl"):
            for case in load_dataset(path):
                self.assertIn(case.id, script["cases"], f"{case.id} has no canned response")


if __name__ == "__main__":
    unittest.main()
