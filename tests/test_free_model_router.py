import json
import unittest
import urllib.error

from engine.free_model_router import (
    FreeModelError,
    FreeModelRouter,
    GEMINI_FREE_CONFIRM_ENV,
    _decode_response,
)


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
    def test_openrouter_free_router_is_default_and_supports_tool_calls(self):
        payload = {"choices": [{"message": {"tool_calls": [{
            "function": {
                "name": "research.search",
                "arguments": "{\"query\":\"topic\"}",
            }
        }]}}]}
        seen = {}

        def opener(request, timeout):
            seen["url"] = request.full_url
            seen["body"] = json.loads(request.data)
            seen["auth"] = request.get_header("Authorization")
            seen["title"] = request.get_header("X-title")
            return FakeResponse(json.dumps(payload).encode())

        router = FreeModelRouter({"OPENROUTER_API_KEY": "test-key"}, opener=opener)
        result = router(
            [{"role": "user", "content": "Research"}],
            [{"name": "research.search", "description": "Search"}],
        )
        self.assertEqual(result["type"], "tool_call")
        self.assertEqual(result["name"], "research.search")
        self.assertEqual(seen["auth"], "Bearer test-key")
        self.assertEqual(seen["body"]["model"], "openrouter/free")
        self.assertEqual(seen["body"]["tools"][0]["function"]["name"], "research.search")
        self.assertEqual(router.last_provider, "openrouter")

    def test_openrouter_rejects_non_free_model(self):
        router = FreeModelRouter({
            "OPENROUTER_API_KEY": "test-key",
            "CS_OPENROUTER_MODEL": "provider/model",
        })
        with self.assertRaises(FreeModelError):
            router.configured_routes()

    def test_openrouter_allows_pinned_free_variant(self):
        router = FreeModelRouter({
            "OPENROUTER_API_KEY": "test-key",
            "CS_OPENROUTER_MODEL": "provider/model:free",
        })
        self.assertEqual(router.configured_routes()[0][2], "provider/model:free")

    def test_gemini_is_disabled_without_explicit_free_tier_confirmation(self):
        router = FreeModelRouter({"GEMINI_API_KEY": "test-key"})
        self.assertEqual(router.configured_routes(), [])
        self.assertTrue(router.status()["gemini_requires_confirmation"])

    def test_gemini_free_tier_model_is_available_after_confirmation(self):
        router = FreeModelRouter({
            "GEMINI_API_KEY": "test-key",
            GEMINI_FREE_CONFIRM_ENV: "true",
        })
        routes = router.configured_routes()
        self.assertEqual(routes[0][0].provider, "gemini")
        self.assertEqual(routes[0][2], "gemini-3.8-flash")

    def test_gemini_rejects_model_outside_free_allowlist(self):
        router = FreeModelRouter({
            "GEMINI_API_KEY": "test-key",
            GEMINI_FREE_CONFIRM_ENV: "true",
            "CS_GEMINI_MODEL": "gemini-4-carbon",
        })
        with self.assertRaises(FreeModelError):
            router.configured_routes()

    def test_no_keys_has_no_paid_fallback(self):
        router = FreeModelRouter({})
        with self.assertRaisesRegex(FreeModelError, "Belum ada backend gratis"):
            router([], [])
        self.assertFalse(router.status()["paid_fallback"])

    def test_transient_failure_falls_back_only_to_confirmed_free_gemini(self):
        payload = {"choices": [{"message": {"content": "OK"}}]}
        calls = []

        def opener(request, timeout):
            calls.append(request.full_url)
            if len(calls) == 1:
                raise urllib.error.HTTPError(request.full_url, 429, "limit", {}, None)
            return FakeResponse(json.dumps(payload).encode())

        router = FreeModelRouter({
            "OPENROUTER_API_KEY": "openrouter",
            "GEMINI_API_KEY": "gemini",
            GEMINI_FREE_CONFIRM_ENV: "true",
        }, opener=opener)
        result = router([], [])
        self.assertEqual(result, {"type": "final", "content": "OK"})
        self.assertEqual(len(calls), 2)
        self.assertIn("generativelanguage.googleapis.com", calls[1])
        self.assertEqual(router.last_provider, "gemini")

    def test_auth_failure_does_not_fallback(self):
        calls = []

        def opener(request, timeout):
            calls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url, 401, "unauthorized", {}, None)

        router = FreeModelRouter({
            "OPENROUTER_API_KEY": "bad",
            "GEMINI_API_KEY": "good",
            GEMINI_FREE_CONFIRM_ENV: "true",
        }, opener=opener)
        with self.assertRaisesRegex(FreeModelError, "HTTP 401"):
            router([], [])
        self.assertEqual(len(calls), 1)

    def test_decode_rejects_non_object_tool_arguments(self):
        payload = {"choices": [{"message": {"tool_calls": [{
            "function": {"name": "x", "arguments": "[]"}
        }]}}]}
        with self.assertRaises(FreeModelError):
            _decode_response(json.dumps(payload).encode())


if __name__ == "__main__":
    unittest.main()
