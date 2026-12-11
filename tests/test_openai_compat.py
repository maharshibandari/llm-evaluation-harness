"""The OpenAI-compatible client, exercised against a local stub server.

No network access: a ``http.server`` thread answers on 127.0.0.1 and the tests
assert on what the client sent and how it mapped the response.
"""

from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from evalharness.providers.openai_compat import (
    OpenAICompatibleProvider,
    classify_status,
    parse_completion,
)
from evalharness.types import ChatRequest, Message, ProviderError

CHAT_BODY = {
    "id": "chatcmpl-test",
    "model": "stub-model",
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "The Kestrel River."},
            "finish_reason": "stop",
        }
    ],
    "usage": {"prompt_tokens": 21, "completion_tokens": 5, "total_tokens": 26},
}


class StubHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        self.server.requests.append(
            {
                "path": self.path,
                "headers": dict(self.headers),
                "body": json.loads(raw) if raw else None,
            }
        )
        status, payload = self.server.response
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        return


class StubServerTestCase(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
        self.server.response = (200, CHAT_BODY)
        self.server.requests = []
        self.thread = threading.Thread(
            target=lambda: self.server.serve_forever(poll_interval=0.02), daemon=True
        )
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base_url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def provider(self, **kwargs) -> OpenAICompatibleProvider:
        return OpenAICompatibleProvider(
            base_url=self.base_url, model="stub-model", api_key="sk-test", **kwargs
        )

    def request(self) -> ChatRequest:
        return ChatRequest(
            case_id="c1",
            model="ignored-by-provider",
            messages=(Message("system", "be brief"), Message("user", "Which river?")),
        )


class SuccessTests(StubServerTestCase):
    def test_parses_content_usage_and_model(self):
        completion = self.provider().complete(self.request())
        self.assertEqual(completion.text, "The Kestrel River.")
        self.assertEqual(completion.usage.prompt_tokens, 21)
        self.assertEqual(completion.usage.completion_tokens, 5)
        self.assertEqual(completion.model, "stub-model")
        self.assertEqual(completion.finish_reason, "stop")

    def test_sends_the_expected_request(self):
        self.provider().complete(self.request())
        sent = self.server.requests[0]
        self.assertEqual(sent["path"], "/v1/chat/completions")
        self.assertEqual(sent["headers"]["Authorization"], "Bearer sk-test")
        self.assertEqual(sent["body"]["model"], "stub-model")
        self.assertEqual([m["role"] for m in sent["body"]["messages"]], ["system", "user"])

    def test_base_url_trailing_slash_is_normalised(self):
        provider = OpenAICompatibleProvider(
            base_url=self.base_url + "/", model="stub-model", api_key="sk-test"
        )
        provider.complete(self.request())
        self.assertEqual(self.server.requests[0]["path"], "/v1/chat/completions")

    def test_no_api_key_sends_no_authorization_header(self):
        provider = OpenAICompatibleProvider(base_url=self.base_url, model="stub-model")
        provider.complete(self.request())
        self.assertNotIn("Authorization", self.server.requests[0]["headers"])

    def test_timeout_argument_is_accepted(self):
        completion = self.provider().complete(self.request(), timeout_s=5.0)
        self.assertEqual(completion.text, "The Kestrel River.")

    def test_describe_does_not_leak_the_key(self):
        info = self.provider().describe()
        self.assertTrue(info["authenticated"])
        self.assertNotIn("sk-test", json.dumps(info))


class ErrorMappingTests(StubServerTestCase):
    def respond(self, status: int, payload) -> ProviderError:
        self.server.response = (status, payload)
        with self.assertRaises(ProviderError) as caught:
            self.provider().complete(self.request())
        return caught.exception

    def test_rate_limit_is_retryable(self):
        error = self.respond(429, {"error": {"message": "slow down"}})
        self.assertEqual(error.kind, "rate_limit")
        self.assertTrue(error.retryable)
        self.assertEqual(error.status, 429)

    def test_auth_failure_is_not_retryable(self):
        error = self.respond(401, {"error": {"message": "bad key"}})
        self.assertEqual(error.kind, "auth")
        self.assertFalse(error.retryable)

    def test_server_error_is_retryable(self):
        error = self.respond(503, {"error": {"message": "overloaded"}})
        self.assertEqual(error.kind, "server_error")
        self.assertTrue(error.retryable)

    def test_bad_request_is_not_retryable(self):
        error = self.respond(400, {"error": {"message": "unknown field"}})
        self.assertEqual(error.kind, "bad_request")
        self.assertFalse(error.retryable)

    def test_error_message_keeps_the_body_detail(self):
        error = self.respond(400, {"error": {"message": "unknown field 'seed'"}})
        self.assertIn("unknown field", str(error))

    def test_classify_status(self):
        self.assertEqual(classify_status(429), "rate_limit")
        self.assertEqual(classify_status(408), "timeout")
        self.assertEqual(classify_status(403), "auth")
        self.assertEqual(classify_status(502), "server_error")
        self.assertEqual(classify_status(418), "bad_request")


class ParseTests(unittest.TestCase):
    def test_parse_completion_reads_usage(self):
        completion = parse_completion(json.dumps(CHAT_BODY), model="fallback")
        self.assertEqual(completion.usage.total_tokens, 26)
        self.assertEqual(completion.model, "stub-model")

    def test_missing_usage_is_zero_not_an_error(self):
        body = dict(CHAT_BODY)
        body.pop("usage")
        completion = parse_completion(json.dumps(body), model="m")
        self.assertEqual(completion.usage.total_tokens, 0)

    def test_invalid_json_is_a_server_error(self):
        with self.assertRaises(ProviderError) as caught:
            parse_completion("not json", model="m")
        self.assertEqual(caught.exception.kind, "server_error")

    def test_missing_choices_is_a_server_error(self):
        with self.assertRaises(ProviderError) as caught:
            parse_completion(json.dumps({"model": "m"}), model="m")
        self.assertEqual(caught.exception.kind, "server_error")

    def test_null_content_is_a_server_error(self):
        body = {"choices": [{"message": {"content": None}}]}
        with self.assertRaises(ProviderError) as caught:
            parse_completion(json.dumps(body), model="m")
        self.assertEqual(caught.exception.kind, "server_error")

    def test_legacy_completion_text_is_accepted(self):
        body = {"choices": [{"text": "legacy answer"}]}
        self.assertEqual(parse_completion(json.dumps(body), model="m").text, "legacy answer")

    def test_model_falls_back_to_the_configured_name(self):
        body = dict(CHAT_BODY)
        body.pop("model")
        self.assertEqual(
            parse_completion(json.dumps(body), model="configured").model, "configured"
        )


class ConstructionTests(unittest.TestCase):
    def test_base_url_is_required(self):
        with self.assertRaises(ValueError):
            OpenAICompatibleProvider(base_url="", model="m")

    def test_endpoint_property(self):
        provider = OpenAICompatibleProvider(base_url="http://host/v1", model="m")
        self.assertEqual(provider.endpoint, "http://host/v1/chat/completions")

    def test_connection_failure_is_retryable(self):
        provider = OpenAICompatibleProvider(base_url="http://127.0.0.1:9/v1", model="m")
        request = ChatRequest(case_id="c1", model="m", messages=(Message("user", "hi"),))
        with self.assertRaises(ProviderError) as caught:
            provider.complete(request, timeout_s=0.5)
        self.assertIn(caught.exception.kind, ("network", "timeout"))
        self.assertTrue(caught.exception.retryable)


if __name__ == "__main__":
    unittest.main()
