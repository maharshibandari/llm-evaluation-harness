# Run summary: ops

> Offline mock provider: answers are canned per case. The mock is not a model; latency, token counts and prices are simulated inputs.

Run started 2026-12-12T00:53:19+0530 with harness 0.1.0. Provider `mock`, model `mock-gpt-small`, dataset `data/eval_ops.jsonl` (8 cases).

## Headline

| measure | value |
|---|---:|
| cases | 8 |
| scored | 4 |
| errored (not scored) | 4 |
| error rate | 50.0% |
| provider calls | 16 |
| retries | 8 |
| prompt tokens | 183 |
| completion tokens | 9 |
| total tokens | 192 |
| cost | $0.000033 |
| wall clock | 2.51s |

## Metrics

Distributions over the 4 scored cases. `n` is smaller than the case count when a metric does not apply to every case (a case with no rubric has no rubric score); errored cases are excluded from every column here.

| metric | n | mean | p10 | p50 | p90 | min | max | pass at | pass rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| exact_match | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.00 | 100.0% |
| token_f1 | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.50 | 100.0% |
| tfidf_cosine | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.55 | 100.0% |
| rubric | 0 | - | - | - | - | - | - | 0.99 | - |

## By category

| category | cases | scored | errors | exact_match | token_f1 | tfidf_cosine | rubric |
|---|---:|---:|---:|---:|---:|---:|---:|
| operational | 8 | 4 | 4 | 1.000 | 1.000 | 1.000 | - |

## Retries and errors

8 retries across 16 provider calls; 4 case(s) ended in error and were **not scored**.

| final error kind | cases |
|---|---:|
| auth | 1 |
| bad_request | 1 |
| rate_limit | 1 |
| server_error | 1 |

| case | error kind | attempts | message |
|---|---|---:|---:|
| ops-004 | auth | 1 | 401 invalid api key |
| ops-005 | rate_limit | 3 | simulated rate_limit failure |
| ops-006 | bad_request | 1 | 400 unknown field 'seed' |
| ops-007 | server_error | 3 | simulated server_error failure |

| case | after attempt | error kind | backoff |
|---|---:|---:|---:|
| ops-001 | 1 | rate_limit | 0.050s |
| ops-002 | 1 | server_error | 0.053s |
| ops-002 | 2 | server_error | 0.104s |
| ops-003 | 1 | timeout | 0.050s |
| ops-005 | 1 | rate_limit | 0.051s |
| ops-005 | 2 | rate_limit | 0.106s |
| ops-007 | 1 | rate_limit | 0.053s |
| ops-007 | 2 | server_error | 0.106s |

## Per-case results

| case | category | status | tries | tok in/out | cost | ms | exact_match | token_f1 | tfidf_cosine | rubric |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ops-001 | operational | ok | 2 | 46/4 | $0.000009 | 262 | 1.000 | 1.000 | 1.000 | - |
| ops-002 | operational | ok | 3 | 46/1 | $0.000007 | 404 | 1.000 | 1.000 | 1.000 | - |
| ops-003 | operational | ok | 2 | 48/1 | $0.000008 | 505 | 1.000 | 1.000 | 1.000 | - |
| ops-004 | operational | error | 1 | 0/0 | $0.000000 | 150 | - | - | - | - |
| ops-005 | operational | error | 3 | 0/0 | $0.000000 | 442 | - | - | - | - |
| ops-006 | operational | error | 1 | 0/0 | $0.000000 | 138 | - | - | - | - |
| ops-007 | operational | error | 3 | 0/0 | $0.000000 | 408 | - | - | - | - |
| ops-008 | operational | ok | 1 | 43/3 | $0.000008 | 200 | 1.000 | 1.000 | 1.000 | - |

## Run configuration

| setting | value |
|---|---|
| backoff_base_s | 0.05 |
| backoff_factor | 2.0 |
| dataset | data/eval_ops.jsonl |
| jitter | 0.1 |
| max_attempts | 3 |
| metrics | exact_match, token_f1, tfidf_cosine, rubric |
| mock_script | data/mock_responses.json |
| model | mock-gpt-small |
| out_dir | runs/ops |
| provider | mock |
| run_label | ops |
| seed | 7 |
| timeout_s | 0.3 |
| variant | faithful |

## Artifacts

- `results.json`: full record, every attempt and score
- `summary.md`: this file
- `per_case.csv`: one row per case
