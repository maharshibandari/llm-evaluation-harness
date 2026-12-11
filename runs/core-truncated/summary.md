# Run summary: core-truncated

> Offline mock provider: answers are canned per case. The mock is not a model; latency, token counts and prices are simulated inputs.

> Mock variant 'truncate': answers were degraded on purpose. This mode exists for threshold calibration.

Run started 2026-12-12T00:52:04+0530 with harness 0.1.0. Provider `mock`, model `mock-gpt-small`, dataset `data/eval_core.jsonl` (40 cases).

## Headline

| measure | value |
|---|---:|
| cases | 40 |
| scored | 40 |
| errored (not scored) | 0 |
| error rate | 0.0% |
| provider calls | 40 |
| retries | 0 |
| prompt tokens | 2,492 |
| completion tokens | 412 |
| total tokens | 2,904 |
| cost | $0.000621 |
| wall clock | 4.09s |

## Metrics

Distributions over the 40 scored cases. `n` is smaller than the case count when a metric does not apply to every case (a case with no rubric has no rubric score); errored cases are excluded from every column here.

| metric | n | mean | p10 | p50 | p90 | min | max | pass at | pass rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| exact_match | 40 | 0.150 | 0.000 | 0.000 | 1.000 | 0.000 | 1.000 | 1.00 | 15.0% |
| token_f1 | 40 | 0.598 | 0.000 | 0.667 | 1.000 | 0.000 | 1.000 | 0.50 | 77.5% |
| tfidf_cosine | 40 | 0.633 | 0.000 | 0.685 | 1.000 | 0.000 | 1.000 | 0.55 | 70.0% |
| rubric | 24 | 0.625 | 0.000 | 0.667 | 1.000 | 0.000 | 1.000 | 0.99 | 33.3% |

## By category

| category | cases | scored | errors | exact_match | token_f1 | tfidf_cosine | rubric |
|---|---:|---:|---:|---:|---:|---:|---:|
| code | 5 | 5 | 0 | 0.000 | 0.662 | 0.837 | 0.667 |
| extraction | 6 | 6 | 0 | 0.000 | 0.596 | 0.627 | 0.167 |
| factual | 8 | 8 | 0 | 0.375 | 0.521 | 0.530 | - |
| formatting | 6 | 6 | 0 | 0.000 | 0.668 | 0.690 | 0.722 |
| instruction | 3 | 3 | 0 | 0.333 | 0.689 | 0.729 | 0.889 |
| reasoning | 8 | 8 | 0 | 0.250 | 0.500 | 0.503 | - |
| summarization | 4 | 4 | 0 | 0.000 | 0.698 | 0.697 | 0.917 |

## Retries and errors

No retries and no errored cases in this run.

## Per-case results

| case | category | status | tries | tok in/out | cost | ms | exact_match | token_f1 | tfidf_cosine | rubric |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| core-001 | factual | ok | 1 | 46/4 | $0.000009 | 95 | 0.000 | 0.000 | 0.000 | - |
| core-002 | factual | ok | 1 | 43/3 | $0.000008 | 153 | 0.000 | 0.667 | 0.731 | - |
| core-003 | factual | ok | 1 | 47/8 | $0.000012 | 80 | 0.000 | 0.000 | 0.000 | - |
| core-004 | factual | ok | 1 | 46/1 | $0.000007 | 136 | 1.000 | 1.000 | 1.000 | - |
| core-005 | factual | ok | 1 | 47/4 | $0.000009 | 58 | 0.000 | 0.500 | 0.506 | - |
| core-006 | factual | ok | 1 | 47/1 | $0.000008 | 45 | 0.000 | 0.000 | 0.000 | - |
| core-007 | factual | ok | 1 | 48/3 | $0.000009 | 116 | 1.000 | 1.000 | 1.000 | - |
| core-008 | factual | ok | 1 | 48/1 | $0.000008 | 122 | 1.000 | 1.000 | 1.000 | - |
| core-009 | reasoning | ok | 1 | 64/3 | $0.000011 | 103 | 0.000 | 0.667 | 0.675 | - |
| core-010 | reasoning | ok | 1 | 60/3 | $0.000011 | 110 | 0.000 | 0.667 | 0.675 | - |
| core-011 | reasoning | ok | 1 | 62/8 | $0.000014 | 120 | 0.000 | 0.000 | 0.000 | - |
| core-012 | reasoning | ok | 1 | 66/3 | $0.000012 | 101 | 0.000 | 0.000 | 0.000 | - |
| core-013 | reasoning | ok | 1 | 57/1 | $0.000009 | 156 | 1.000 | 1.000 | 1.000 | - |
| core-014 | reasoning | ok | 1 | 61/1 | $0.000010 | 67 | 1.000 | 1.000 | 1.000 | - |
| core-015 | reasoning | ok | 1 | 60/9 | $0.000014 | 79 | 0.000 | 0.000 | 0.000 | - |
| core-016 | reasoning | ok | 1 | 60/3 | $0.000011 | 58 | 0.000 | 0.667 | 0.675 | - |
| core-017 | extraction | ok | 1 | 81/10 | $0.000018 | 108 | 0.000 | 0.667 | 0.775 | 0.500 |
| core-018 | extraction | ok | 1 | 75/13 | $0.000019 | 91 | 0.000 | 0.706 | 0.710 | 0.500 |
| core-019 | extraction | ok | 1 | 82/13 | $0.000020 | 66 | 0.000 | 0.667 | 0.677 | 0.000 |
| core-020 | extraction | ok | 1 | 78/13 | $0.000019 | 100 | 0.000 | 0.706 | 0.718 | 0.000 |
| core-021 | extraction | ok | 1 | 81/6 | $0.000016 | 109 | 0.000 | 0.400 | 0.481 | 0.000 |
| core-022 | extraction | ok | 1 | 78/13 | $0.000019 | 69 | 0.000 | 0.429 | 0.403 | 0.000 |
| core-023 | formatting | ok | 1 | 66/16 | $0.000019 | 110 | 0.000 | 0.615 | 0.818 | 0.667 |
| core-024 | formatting | ok | 1 | 56/26 | $0.000024 | 78 | 0.000 | 0.875 | 0.888 | 1.000 |
| core-025 | formatting | ok | 1 | 55/14 | $0.000017 | 83 | 0.000 | 0.615 | 0.607 | 0.667 |
| core-026 | formatting | ok | 1 | 52/3 | $0.000010 | 91 | 0.000 | 0.667 | 0.639 | 1.000 |
| core-027 | formatting | ok | 1 | 58/8 | $0.000013 | 101 | 0.000 | 0.667 | 0.660 | 0.500 |
| core-028 | formatting | ok | 1 | 64/21 | $0.000022 | 128 | 0.000 | 0.571 | 0.529 | 0.500 |
| core-029 | summarization | ok | 1 | 90/17 | $0.000024 | 118 | 0.000 | 0.636 | 0.625 | 1.000 |
| core-030 | summarization | ok | 1 | 88/30 | $0.000031 | 108 | 0.000 | 0.560 | 0.529 | 0.667 |
| core-031 | summarization | ok | 1 | 90/43 | $0.000039 | 151 | 0.000 | 0.762 | 0.815 | 1.000 |
| core-032 | summarization | ok | 1 | 96/27 | $0.000031 | 47 | 0.000 | 0.833 | 0.819 | 1.000 |
| core-033 | code | ok | 1 | 58/10 | $0.000015 | 131 | 0.000 | 0.625 | 0.845 | 0.333 |
| core-034 | code | ok | 1 | 58/17 | $0.000019 | 40 | 0.000 | 0.583 | 0.841 | 0.667 |
| core-035 | code | ok | 1 | 51/3 | $0.000009 | 144 | 0.000 | 0.857 | 0.910 | 1.000 |
| core-036 | code | ok | 1 | 61/29 | $0.000027 | 86 | 0.000 | 0.629 | 0.836 | 0.667 |
| core-037 | code | ok | 1 | 60/9 | $0.000014 | 60 | 0.000 | 0.615 | 0.752 | 0.667 |
| core-038 | instruction | ok | 1 | 48/1 | $0.000008 | 148 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-039 | instruction | ok | 1 | 48/6 | $0.000011 | 157 | 0.000 | 0.400 | 0.496 | 0.667 |
| core-040 | instruction | ok | 1 | 56/8 | $0.000013 | 152 | 0.000 | 0.667 | 0.692 | 1.000 |

## Run configuration

| setting | value |
|---|---|
| backoff_base_s | 0.25 |
| backoff_factor | 2.0 |
| dataset | data/eval_core.jsonl |
| jitter | 0.1 |
| max_attempts | 3 |
| metrics | exact_match, token_f1, tfidf_cosine, rubric |
| mock_script | data/mock_responses.json |
| model | mock-gpt-small |
| out_dir | runs/core-truncated |
| provider | mock |
| run_label | core-truncated |
| seed | 7 |
| timeout_s | 2.0 |
| variant | truncate |

## Artifacts

- `results.json`: full record, every attempt and score
- `summary.md`: this file
- `per_case.csv`: one row per case
