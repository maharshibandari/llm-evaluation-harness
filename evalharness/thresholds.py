"""Pass thresholds per metric.

A threshold answers one question: "is this case's score good enough?" Without
one, a mean is a number with no verdict attached, and a regression gate has
nothing to gate on.

These values are **measured, not asserted**. ``python -m evalharness calibrate``
runs the harness over the shipped dataset in the faithful mode and in four
degraded modes, then reports each metric's distribution and how many cases pass
each threshold. The measured tables behind these numbers are in
``docs/thresholds.md``; re-run the calibration after changing the dataset, the
mock script or a metric, and update this table with what it prints.

Measured on the 40-case core set, 2026-12-12 (see docs/thresholds.md):

* ``token_f1`` 0.50 - faithful p10 measured at 0.500. At 0.50, 92.5% of
  faithful answers pass, 0% of off-topic and empty answers pass, and 77.5% of
  truncated answers pass. The last number is the honest weakness: half an
  answer still shares most of its words with the reference.
* ``tfidf_cosine`` 0.55 - faithful p10 measured at 0.549. At 0.55, 87.5% of
  faithful answers pass, 0% of off-topic and empty answers pass, 70% of
  truncated answers pass.
* ``exact_match`` 1.00 - the metric is binary, so its only positive value is
  the threshold. 62.5% of faithful answers pass.
* ``rubric`` 0.99 - a rubric score is the fraction of binary checks passed, and
  a case passes only when every check passed. 79.2% of rubric cases pass.

The two similarity metrics cannot detect word order (they are bag-of-words
scores) and they are generous with partial answers. That is why the harness
reports all four side by side instead of collapsing them into one number.
"""

from __future__ import annotations

#: metric name -> minimum score for a case to count as passing.
THRESHOLDS: dict[str, float] = {
    "exact_match": 1.0,
    "token_f1": 0.50,
    "tfidf_cosine": 0.55,
    "rubric": 0.99,
}

#: One line per metric: where the number came from.
THRESHOLD_NOTES: dict[str, str] = {
    "exact_match": "binary metric; the threshold is its only positive value",
    "token_f1": "measured faithful p10 (0.500); see docs/thresholds.md",
    "tfidf_cosine": "measured faithful p10 (0.549); see docs/thresholds.md",
    "rubric": "every rubric check must pass",
}


def threshold_for(metric_name: str) -> float | None:
    return THRESHOLDS.get(metric_name)
