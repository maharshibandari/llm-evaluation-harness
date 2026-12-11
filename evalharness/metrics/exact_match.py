"""Exact match on a normalized answer.

Normalization is deliberately conservative: case, accents, punctuation and
whitespace are ignored, but word order and word choice are not. That makes the
metric a strict floor: if a case fails exact match it can still score on token
F1 and TF-IDF cosine, and if it passes, the answer really is the same string.
"""

from __future__ import annotations

from ..types import Case
from .base import Metric, normalize_text


class ExactMatch(Metric):
    name = "exact_match"

    def __init__(self, strict: bool = False) -> None:
        #: ``strict`` compares the raw strings with only whitespace collapsed.
        self.strict = strict

    def score(self, case: Case, output: str) -> float:
        if self.strict:
            left = " ".join(output.split())
            right = " ".join(case.reference.split())
        else:
            left = normalize_text(output)
            right = normalize_text(case.reference)
        return 1.0 if left == right else 0.0

    def describe(self) -> dict:
        info = super().describe()
        info["strict"] = self.strict
        return info
