# Run summary: core

> Offline mock provider: answers are canned per case. The mock is not a model; latency, token counts and prices are simulated inputs.

Run started 2026-12-12T00:53:14+0530 with harness 0.1.0. Provider `mock`, model `mock-gpt-small`, dataset `data/eval_core.jsonl` (40 cases).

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
| exact_match | 40 | 0.625 | 0.000 | 1.000 | 1.000 | 0.000 | 1.000 | 1.00 | 62.5% |
| token_f1 | 40 | 0.858 | 0.500 | 1.000 | 1.000 | 0.000 | 1.000 | 0.50 | 92.5% |
| tfidf_cosine | 40 | 0.867 | 0.549 | 1.000 | 1.000 | 0.000 | 1.000 | 0.55 | 87.5% |
| rubric | 24 | 0.833 | 0.150 | 1.000 | 1.000 | 0.000 | 1.000 | 0.99 | 79.2% |

## By category

| category | cases | scored | errors | exact_match | token_f1 | tfidf_cosine | rubric |
|---|---:|---:|---:|---:|---:|---:|---:|
| code | 5 | 5 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| extraction | 6 | 6 | 0 | 0.333 | 0.883 | 0.882 | 0.583 |
| factual | 8 | 8 | 0 | 0.625 | 0.750 | 0.769 | - |
| formatting | 6 | 6 | 0 | 0.667 | 0.871 | 0.881 | 0.917 |
| instruction | 3 | 3 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| reasoning | 8 | 8 | 0 | 0.625 | 0.806 | 0.818 | - |
| summarization | 4 | 4 | 0 | 0.250 | 0.841 | 0.855 | 0.750 |

## Retries and errors

No retries and no errored cases in this run.

## Per-case results

| case | category | status | tries | tok in/out | cost | ms | exact_match | token_f1 | tfidf_cosine | rubric |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| core-001 | factual | ok | 1 | 46/4 | $0.000009 | 95 | 1.000 | 1.000 | 1.000 | - |
| core-002 | factual | ok | 1 | 43/3 | $0.000008 | 153 | 1.000 | 1.000 | 1.000 | - |
| core-003 | factual | ok | 1 | 47/8 | $0.000012 | 80 | 0.000 | 0.333 | 0.475 | - |
| core-004 | factual | ok | 1 | 46/1 | $0.000007 | 136 | 1.000 | 1.000 | 1.000 | - |
| core-005 | factual | ok | 1 | 47/4 | $0.000009 | 58 | 1.000 | 1.000 | 1.000 | - |
| core-006 | factual | ok | 1 | 47/1 | $0.000008 | 45 | 0.000 | 0.000 | 0.000 | - |
| core-007 | factual | ok | 1 | 48/3 | $0.000009 | 116 | 0.000 | 0.667 | 0.675 | - |
| core-008 | factual | ok | 1 | 48/1 | $0.000008 | 122 | 1.000 | 1.000 | 1.000 | - |
| core-009 | reasoning | ok | 1 | 64/3 | $0.000011 | 103 | 1.000 | 1.000 | 1.000 | - |
| core-010 | reasoning | ok | 1 | 60/3 | $0.000011 | 110 | 1.000 | 1.000 | 1.000 | - |
| core-011 | reasoning | ok | 1 | 62/8 | $0.000014 | 120 | 0.000 | 0.500 | 0.543 | - |
| core-012 | reasoning | ok | 1 | 66/3 | $0.000012 | 101 | 0.000 | 0.500 | 0.455 | - |
| core-013 | reasoning | ok | 1 | 57/1 | $0.000009 | 156 | 1.000 | 1.000 | 1.000 | - |
| core-014 | reasoning | ok | 1 | 61/1 | $0.000010 | 67 | 1.000 | 1.000 | 1.000 | - |
| core-015 | reasoning | ok | 1 | 60/9 | $0.000014 | 79 | 0.000 | 0.444 | 0.550 | - |
| core-016 | reasoning | ok | 1 | 60/3 | $0.000011 | 58 | 1.000 | 1.000 | 1.000 | - |
| core-017 | extraction | ok | 1 | 81/10 | $0.000018 | 108 | 0.000 | 1.000 | 1.000 | 1.000 |
| core-018 | extraction | ok | 1 | 75/13 | $0.000019 | 91 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-019 | extraction | ok | 1 | 82/13 | $0.000020 | 66 | 0.000 | 0.900 | 0.885 | 0.500 |
| core-020 | extraction | ok | 1 | 78/13 | $0.000019 | 100 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-021 | extraction | ok | 1 | 81/6 | $0.000016 | 109 | 0.000 | 0.769 | 0.777 | 0.000 |
| core-022 | extraction | ok | 1 | 78/13 | $0.000019 | 69 | 0.000 | 0.632 | 0.628 | 0.000 |
| core-023 | formatting | ok | 1 | 66/16 | $0.000019 | 110 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-024 | formatting | ok | 1 | 56/26 | $0.000024 | 78 | 0.000 | 0.560 | 0.601 | 1.000 |
| core-025 | formatting | ok | 1 | 55/14 | $0.000017 | 83 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-026 | formatting | ok | 1 | 52/3 | $0.000010 | 91 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-027 | formatting | ok | 1 | 58/8 | $0.000013 | 101 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-028 | formatting | ok | 1 | 64/21 | $0.000022 | 128 | 0.000 | 0.667 | 0.687 | 0.500 |
| core-029 | summarization | ok | 1 | 90/17 | $0.000024 | 118 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-030 | summarization | ok | 1 | 88/30 | $0.000031 | 107 | 0.000 | 0.667 | 0.749 | 1.000 |
| core-031 | summarization | ok | 1 | 90/43 | $0.000039 | 151 | 0.000 | 0.897 | 0.900 | 1.000 |
| core-032 | summarization | ok | 1 | 96/27 | $0.000031 | 47 | 0.000 | 0.800 | 0.772 | 0.000 |
| core-033 | code | ok | 1 | 58/10 | $0.000015 | 131 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-034 | code | ok | 1 | 58/17 | $0.000019 | 40 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-035 | code | ok | 1 | 51/3 | $0.000009 | 144 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-036 | code | ok | 1 | 61/29 | $0.000027 | 86 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-037 | code | ok | 1 | 60/9 | $0.000014 | 60 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-038 | instruction | ok | 1 | 48/1 | $0.000008 | 148 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-039 | instruction | ok | 1 | 48/6 | $0.000011 | 157 | 1.000 | 1.000 | 1.000 | 1.000 |
| core-040 | instruction | ok | 1 | 56/8 | $0.000013 | 152 | 1.000 | 1.000 | 1.000 | 1.000 |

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
| out_dir | runs/core |
| provider | mock |
| run_label | core |
| seed | 7 |
| timeout_s | 2.0 |
| variant | faithful |

## Artifacts

- `results.json`: full record, every attempt and score
- `summary.md`: this file
- `per_case.csv`: one row per case
