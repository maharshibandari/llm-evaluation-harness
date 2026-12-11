"""Rubric checks: a small set of binary, inspectable requirements per case.

Text metrics compare an answer to a reference. A rubric checks properties a
reference cannot express: "is valid JSON with these keys", "is under 40 words",
"never mentions the disallowed phrase". Each check is worth one point, so the
case score is the fraction of checks passed, and every check's verdict is kept
so a failing score can be read rather than guessed at.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Mapping, Sequence

from ..types import Case, RubricCheck
from .base import Metric


def _as_list(value: Any) -> list[str]:
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value]
    return [str(value)]


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return stripped


def _check_contains_any(check: RubricCheck, output: str) -> tuple[bool, str]:
    terms = _as_list(check.params["terms"])
    lowered = output.lower()
    hits = [t for t in terms if t.lower() in lowered]
    return bool(hits), f"matched {hits}" if hits else f"none of {terms}"


def _check_contains_all(check: RubricCheck, output: str) -> tuple[bool, str]:
    terms = _as_list(check.params["terms"])
    lowered = output.lower()
    missing = [t for t in terms if t.lower() not in lowered]
    return not missing, f"missing {missing}" if missing else "all terms present"


def _check_not_contains(check: RubricCheck, output: str) -> tuple[bool, str]:
    terms = _as_list(check.params["terms"])
    lowered = output.lower()
    hits = [t for t in terms if t.lower() in lowered]
    return not hits, f"found {hits}" if hits else "no forbidden terms"


def _check_regex(check: RubricCheck, output: str) -> tuple[bool, str]:
    pattern = str(check.params["pattern"])
    match = re.search(pattern, output, re.IGNORECASE | re.MULTILINE)
    return bool(match), f"matched {match.group(0)[:60]!r}" if match else "no match"


def _check_max_words(check: RubricCheck, output: str) -> tuple[bool, str]:
    limit = int(check.params["limit"])
    words = len(output.split())
    return words <= limit, f"{words} words (limit {limit})"


def _check_min_words(check: RubricCheck, output: str) -> tuple[bool, str]:
    limit = int(check.params["limit"])
    words = len(output.split())
    return words >= limit, f"{words} words (minimum {limit})"


def _check_json_keys(check: RubricCheck, output: str) -> tuple[bool, str]:
    keys = _as_list(check.params["keys"])
    candidate = _strip_code_fence(output)
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError as exc:
        return False, f"invalid JSON: {exc.msg}"
    if not isinstance(parsed, dict):
        return False, f"JSON was {type(parsed).__name__}, not an object"
    missing = [k for k in keys if k not in parsed]
    return not missing, f"missing keys {missing}" if missing else "all keys present"


def _check_starts_with(check: RubricCheck, output: str) -> tuple[bool, str]:
    prefix = str(check.params["prefix"])
    ok = output.lstrip().lower().startswith(prefix.lower())
    return ok, f"starts with {prefix!r}" if ok else f"does not start with {prefix!r}"


CHECKS: Mapping[str, Callable[[RubricCheck, str], tuple[bool, str]]] = {
    "contains_any": _check_contains_any,
    "contains_all": _check_contains_all,
    "not_contains": _check_not_contains,
    "regex": _check_regex,
    "max_words": _check_max_words,
    "min_words": _check_min_words,
    "json_keys": _check_json_keys,
    "starts_with": _check_starts_with,
}


class Rubric(Metric):
    name = "rubric"
    produces_detail = True

    def score(self, case: Case, output: str) -> float | None:
        """``None`` when the case has no rubric, so cases that were never meant
        to be rubric-checked do not drag the mean toward zero."""

        if not case.rubric:
            return None
        detail = self.detail(case, output)
        passed = sum(1 for item in detail if item["passed"])
        return passed / len(detail)

    def detail(self, case: Case, output: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for check in case.rubric:
            handler = CHECKS[check.kind]
            try:
                passed, evidence = handler(check, output)
            except Exception as exc:  # a broken check must not pass silently
                passed, evidence = False, f"check raised {type(exc).__name__}: {exc}"
            items.append(
                {
                    "check_id": check.check_id,
                    "kind": check.kind,
                    "passed": bool(passed),
                    "evidence": evidence,
                }
            )
        return items


def failing_checks(detail: Sequence[Mapping[str, Any]]) -> list[str]:
    return [str(item["check_id"]) for item in detail if not item.get("passed")]
