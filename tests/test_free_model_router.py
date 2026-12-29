import json
import unittest
from unittest.mock import patch

from engine.free_model_router import FreeModelError, FreeModelRouter, _decode_response


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return self.data[:size]


class FreeModelRouterTests(unittest.TestCase):
    def test_groq_free_route_and_tool_call(self):
        payload = {
            "choices": [{"message": {"tool_calls": [{
                "function": {"name": "research.search", "arguments": "{\"query\":\"topic\"}"}
            }]}}]
        }
        seen = {}

        def opener(request, timeout):
            seen["url"] = request.full_url
            seen["body"] = json.loads(request.data)
            seen["auth"] = request.get_header("Authorization")
            return FakeResponse(json.dumps(payload).encode())

        router = FreeModelRouter({"GROQ_API_KEY": "test-key"}, opener=opener)
        result = router([{"role": "user", "content": "Research"}],
                        [{"name": "research.search", "description": "Search"}])
        self.assertEqual(result["type"], "tool_call")
        self.assertEqual(result["name"], "research.search")
        self.assertEqual(seen["auth"], "Bearer test-key")
        self.assertEqual(seen["body"]["model"], "openai/gpt-oss-120b")
        self.assertEqual(seen["body"]["tools"][0]["function"]["name"], "research.search")

    def test_openrouter_rejects_non_free_model(self):
        router = FreeModelRouter({
            "OPENROUTER_API_KEY": "test-key",
            "CS_OPENROUTER_MODEL": "provider/model",
        })
        with self.assertRaises(FreeModelError):
            router.configured_routes()

    def test_groq_rejects_unknown_or_paid_model(self):
        router = FreeModelRouter({
            "GROQ_API_KEY": "test-key",
            "CS_GROQ_MODEL": "some/paid-model",
        })
        with self.assertRaises(FreeModelError):
            router.configured_routes()

    def test_no_keys_is_explicit_not_paid_fallback(self):
        router = FreeModelRouter({})
        with self.assertRaisesRegex(FreeModelError, "Belum ada provider gratis"):
            router([], [])

    def test_transient_failure_falls_back_only_to_configured_free_provider(self):
        payload = {"choices": [{"message": {"content": "OK"}}]}
        calls = []

        def opener(request, timeout):
            calls.append(request.full_url)
            if len(calls) == 1:
                import urllib.error
                raise urllib.error.HTTPError(request.full_url, 429, "limit", {}, None)
            return FakeResponse(json.dumps(payload).encode())

        router = FreeModelRouter({
            "GROQ_API_KEY": "groq",
            "GEMINI_API_KEY": "gemini",
        }, opener=opener)
        result = router([], [])
        self.assertEqual(result, {"type": "final", "content": "OK"})
        self.assertEqual(len(calls), 2)
        self.assertIn("generativelanguage.googleapis.com", calls[1])
        self.assertEqual(router.last_provider, "gemini")

    def test_decode_rejects_non_object_tool_arguments(self):
        payload = {"choices": [{"message": {"tool_calls": [{
            "function": {"name": "x", "arguments": "[]"}
        }]}}]}
        with self.assertRaises(FreeModelError):
            _decode_response(json.dumps(payload).encode())


if __name__ == "__main__":
    unittest.main()
