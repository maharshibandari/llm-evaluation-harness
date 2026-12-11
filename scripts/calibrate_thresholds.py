#!/usr/bin/env python3
"""Measure metric distributions and rewrite ``docs/thresholds.md``.

This is a thin wrapper around ``python -m evalharness calibrate`` so the
threshold evidence can be regenerated with one command from a bare checkout.

    python scripts/calibrate_thresholds.py

After it runs, copy the numbers it prints into ``evalharness/thresholds.py``.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evalharness.calibrate import (  # noqa: E402
    DEFAULT_DEGRADED_VARIANTS,
    calibrate,
    render_calibration_markdown,
)
from evalharness.dataset import load_dataset  # noqa: E402
from evalharness.metrics import METRIC_REGISTRY  # noqa: E402
from evalharness.providers.mock import load_mock_script  # noqa: E402


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    dataset = root / "data" / "eval_core.jsonl"
    script = root / "data" / "mock_responses.json"
    out = root / "docs" / "thresholds.md"

    report = calibrate(
        load_dataset(dataset),
        load_mock_script(script),
        metric_names=list(METRIC_REGISTRY),
        variants=DEFAULT_DEGRADED_VARIANTS,
        dataset_label=str(dataset.relative_to(root)),
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_calibration_markdown(report), encoding="utf-8")
    print(render_calibration_markdown(report))
    print(f"wrote {out.relative_to(root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
