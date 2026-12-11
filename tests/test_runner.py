"""Runner behaviour: retries, backoff, timeouts, accounting, and the rule that
an errored case is never scored."""

from __future__ import annotations

import unittest

from evalharness.metrics import Metric
from evalharness.runner import RunConfig, Runner
from evalharness.types import Case, Completion, ProviderError, Usage


class ScriptedProvider:
    """A provider that replays a fixed outcome list per case.

    Outcomes are either ``Completion`` objects or ``ProviderError`` instances.
    """

    name = "scripted"
    model = "mock-gpt-small"

    def __init__(self, outcomes: dict[str, list[object]], events: list | None = None):
        self.outcomes = outcomes
        self.calls: list[tuple[str, int]] = []
        self.events = events if events is not None else []

    def complete(self, request, timeout_s=None):
        index = sum(1 for case_id, _ in self.calls if case_id == request.case_id)
        self.calls.append((request.case_id, index + 1))
        self.events.append(("provider", request.case_id))
        queue = self.outcomes[request.case_id]
        outcome = queue[min(index, len(queue) - 1)]
        if isinstance(outcome, ProviderError):
            raise outcome
        return outcome

    def describe(self):
        return {"provider": self.name, "model": self.model}


class SpyMetric(Metric):
    name = "spy"
    requires_corpus = True

    def __init__(self, value: float = 1.0, events: list | None = None):
        self.value = value
        self.fit_calls: list[tuple[list[str], list[str]]] = []
        self.score_calls: list[str] = []
        self.events = events if events is not None else []

    def fit(self, cases, outputs):
        self.fit_calls.append(([case.id for case in cases], list(outputs)))
        self.events.append(("fit", len(cases)))

    def score(self, case, output):
        self.score_calls.append(case.id)
        self.events.append(("score", case.id))
        return self.value


def completion(text: str, prompt_tokens: int = 100, completion_tokens: int = 10) -> Completion:
    return Completion(
        text=text,
        usage=Usage(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens),
        model="mock-gpt-small",
        latency_ms=5.0,
    )


def make_cases(count: int = 1) -> list[Case]:
    return [
        Case(id=f"c{index}", category="test", prompt=f"prompt {index}", reference="answer")
        for index in range(1, count + 1)
    ]


class RunnerTestCase(unittest.TestCase):
    def config(self, **overrides) -> RunConfig:
        base = dict(
            dataset="<test>",
            provider="mock",
            model="mock-gpt-small",
            metrics=("exact_match",),
            max_attempts=3,
            timeout_s=1.0,
            backoff_base_s=0.5,
            backoff_factor=2.0,
            jitter=0.0,
            mock_script="<test>",
        )
        base.update(overrides)
        return RunConfig(**base)

    def runner(self, cases, provider, metrics, config=None, sleeps=None):
        sleeps = sleeps if sleeps is not None else []
        runner = Runner(
            cases,
            provider,
            config or self.config(),
            metrics=metrics,
            sleep=sleeps.append,
        )
        return runner, sleeps


class RetryTests(RunnerTestCase):
    def test_retries_a_retryable_failure_then_succeeds(self):
        provider = ScriptedProvider(
            {"c1": [ProviderError("429 slow down", kind="rate_limit"), completion("answer")]}
        )
        runner, sleeps = self.runner(make_cases(1), provider, [SpyMetric()])
        result = runner.run()
        case = result.cases[0]
        self.assertEqual(case.status, "ok")
        self.assertEqual(len(case.attempts), 2)
        self.assertFalse(case.attempts[0].ok)
        self.assertEqual(case.attempts[0].error_kind, "rate_limit")
        self.assertTrue(case.attempts[1].ok)
        self.assertEqual(case.retries, 1)
        self.assertEqual(len(sleeps), 1)

    def test_backoff_grows_exponentially(self):
        provider = ScriptedProvider(
            {
                "c1": [
                    ProviderError("e1", kind="server_error"),
                    ProviderError("e2", kind="server_error"),
                    completion("answer"),
                ]
            }
        )
        runner, sleeps = self.runner(make_cases(1), provider, [SpyMetric()], self.config(backoff_base_s=0.5))
        result = runner.run()
        self.assertEqual(sleeps, [0.5, 1.0])
        self.assertEqual([a.backoff_s for a in result.cases[0].attempts], [0.5, 1.0, 0.0])

    def test_jitter_only_lengthens_the_wait(self):
        provider = ScriptedProvider(
            {"c1": [ProviderError("e1", kind="rate_limit"), completion("answer")]}
        )
        runner, sleeps = self.runner(
            make_cases(1), provider, [SpyMetric()], self.config(backoff_base_s=1.0, jitter=0.5)
        )
        runner.run()
        self.assertGreaterEqual(sleeps[0], 1.0)
        self.assertLessEqual(sleeps[0], 1.5)

    def test_backoff_is_deterministic_for_the_same_seed(self):
        def run_once():
            provider = ScriptedProvider(
                {"c1": [ProviderError("e", kind="rate_limit"), completion("answer")]}
            )
            runner, sleeps = self.runner(
                make_cases(1), provider, [SpyMetric()], self.config(jitter=0.4, seed=11)
            )
            runner.run()
            return sleeps

        self.assertEqual(run_once(), run_once())

    def test_non_retryable_failure_is_not_retried(self):
        provider = ScriptedProvider(
            {"c1": [ProviderError("401 bad key", kind="auth"), completion("never")]}
        )
        runner, sleeps = self.runner(make_cases(1), provider, [SpyMetric()])
        result = runner.run()
        self.assertEqual(result.cases[0].status, "error")
        self.assertEqual(len(result.cases[0].attempts), 1)
        self.assertEqual(sleeps, [])

    def test_retries_stop_at_max_attempts(self):
        provider = ScriptedProvider({"c1": [ProviderError("still down", kind="server_error")]})
        runner, sleeps = self.runner(make_cases(1), provider, [SpyMetric()], self.config(max_attempts=3))
        result = runner.run()
        case = result.cases[0]
        self.assertEqual(case.status, "error")
        self.assertEqual(len(case.attempts), 3)
        self.assertEqual(len(sleeps), 2)  # no sleep after the last attempt

    def test_max_attempts_one_disables_retrying(self):
        provider = ScriptedProvider(
            {"c1": [ProviderError("e", kind="rate_limit"), completion("answer")]}
        )
        runner, _ = self.runner(make_cases(1), provider, [SpyMetric()], self.config(max_attempts=1))
        result = runner.run()
        self.assertEqual(result.cases[0].status, "error")
        self.assertEqual(len(provider.calls), 1)

    def test_retry_log_records_each_retry(self):
        provider = ScriptedProvider(
            {"c1": [ProviderError("e", kind="rate_limit"), completion("answer")]}
        )
        runner, _ = self.runner(make_cases(1), provider, [SpyMetric()])
        result = runner.run()
        self.assertEqual(len(result.retry_log), 1)
        self.assertEqual(result.retry_log[0]["case_id"], "c1")
        self.assertEqual(result.retry_log[0]["error_kind"], "rate_limit")

    def test_timeout_budget_is_passed_to_the_provider(self):
        seen: list[float | None] = []

        class RecordingProvider(ScriptedProvider):
            def complete(self, request, timeout_s=None):
                seen.append(timeout_s)
                return super().complete(request, timeout_s=timeout_s)

        provider = RecordingProvider({"c1": [completion("answer")]})
        runner, _ = self.runner(make_cases(1), provider, [SpyMetric()], self.config(timeout_s=2.5))
        runner.run()
        self.assertEqual(seen, [2.5])


class ErrorAccountingTests(RunnerTestCase):
    def test_errored_case_is_not_scored(self):
        provider = ScriptedProvider({"c1": [ProviderError("401", kind="auth")]})
        metric = SpyMetric(value=0.0)
        runner, _ = self.runner(make_cases(1), provider, [metric])
        result = runner.run()
        case = result.cases[0]
        self.assertEqual(case.status, "error")
        self.assertFalse(case.is_scored)
        self.assertEqual(case.scores, {"spy": None})
        self.assertEqual(metric.score_calls, [])

    def test_errored_case_is_excluded_from_metric_means(self):
        provider = ScriptedProvider(
            {
                "c1": [completion("answer")],
                "c2": [completion("answer")],
                "c3": [ProviderError("bad request", kind="bad_request")],
            }
        )
        runner, _ = self.runner(make_cases(3), provider, [SpyMetric(value=0.5)])
        result = runner.run()
        summary = result.metric_summaries()[0]
        self.assertEqual(summary["n"], 2)
        self.assertAlmostEqual(summary["mean"], 0.5)
        totals = result.totals()
        self.assertEqual(totals["cases"], 3)
        self.assertEqual(totals["scored"], 2)
        self.assertEqual(totals["errored"], 1)
        self.assertAlmostEqual(totals["error_rate"], 1 / 3)
        self.assertEqual(totals["errors_by_kind"], {"bad_request": 1})

    def test_error_message_and_kind_are_kept(self):
        provider = ScriptedProvider({"c1": [ProviderError("401 invalid api key", kind="auth")]})
        runner, _ = self.runner(make_cases(1), provider, [SpyMetric()])
        result = runner.run()
        self.assertEqual(result.cases[0].error_kind, "auth")
        self.assertIn("invalid api key", result.cases[0].error_message)

    def test_metric_that_does_not_apply_is_reported_with_smaller_n(self):
        class SometimesMetric(Metric):
            name = "sometimes"

            def score(self, case, output):
                return None if case.id == "c2" else 1.0

        provider = ScriptedProvider({"c1": [completion("a")], "c2": [completion("b")]})
        runner, _ = self.runner(make_cases(2), provider, [SometimesMetric()])
        result = runner.run()
        summary = result.metric_summaries()[0]
        self.assertEqual(summary["n"], 1)
        self.assertEqual(result.cases[1].scores["sometimes"], None)


class AccountingTests(RunnerTestCase):
    def test_tokens_and_cost_add_up_across_attempts(self):
        provider = ScriptedProvider(
            {
                "c1": [
                    ProviderError(
                        "partial",
                        kind="server_error",
                        usage=Usage(prompt_tokens=50, completion_tokens=0),
                    ),
                    completion("answer", prompt_tokens=100, completion_tokens=10),
                ]
            }
        )
        config = self.config(price_in=1.0, price_out=2.0)  # USD per 1M tokens
        runner, _ = self.runner(make_cases(1), provider, [SpyMetric()], config)
        result = runner.run()
        case = result.cases[0]
        self.assertEqual(case.usage.prompt_tokens, 150)
        self.assertEqual(case.usage.completion_tokens, 10)
        expected = (150 * 1.0 + 10 * 2.0) / 1_000_000
        self.assertAlmostEqual(case.cost_usd, expected)

    def test_failed_attempt_cost_is_recorded_per_attempt(self):
        provider = ScriptedProvider(
            {
                "c1": [
                    ProviderError("e", kind="server_error", usage=Usage(1000, 0)),
                    completion("answer", prompt_tokens=1000, completion_tokens=0),
                ]
            }
        )
        runner, _ = self.runner(make_cases(1), provider, [SpyMetric()])
        result = runner.run()
        costs = [attempt.cost_usd for attempt in result.cases[0].attempts]
        self.assertGreater(costs[0], 0)
        self.assertAlmostEqual(costs[0], costs[1])

    def test_totals_include_every_case(self):
        provider = ScriptedProvider(
            {"c1": [completion("a", 100, 10)], "c2": [completion("b", 200, 20)]}
        )
        runner, _ = self.runner(make_cases(2), provider, [SpyMetric()])
        totals = runner.run().totals()
        self.assertEqual(totals["prompt_tokens"], 300)
        self.assertEqual(totals["completion_tokens"], 30)
        self.assertEqual(totals["total_tokens"], 330)
        self.assertEqual(totals["attempts"], 2)
        self.assertEqual(totals["retries"], 0)

    def test_unknown_model_is_rejected_before_any_call(self):
        provider = ScriptedProvider({"c1": [completion("a")]})
        with self.assertRaises(KeyError):
            Runner(make_cases(1), provider, self.config(model="unlisted-model"))

    def test_cli_price_override_is_used(self):
        provider = ScriptedProvider({"c1": [completion("a", 1_000_000, 0)]})
        runner, _ = self.runner(
            make_cases(1), provider, [SpyMetric()], self.config(price_in=3.0, price_out=0.0)
        )
        self.assertAlmostEqual(runner.run().cases[0].cost_usd, 3.0)


class TwoPhaseTests(RunnerTestCase):
    def test_every_provider_call_happens_before_any_scoring(self):
        events: list = []
        provider = ScriptedProvider(
            {"c1": [completion("a")], "c2": [completion("b")]}, events=events
        )
        metric = SpyMetric(events=events)
        runner, _ = self.runner(make_cases(2), provider, [metric])
        runner.run()
        kinds = [kind for kind, _ in events]
        self.assertEqual(kinds, ["provider", "provider", "fit", "score", "score"])

    def test_corpus_metric_is_fitted_on_scored_cases_only(self):
        provider = ScriptedProvider(
            {
                "c1": [completion("a")],
                "c2": [ProviderError("no", kind="auth")],
                "c3": [completion("c")],
            }
        )
        metric = SpyMetric()
        runner, _ = self.runner(make_cases(3), provider, [metric])
        runner.run()
        self.assertEqual(len(metric.fit_calls), 1)
        case_ids, outputs = metric.fit_calls[0]
        self.assertEqual(case_ids, ["c1", "c3"])
        self.assertEqual(outputs, ["a", "c"])

    def test_per_case_metric_is_not_fitted(self):
        class PerCase(Metric):
            name = "percase"

            def fit(self, cases, outputs):  # pragma: no cover - must not be called
                raise AssertionError("fit should not be called")

            def score(self, case, output):
                return 1.0

        provider = ScriptedProvider({"c1": [completion("a")]})
        runner, _ = self.runner(make_cases(1), provider, [PerCase()])
        self.assertEqual(runner.run().cases[0].scores["percase"], 1.0)

    def test_rubric_detail_is_kept_on_the_case(self):
        from evalharness.metrics import Rubric
        from evalharness.types import RubricCheck

        case = Case(
            id="c1",
            category="test",
            prompt="p",
            reference="r",
            rubric=(RubricCheck("max_words", {"limit": 1}, "short"),),
        )
        provider = ScriptedProvider({"c1": [completion("two words")]})
        runner, _ = self.runner([case], provider, [Rubric()])
        result = runner.run()
        detail = result.cases[0].rubric_detail
        self.assertEqual(len(detail), 1)
        self.assertFalse(detail[0]["passed"])
        self.assertEqual(result.cases[0].scores["rubric"], 0.0)


class CallbackAndResultTests(RunnerTestCase):
    def test_on_case_callback_fires_once_per_case(self):
        provider = ScriptedProvider({"c1": [completion("a")], "c2": [completion("b")]})
        seen: list[str] = []
        runner = Runner(
            make_cases(2),
            provider,
            self.config(),
            metrics=[SpyMetric()],
            sleep=lambda seconds: None,
            on_case=lambda case: seen.append(case.case_id),
        )
        runner.run()
        self.assertEqual(seen, ["c1", "c2"])

    def test_result_records_config_and_notes(self):
        provider = ScriptedProvider({"c1": [completion("a")]})
        runner, _ = self.runner(make_cases(1), provider, [SpyMetric()])
        payload = runner.run().to_dict()
        self.assertEqual(payload["config"]["max_attempts"], 3)
        self.assertTrue(any("mock" in note for note in payload["notes"]))
        self.assertEqual(payload["dataset"]["cases"], 1)
        self.assertIn("totals", payload)
        self.assertIn("thresholds", payload)
        self.assertEqual(payload["errored_case_ids"], [])

    def test_category_summaries_group_cases(self):
        cases = [
            Case(id="a", category="x", prompt="p", reference="r"),
            Case(id="b", category="x", prompt="p", reference="r"),
            Case(id="c", category="y", prompt="p", reference="r"),
        ]
        provider = ScriptedProvider(
            {"a": [completion("1")], "b": [completion("2")], "c": [completion("3")]}
        )
        runner, _ = self.runner(cases, provider, [SpyMetric(value=0.25)])
        rows = runner.run().category_summaries()
        self.assertEqual([row["category"] for row in rows], ["x", "y"])
        self.assertEqual(rows[0]["cases"], 2)
        self.assertAlmostEqual(rows[0]["spy"], 0.25)

    def test_config_validation(self):
        with self.assertRaises(ValueError):
            RunConfig(max_attempts=0).validate()
        with self.assertRaises(ValueError):
            RunConfig(timeout_s=0).validate()
        with self.assertRaises(ValueError):
            RunConfig(jitter=1.5).validate()
        with self.assertRaises(ValueError):
            RunConfig(provider="telepathy").validate()
        with self.assertRaises(ValueError):
            RunConfig(provider="mock", mock_script="").validate()
