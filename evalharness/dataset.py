"""Loading and validating evaluation datasets (JSON Lines).

A dataset is a ``.jsonl`` file with one case per line:

    {
      "id": "core-fact-01",
      "category": "factual",
      "prompt": "Which river feeds the harbour at Vellamar?",
      "reference": "The Kestrel River.",
      "rubric": [{"kind": "contains_any", "terms": ["Kestrel"]}],
      "tags": ["short-answer"]
    }

``rubric`` and ``tags`` are optional. Validation is strict and reports the
line number, because a silently skipped case is a silently wrong score.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Sequence

from .types import RUBRIC_CHECK_KINDS, Case, RubricCheck

REQUIRED_FIELDS = ("id", "category", "prompt", "reference")

#: Required parameters per rubric check kind.
RUBRIC_PARAMS: dict[str, tuple[str, ...]] = {
    "contains_any": ("terms",),
    "contains_all": ("terms",),
    "not_contains": ("terms",),
    "regex": ("pattern",),
    "max_words": ("limit",),
    "min_words": ("limit",),
    "json_keys": ("keys",),
    "starts_with": ("prefix",),
}


class DatasetError(ValueError):
    """A dataset failed validation. The message names the file and line."""


def _fail(path: Path, line_no: int, message: str) -> DatasetError:
    return DatasetError(f"{path}:{line_no}: {message}")


def _parse_rubric(path: Path, line_no: int, raw: Any) -> tuple[RubricCheck, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise _fail(path, line_no, "rubric must be a list")
    checks: list[RubricCheck] = []
    for position, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise _fail(path, line_no, f"rubric[{position}] must be an object")
        kind = item.get("kind")
        if kind not in RUBRIC_CHECK_KINDS:
            raise _fail(
                path,
                line_no,
                f"rubric[{position}] has unknown kind {kind!r}; "
                f"expected one of {', '.join(RUBRIC_CHECK_KINDS)}",
            )
        params = {k: v for k, v in item.items() if k not in ("kind", "id")}
        for required in RUBRIC_PARAMS[kind]:
            if required not in params:
                raise _fail(
                    path, line_no, f"rubric[{position}] ({kind}) needs {required!r}"
                )
        if kind in ("contains_any", "contains_all", "not_contains", "json_keys"):
            key = RUBRIC_PARAMS[kind][0]
            if not isinstance(params[key], list) or not params[key]:
                raise _fail(
                    path, line_no, f"rubric[{position}] ({kind}) expects a list"
                )
        if kind in ("max_words", "min_words"):
            limit = params["limit"]
            if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
                raise _fail(
                    path, line_no, f"rubric[{position}] ({kind}) limit must be a positive int"
                )
        check_id = item.get("id") or f"r{position}"
        checks.append(RubricCheck(kind=kind, params=params, check_id=str(check_id)))
    return tuple(checks)


def parse_case(path: Path, line_no: int, raw: Any) -> Case:
    if not isinstance(raw, dict):
        raise _fail(path, line_no, "case must be a JSON object")
    missing = [f for f in REQUIRED_FIELDS if not raw.get(f)]
    if missing:
        raise _fail(path, line_no, f"missing required field(s): {', '.join(missing)}")
    for field_name in REQUIRED_FIELDS:
        if not isinstance(raw[field_name], str):
            raise _fail(path, line_no, f"{field_name} must be a string")
    tags = raw.get("tags") or []
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise _fail(path, line_no, "tags must be a list of strings")
    return Case(
        id=raw["id"],
        category=raw["category"],
        prompt=raw["prompt"],
        reference=raw["reference"],
        rubric=_parse_rubric(path, line_no, raw.get("rubric")),
        tags=tuple(tags),
    )


def load_dataset(path: str | Path) -> list[Case]:
    """Load and validate a JSONL dataset. Ids must be unique."""

    path = Path(path)
    if not path.exists():
        raise DatasetError(f"{path}: file not found")
    cases: list[Case] = []
    seen: dict[str, int] = {}
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise _fail(path, line_no, f"invalid JSON ({exc.msg})") from exc
            case = parse_case(path, line_no, raw)
            if case.id in seen:
                raise _fail(
                    path,
                    line_no,
                    f"duplicate id {case.id!r} (first seen on line {seen[case.id]})",
                )
            seen[case.id] = line_no
            cases.append(case)
    if not cases:
        raise DatasetError(f"{path}: no cases found")
    return cases


def write_dataset(path: str | Path, cases: Sequence[Case]) -> None:
    """Write cases back out in the same JSONL shape (used by tooling/tests)."""

    path = Path(path)
    with path.open("w", encoding="utf-8") as handle:
        for case in cases:
            record: dict[str, Any] = {
                "id": case.id,
                "category": case.category,
                "prompt": case.prompt,
                "reference": case.reference,
            }
            if case.rubric:
                record["rubric"] = [
                    {"kind": c.kind, "id": c.check_id, **dict(c.params)}
                    for c in case.rubric
                ]
            if case.tags:
                record["tags"] = list(case.tags)
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def category_counts(cases: Iterable[Case]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for case in cases:
        counts[case.category] = counts.get(case.category, 0) + 1
    return dict(sorted(counts.items()))
