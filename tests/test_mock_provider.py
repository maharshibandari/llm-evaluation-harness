"""The mock provider: canned answers, simulated latency, simulated failures."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from evalharness.providers.mock import (
    MockProvider,
    MockScriptError,
    load_mock_script,
    script_from_answers,
)
from evalharness.types import ChatRequest, Case, ProviderError


def request_for(case_id: str = "c1", model: str = "mock-gpt-small") -> ChatRequest:
    case = Case(id=case_id, category="test", prompt="Which river?", reference="The Kestrel River.")
    return ChatRequest.for_case(case, model)


def script(**cases):
    return {"meta": {"latency_ms_range": [10, 20]}, "cases": cases}


class AnswerReplayTests(unittest.TestCase):
    def test_returns_the_canned_answer(self):
        provider = MockProvider(script(c1=[{"text": "The Kestrel River."}]), sleep=lambda s: None)
        completion = provider.complete(request_for())
        self.assertEqual(completion.text, "The Kestrel River.")
        self.assertEqual(completion.model, "mock-gpt-small")
        self.assertEqual(completion.finish_reason, "stop")

    def test_usage_is_estimated_and_non_zero(self):
        provider = MockProvider(script(c1=[{"text": "The Kestrel River."}]), sleep=lambda s: None)
        completion = provider.complete(request_for())
        self.assertGreater(completion.usage.prompt_tokens, 0)
        self.assertGreater(completion.usage.completion_tokens, 0)

    def test_explicit_usage_is_honoured(self):
        step = {"text": "Nine.", "usage": {"prompt_tokens": 11, "completion_tokens": 2}}
        provider = MockProvider(script(c1=[step]), sleep=lambda s: None)
        completion = provider.complete(request_for())
        self.assertEqual(completion.usage.prompt_tokens, 11)
        self.assertEqual(completion.usage.completion_tokens, 2)

    def test_steps_advance_per_attempt_and_last_step_repeats(self):
        provider = MockProvider(
            script(c1=[{"text": "first"}, {"text": "second"}]),
            sleep=lambda s: None,
        )
        self.assertEqual(provider.complete(request_for()).text, "first")
        self.assertEqual(provider.complete(request_for()).text, "second")
        self.assertEqual(provider.complete(request_for()).text, "second")

    def test_attempts_are_tracked_per_case(self):
        provider = MockProvider(
            script(c1=[{"text": "a"}], c2=[{"text": "b"}]),
            sleep=lambda s: None,
        )
        provider.complete(request_for("c1"))
        provider.complete(request_for("c1"))
        provider.complete(request_for("c2"))
        attempts = [call["attempt"] for call in provider.calls]
        self.assertEqual(attempts, [1, 2, 1])

    def test_unknown_case_is_a_non_retryable_bad_request(self):
        provider = MockProvider(script(c1=[{"text": "a"}]), sleep=lambda s: None)
        with self.assertRaises(ProviderError) as caught:
            provider.complete(request_for("missing"))
        self.assertEqual(caught.exception.kind, "bad_request")
        self.assertFalse(caught.exception.retryable)

    def test_describe_marks_the_provider_as_simulated(self):
        provider = MockProvider(script(c1=[{"text": "a"}]), sleep=lambda s: None)
        info = provider.describe()
        self.assertTrue(info["simulated"])
        self.assertEqual(info["provider"], "mock")
        self.assertEqual(info["cases_in_script"], 1)


class LatencyTests(unittest.TestCase):
    def test_latency_is_deterministic_per_case_and_attempt(self):
        provider = MockProvider(script(c1=[{"text": "a"}]), sleep=lambda s: None, seed=3)
        first = provider.complete(request_for()).latency_ms
        other = MockProvider(script(c1=[{"text": "a"}]), sleep=lambda s: None, seed=3)
        self.assertEqual(first, other.complete(request_for()).latency_ms)

    def test_latency_stays_inside_the_configured_range(self):
        provider = MockProvider(script(c1=[{"text": "a"}]), sleep=lambda s: None)
        for _ in range(5):
            latency = provider.complete(request_for()).latency_ms
            self.assertGreaterEqual(latency, 10)
            self.assertLessEqual(latency, 20)

    def test_explicit_latency_wins(self):
        provider = MockProvider(script(c1=[{"text": "a", "latency_ms": 250}]), sleep=lambda s: None)
        self.assertEqual(provider.complete(request_for()).latency_ms, 250)

    def test_timeout_raises_before_the_answer_arrives(self):
        slept: list[float] = []
        provider = MockProvider(
            script(c1=[{"text": "a", "latency_ms": 500}]),
            sleep=slept.append,
        )
        with self.assertRaises(ProviderError) as caught:
            provider.complete(request_for(), timeout_s=0.2)
        self.assertEqual(caught.exception.kind, "timeout")
        self.assertTrue(caught.exception.retryable)
        # The client waited exactly the timeout, not the full simulated latency.
        self.assertEqual(slept, [0.2])

    def test_timeout_does_not_consume_the_answer(self):
        provider = MockProvider(
            script(c1=[{"text": "a", "latency_ms": 500}, {"text": "b"}]),
            sleep=lambda s: None,
        )
        with self.assertRaises(ProviderError):
            provider.complete(request_for(), timeout_s=0.2)
        self.assertEqual(provider.complete(request_for(), timeout_s=5).text, "b")

    def test_slow_answer_within_budget_succeeds(self):
        provider = MockProvider(script(c1=[{"text": "a", "latency_ms": 100}]), sleep=lambda s: None)
        completion = provider.complete(request_for(), timeout_s=1.0)
        self.assertEqual(completion.text, "a")

    def test_time_scale_can_skip_real_sleeping(self):
        slept: list[float] = []
        provider = MockProvider(
            script(c1=[{"text": "a", "latency_ms": 400}]),
            sleep=slept.append,
            time_scale=0.0,
        )
        provider.complete(request_for())
        self.assertEqual(slept, [])


class FailureSimulationTests(unittest.TestCase):
    def test_retryable_kinds(self):
        for kind in ("rate_limit", "server_error", "timeout", "network"):
            provider = MockProvider(script(c1=[{"error": kind}]), sleep=lambda s: None)
            with self.assertRaises(ProviderError) as caught:
                provider.complete(request_for())
            self.assertEqual(caught.exception.kind, kind)
            self.assertTrue(caught.exception.retryable, kind)

    def test_non_retryable_kinds(self):
        for kind in ("auth", "bad_request"):
            provider = MockProvider(script(c1=[{"error": kind}]), sleep=lambda s: None)
            with self.assertRaises(ProviderError) as caught:
                provider.complete(request_for())
            self.assertFalse(caught.exception.retryable, kind)

    def test_error_then_success(self):
        provider = MockProvider(
            script(c1=[{"error": "rate_limit"}, {"text": "recovered"}]),
            sleep=lambda s: None,
        )
        with self.assertRaises(ProviderError):
            provider.complete(request_for())
        self.assertEqual(provider.complete(request_for()).text, "recovered")

    def test_failed_call_bills_nothing_by_default(self):
        provider = MockProvider(script(c1=[{"error": "server_error"}]), sleep=lambda s: None)
        with self.assertRaises(ProviderError) as caught:
            provider.complete(request_for())
        self.assertEqual(caught.exception.usage.total_tokens, 0)

    def test_failed_call_can_report_partial_usage(self):
        step = {
            "error": "server_error",
            "bill_failed": True,
            "usage": {"prompt_tokens": 40, "completion_tokens": 0},
        }
        provider = MockProvider(script(c1=[step]), sleep=lambda s: None)
        with self.assertRaises(ProviderError) as caught:
            provider.complete(request_for())
        self.assertEqual(caught.exception.usage.prompt_tokens, 40)


class VariantTests(unittest.TestCase):
    def render(self, variant: str, text: str) -> str:
        provider = MockProvider(script(c1=[{"text": text}]), variant=variant, sleep=lambda s: None)
        return provider.complete(request_for()).text

    def test_faithful_returns_the_answer_untouched(self):
        self.assertEqual(self.render("faithful", "one two three four"), "one two three four")

    def test_truncate_keeps_half(self):
        self.assertEqual(self.render("truncate", "one two three four"), "one two")

    def test_shuffle_keeps_every_word(self):
        shuffled = self.render("shuffle", "one two three four")
        self.assertEqual(sorted(shuffled.split()), ["four", "one", "three", "two"])

    def test_noise_replaces_the_answer(self):
        self.assertNotIn("kestrel", self.render("noise", "The Kestrel River.").lower())

    def test_empty_returns_nothing(self):
        self.assertEqual(self.render("empty", "The Kestrel River."), "")

    def test_unknown_variant_is_rejected(self):
        with self.assertRaises(ValueError):
            MockProvider(script(c1=[{"text": "a"}]), variant="creative")


class ScriptLoadingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def write(self, payload) -> Path:
        path = self.dir / "script.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_loads_a_valid_script(self):
        path = self.write({"cases": {"c1": [{"text": "a"}]}})
        script = load_mock_script(path)
        self.assertIn("c1", script["cases"])
        self.assertEqual(script["meta"], {})

    def test_missing_file(self):
        with self.assertRaises(MockScriptError):
            load_mock_script(self.dir / "nope.json")

    def test_missing_cases_mapping(self):
        path = self.write({"nothing": []})
        with self.assertRaises(MockScriptError):
            load_mock_script(path)

    def test_case_without_steps(self):
        path = self.write({"cases": {"c1": []}})
        with self.assertRaises(MockScriptError):
            load_mock_script(path)

    def test_step_without_text_or_error(self):
        path = self.write({"cases": {"c1": [{"latency_ms": 5}]}})
        with self.assertRaises(MockScriptError):
            load_mock_script(path)

    def test_unknown_error_kind(self):
        path = self.write({"cases": {"c1": [{"error": "meteor"}]}})
        with self.assertRaises(MockScriptError):
            load_mock_script(path)

    def test_script_from_answers_helper(self):
        built = script_from_answers({"c1": ["a", {"text": "b"}]})
        self.assertEqual(built["cases"]["c1"], [{"text": "a"}, {"text": "b"}])
        MockProvider(built, sleep=lambda s: None).complete(request_for())


if __name__ == "__main__":
    unittest.main()
