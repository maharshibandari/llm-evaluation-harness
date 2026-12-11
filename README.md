# llm-evaluation-harness

![A real run: 40 cases scored, then the metric table](docs/demo.png)

[![CI](https://github.com/maharshibandari/llm-evaluation-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/maharshibandari/llm-evaluation-harness/actions/workflows/ci.yml) ![MIT licence](https://img.shields.io/badge/license-MIT-blue) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)

| | |
| --- | --- |
| **What it is** | A small harness for evaluating LLM answers: run a dataset, score it with four metrics, write a report, and compare two runs case by case so a regression cannot hide in an average. |
| **Headline result** | A full 40-case run in about four seconds with no API key: 40 scored, 0 errors, 0 retries, and the metric table above. |
| **Stack** | Python 3.10+, standard library only. No SDK, no install step, no key. |
| **Tests** | 187 tests; GitHub Actions CI on Python 3.10, 3.11 and 3.12, then a real run. |
| **Where to start** | [Quick start](#quick-start) - no install step, no key. |


A small harness for evaluating LLM answers: run a dataset, score it with four
metrics, write a report, and compare two runs case by case so a regression
cannot hide in an average.

It is **standard library only** (Python 3.10+). There is no SDK, no
`requirements.txt`, and no API key needed to see it work: a deterministic mock
provider answers from canned responses, so a bare checkout produces a real run
with real artifacts in about four seconds.

> ### The mock is not a model
>
> `MockProvider` replays hand-written answers, one per case. It does not call
> any model, and it cannot tell you how a model would do. Everything a real API
> would report is simulated on purpose:
>
> * **answers** come from `data/mock_responses.json`;
> * **latency** comes from the case's step or a hash of the case and attempt;
> * **token counts** are estimated with a fixed rule (words x 1.3);
> * **prices** in `evalharness/cost.py` are made up for the mock models.
>
> The harness exists to make evaluation mechanics visible and testable:
> retries, timeouts, error accounting, cost, scoring, regression gates. Point it
> at a real endpoint with `--provider openai --base-url ... --model ...` and the
> same code runs unchanged; only the numbers stop being simulated.

## Quick start

```bash
git clone https://github.com/maharshibandari/llm-evaluation-harness
cd llm-evaluation-harness

# one run: no install step, no API key
python3 -m evalharness run \
  --dataset data/eval_core.jsonl \
  --mock data/mock_responses.json \
  --out runs/core

cat runs/core/summary.md        # human-readable report
head -3 runs/core/per_case.csv  # one row per case
```

The `run` command prints a line per case as it goes, then the metric table:

```
[ 1/40] core-001               ok    tries=1     95ms tok 46/4 $0.000009
...
run complete in 4.09s: 40 cases, 40 scored, 0 error (0.0%, not scored), 0 retries, 2904 tokens, $0.000621

metric         n   mean    p10    p50    p90  pass at  pass rate
------------  --  -----  -----  -----  -----  -------  ---------
exact_match   40  0.625  0.000  1.000  1.000     1.00      62.5%
token_f1      40  0.858  0.500  1.000  1.000     0.50      92.5%
tfidf_cosine  40  0.867  0.549  1.000  1.000     0.55      87.5%
rubric        24  0.833  0.150  1.000  1.000     0.99      79.2%
```

Comparing two runs, with a gate that fails the command on a regression:

```bash
python3 -m evalharness compare runs/core runs/core-truncated \
  --primary-metric token_f1 --tolerance 0.05 --fail-on-regression
# exits 1 when any case got worse than the tolerance
```

Regenerating the threshold evidence:

```bash
python3 scripts/calibrate_thresholds.py   # rewrites docs/thresholds.md
```

`pip install -e .` also gives you an `evalharness` console script. It is not
required: every command here works from a bare checkout with `python3 -m`.

![The same run, revealed as it happens](docs/demo.gif)

_The animation is the captured output of the command above, replayed line by line._

## What this build measured

These are the numbers this build produced on this machine, not targets and not
figures copied from anywhere. Every run below is checked in under `runs/`, so
you can read `results.json` and re-derive any row.

**Core set** (`runs/core`, 40 cases, mock in faithful mode):
40 cases, 40 scored, 0 errored (0.0%), 0 retries, 2904 tokens, $0.000621, 4.09s

| metric | n | mean | p10 | p50 | p90 | min | pass at | pass rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `exact_match` | 40 | 0.625 | 0.000 | 1.000 | 1.000 | 0.000 | 1.00 | 62.5% |
| `token_f1` | 40 | 0.858 | 0.500 | 1.000 | 1.000 | 0.000 | 0.50 | 92.5% |
| `tfidf_cosine` | 40 | 0.867 | 0.549 | 1.000 | 1.000 | 0.000 | 0.55 | 87.5% |
| `rubric` | 24 | 0.833 | 0.150 | 1.000 | 1.000 | 0.000 | 0.99 | 79.2% |

`n` is smaller than 40 for `rubric` because only 24 cases carry rubric checks,
and a metric that does not apply to a case is reported as missing rather than
scored zero.

**By category** (`runs/core`):

| category | cases | scored | exact_match | token_f1 | tfidf_cosine | rubric |
|---|---:|---:|---:|---:|---:|---:|
| code | 5 | 5 | 1.000 | 1.000 | 1.000 | 1.000 |
| extraction | 6 | 6 | 0.333 | 0.883 | 0.882 | 0.583 |
| factual | 8 | 8 | 0.625 | 0.750 | 0.769 | - |
| formatting | 6 | 6 | 0.667 | 0.871 | 0.881 | 0.917 |
| instruction | 3 | 3 | 1.000 | 1.000 | 1.000 | 1.000 |
| reasoning | 8 | 8 | 0.625 | 0.806 | 0.818 | - |
| summarization | 4 | 4 | 0.250 | 0.841 | 0.855 | 0.750 |

**Operational set** (`runs/ops`, 8 cases built to fail, mock with simulated
faults, 0.3s timeout): 8 cases, 4 scored, 4 errored (50.0%), 8 retries, 192 tokens, $0.000033, 2.51s

| metric | n | mean | p10 | p50 | p90 | min | pass at | pass rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `exact_match` | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.00 | 100.0% |
| `token_f1` | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.50 | 100.0% |
| `tfidf_cosine` | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.55 | 100.0% |
| `rubric` | 0 | - | - | - | - | - | 0.99 | - |

Four of those eight cases ended in an error and were **not scored**: one auth
failure (not retried), one malformed request (not retried), and two that
exhausted their retries. The metric means above are computed over the four
cases that returned an answer, which is why a run with a 50% error rate can
still show a clean 1.000.

**Core vs the same dataset with truncated answers**
(`runs/compare-core-vs-truncated.md`, primary metric `token_f1`, tolerance 0.05):

| metric | n | mean A | mean B | delta | improved | regressed | ties |
|---|---:|---:|---:|---:|---:|---:|---:|
| exact_match | 40 | 0.625 | 0.150 | -0.475 | 1 | 20 | 19 |
| token_f1 | 40 | 0.858 | 0.598 | -0.260 | 3 | 31 | 6 |
| tfidf_cosine | 40 | 0.867 | 0.633 | -0.234 | 3 | 31 | 6 |
| rubric | 24 | 0.833 | 0.625 | -0.208 | 1 | 13 | 10 |

The comparison aligns on `case_id`, so the delta is computed over the 40 cases
both runs scored. It also reports what a mean hides: 31 cases got worse, 3 got
better, and 6 did not move. `--fail-on-regression` turns that into a non-zero
exit, which is the point of the gate.

## How it works

### Two phases: execute, then score

`Runner.execute()` calls the provider once per case and records everything the
call produced: attempts, tokens, cost, latency. `Runner.score()` runs only after
every output exists. That order is not cosmetic: TF-IDF cosine needs the
document frequencies of the whole run, so a corpus metric cannot score case 1
before case 40 has been answered.

### An errored case is never scored

If a call fails, the case ends with `status="error"`, an error kind, and an
empty score set. It is not a zero, not a guess, and not silently dropped:

* `results.json` marks it `scored: false` and lists it in `errored_case_ids`;
* `summary.md` counts it under "errored (not scored)" and prints the final
  error for each one;
* `per_case.csv` gives it an `error` status and a blank score column;
* metric means are computed over scored cases only, and every table shows `n`
  next to the mean so the difference stays visible.

The alternative - scoring a timeout as a wrong answer - quietly turns an
infrastructure problem into a quality regression, which is exactly the mistake
this harness is built to avoid.

### Retries, backoff, timeouts

Retry policy lives in one place: `RETRYABLE_ERROR_KINDS` in
`evalharness/types.py`.

| kind | retried | why |
|---|---|---|
| `rate_limit` | yes | the provider asked you to wait |
| `server_error` | yes | transient by assumption |
| `timeout` | yes | the budget, not the answer, was wrong |
| `network` | yes | connection-level failure |
| `auth` | no | the request will fail identically |
| `bad_request` | no | the payload is wrong, not the network |

Backoff is `base * factor ** (attempt - 1)` with deterministic jitter: the
jitter is drawn from a hash of the run seed, the case id and the attempt, so a
run is reproducible and jitter only ever lengthens the wait. Every retry is
logged with its error kind and sleep length, and every attempt keeps its own
token count and cost, so a paid failure is not invisible.

Timeouts are per attempt, not per case: a case with three attempts gets three
budgets, and the mock enforces the budget the way a socket would - it waits
exactly the timeout, then raises a retryable `timeout`.

### Cost and token accounting

Cost is `(prompt_tokens * in_price + completion_tokens * out_price) / 1e6`,
computed per attempt and summed per case and per run. A failed attempt that
reported usage is billed too, because providers bill it. Prices come from
`evalharness/cost.py`; the mock models there are fictional and so are their
prices. For a real model, pass `--price-in` / `--price-out` or edit the table.

### Metrics

| metric | what it rewards | blind spot |
|---|---|---|
| `exact_match` | the same answer, after case/punctuation/accent normalization | any paraphrase fails |
| `token_f1` | word overlap with the reference | ignores word order |
| `tfidf_cosine` | weighted word overlap, corpus-aware | ignores word order |
| `rubric` | binary checks a reference cannot express (JSON keys, word limits, forbidden terms) | only as good as the checks |

### Thresholds are measured, not asserted

`docs/thresholds.md` is generated by `scripts/calibrate_thresholds.py`. It runs
the dataset once as written and once per degraded condition (truncated,
shuffled, replaced with an off-topic sentence, empty), then prints each
metric's distribution and the pass rate each condition achieves at the chosen
threshold. Two findings from that measurement are worth stating plainly:

* `token_f1` and `tfidf_cosine` are bag-of-words scores, so **reordering an
  answer does not move them at all** (shuffle pass rate equals faithful pass
  rate). Order-sensitive checks belong in a rubric.
* at the chosen thresholds a truncated answer still passes 77.5% of the time on
  token F1 and 70% on TF-IDF cosine. Half an answer shares most of its words
  with the reference, and the numbers say so instead of hiding it.

### Compare: alignment, deltas, flips, gate

`compare` aligns two runs on `case_id` and reports, per metric: the mean delta
over cases scored in both runs, how many cases improved / regressed / held,
which cases flipped their pass verdict, and every case that dropped by more than
`--tolerance`. A case that errored in one run is reported as a status change
(and counts as a regression if it used to be scored), never as a score of zero.
Cases present in only one run are listed and excluded from every delta, so a
dataset edit cannot look like a quality change. `--fail-on-regression` exits 1
when anything regressed, which is what makes it usable in CI.

## The datasets

Everything here is original and fictional: the islands, ports, rivers and
people in the prompts do not exist, and no MMLU, SQuAD, HELM or other public
benchmark content is included or paraphrased.

`data/eval_core.jsonl` - 40 cases across factual, reasoning, extraction,
formatting, summarization, code and instruction-following. 24 of them carry
rubric checks; the rest are scored on text similarity against a reference.

`data/eval_ops.jsonl` - 8 cases that exist to exercise the failure path: a
retry after a rate limit, two retries after server errors, a timeout then a
success, an auth failure, a bad request, and two cases that exhaust their
attempts. These are the cases that prove an error is never scored as a wrong
answer.

`data/mock_responses.json` - one canned answer (or a short sequence of steps)
per case, written by hand. Steps can carry `latency_ms` and `error` to simulate
a slow or failing call.

## Layout

```
evalharness/
  types.py           Case, ChatRequest, Completion, Usage, Attempt, CaseResult
  dataset.py         strict JSONL loading and validation
  runner.py          two-phase execute/score, retries, accounting
  report.py          results.json, summary.md, per_case.csv
  compare.py         case alignment, deltas, flips, regression gate
  calibrate.py       measured distributions and threshold evidence
  thresholds.py      the measured pass thresholds
  cost.py            simulated price table and cost maths
  cli.py             run / compare / calibrate
  providers/         base protocol, mock, OpenAI-compatible urllib client
  metrics/           base, exact_match, token_f1, tfidf_cosine, rubric
data/                40-case core set, 8-case operational set, mock script
docs/thresholds.md   generated threshold evidence
runs/                the runs quoted in this README, artifacts included
tests/               187 tests, standard library unittest only
scripts/             calibrate_thresholds.py
.github/workflows/   CI: tests on 3.10, 3.11 and 3.12, then a real run
```

## Tests

```bash
python3 -m unittest discover -s tests -t .   # 187 tests, about 0.4s
```

The suite pins the behaviour this README claims, not the numbers above:

* metrics, including the bag-of-words blind spot and rubric edge cases;
* the mock's determinism, latency simulation, timeout and failure modes;
* retries, backoff growth and determinism, retry exhaustion, no retry on auth;
* the rule that an errored case is not scored and is excluded from means;
* per-attempt cost and token accounting, including billed failures;
* two-phase ordering, and corpus metrics fitted on scored cases only;
* artifact contents: JSON, CSV and the summary's error section;
* comparison deltas, flips, status changes, unmatched cases and the gate;
* the OpenAI-compatible client against a local stub server (no network);
* the CLI end to end, including exit codes.

CI (`.github/workflows/ci.yml`) runs the suite on Python 3.10, 3.11 and 3.12,
then does a real mock run, compares it against a truncated run, and asserts the
regression gate trips.

## What this harness does not do

* **It does not measure a model.** The mock replays canned answers; latency,
  token counts and prices are simulated inputs. A run here says nothing about
  any real model's quality.
* **It cannot see word order.** Two of the four metrics are bag-of-words
  scores, and the calibration shows they are blind to shuffling.
* **A negative-only rubric passes an empty answer.** A check like
  `not_contains` is satisfied by silence; the calibration caught one such case
  (4.2% of empty answers pass the rubric). Pair such checks with `min_words`.
* **The thresholds are calibrated on this dataset**, not transferred from
  elsewhere, and `docs/thresholds.md` says so.
* **No concurrency.** Cases run one at a time; a large real dataset would want
  a worker pool, which is a deliberate omission rather than an oversight.
* **One sample per case.** There is no self-consistency, no temperature sweep
  and no pass@k: a case is one call, plus retries.

## License

MIT. See `LICENSE`.
