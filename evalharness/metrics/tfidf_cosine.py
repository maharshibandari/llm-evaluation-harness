"""TF-IDF cosine similarity between the answer and the reference.

A bag-of-words metric with corpus-level IDF. It tolerates reordering and
paraphrase better than token F1, and unlike F1 it does not saturate: a long
answer that repeats the reference words but adds unrelated ones loses cosine
similarity even when recall is high.

IDF is smoothed (``log((1+N)/(1+df)) + 1``) so a term that appears in every
document still counts a little, and both vectors are L2-normalized, which
makes the score bounded in [0, 1].
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Sequence

from ..types import Case
from .base import Metric, tokenize


class TfidfCosine(Metric):
    name = "tfidf_cosine"
    requires_corpus = True

    def __init__(self) -> None:
        self._idf: dict[str, float] = {}
        self._reference_vectors: dict[str, dict[str, float]] = {}
        self._documents = 0

    def fit(self, cases: Sequence[Case], outputs: Sequence[str]) -> None:
        documents = [tokenize(case.reference) for case in cases]
        documents.extend(tokenize(output) for output in outputs)
        self._documents = len(documents)
        doc_freq: Counter[str] = Counter()
        for tokens in documents:
            doc_freq.update(set(tokens))
        self._idf = {
            term: math.log((1 + self._documents) / (1 + df)) + 1.0
            for term, df in doc_freq.items()
        }
        self._reference_vectors = {
            case.id: self._vectorize(tokenize(case.reference)) for case in cases
        }

    def _vectorize(self, tokens: Sequence[str]) -> dict[str, float]:
        if not tokens:
            return {}
        counts = Counter(tokens)
        vector = {
            term: (1.0 + math.log(count)) * self._idf.get(term, 1.0)
            for term, count in counts.items()
        }
        norm = math.sqrt(sum(value * value for value in vector.values()))
        if norm == 0:
            return {}
        return {term: value / norm for term, value in vector.items()}

    def score(self, case: Case, output: str) -> float:
        if not self._idf:
            raise RuntimeError("TfidfCosine.score called before fit()")
        reference = self._reference_vectors.get(case.id)
        if reference is None:
            reference = self._vectorize(tokenize(case.reference))
        candidate = self._vectorize(tokenize(output))
        if not reference or not candidate:
            return 0.0
        # Both vectors are unit length, so the dot product is the cosine.
        similarity = sum(
            value * candidate.get(term, 0.0) for term, value in reference.items()
        )
        return max(0.0, min(1.0, similarity))

    def describe(self) -> dict:
        info = super().describe()
        info["documents_fitted"] = self._documents
        info["vocabulary_size"] = len(self._idf)
        return info
