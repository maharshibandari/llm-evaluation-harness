"""Token-level F1, the SQuAD-style overlap score.

Precision and recall are computed over the multiset of normalized tokens with
articles removed, then combined as ``2PR/(P+R)``. It rewards a correct answer
that is worded differently from the reference, which exact match cannot, and
it punishes padding, which a substring check cannot.
"""

from __future__ import annotations

from collections import Counter
from ..types import Case
from .base import Metric, tokenize


def token_f1(prediction: str, reference: str) -> float:
    pred_tokens = tokenize(prediction)
    ref_tokens = tokenize(reference)
    if not pred_tokens and not ref_tokens:
        return 1.0
    if not pred_tokens or not ref_tokens:
        return 0.0
    pred_counts = Counter(pred_tokens)
    ref_counts = Counter(ref_tokens)
    overlap = sum((pred_counts & ref_counts).values())
    if overlap == 0:
        return 0.0
    precision = overlap / len(pred_tokens)
    recall = overlap / len(ref_tokens)
    return 2 * precision * recall / (precision + recall)


class TokenF1(Metric):
    name = "token_f1"

    def score(self, case: Case, output: str) -> float:
        return token_f1(output, case.reference)
