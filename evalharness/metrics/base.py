"""Metric contract.

A metric scores one case at a time, and may first look at the whole run:

    class Metric:
        name: str
        requires_corpus: bool = False
        produces_detail: bool = False
        def fit(self, cases, outputs) -> None: ...      # corpus metrics only
        def score(self, case, output) -> float | None:  # None = not applicable
        def detail(self, case, output) -> list[dict]:   # optional evidence

``None`` means "this metric does not apply to this case" (a case with no
rubric, for example). It is not a zero: the runner drops ``None`` from the
mean and reports the smaller ``n`` instead of quietly scoring the case wrong.

``requires_corpus`` is why the runner has two phases. TF-IDF needs the
document frequencies of the whole run, so scoring cannot start until every
output exists.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Sequence

from ..types import Case

_ARTICLES = re.compile(r"\b(a|an|the)\b", re.IGNORECASE)
_PUNCT = re.compile(r"[^\w\s]")
_WHITESPACE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    """Lowercase, strip accents and punctuation, collapse whitespace."""

    decomposed = unicodedata.normalize("NFKD", text)
    without_marks = "".join(c for c in decomposed if not unicodedata.combining(c))
    lowered = without_marks.lower()
    stripped = _PUNCT.sub(" ", lowered)
    return _WHITESPACE.sub(" ", stripped).strip()


def normalize_answer(text: str) -> str:
    """Like :func:`normalize_text` but also drops articles, SQuAD-style."""

    return _WHITESPACE.sub(" ", _ARTICLES.sub(" ", normalize_text(text))).strip()


def tokenize(text: str) -> list[str]:
    normalized = normalize_answer(text)
    return normalized.split() if normalized else []


class Metric:
    name: str = "metric"
    requires_corpus: bool = False
    produces_detail: bool = False

    def fit(self, cases: Sequence[Case], outputs: Sequence[str]) -> None:
        """Prepare corpus statistics. No-op for per-case metrics."""

    def score(self, case: Case, output: str) -> float | None:
        raise NotImplementedError

    def detail(self, case: Case, output: str) -> list[dict]:
        return []

    def describe(self) -> dict:
        return {
            "name": self.name,
            "requires_corpus": self.requires_corpus,
            "produces_detail": self.produces_detail,
        }
