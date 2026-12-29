import json
import unittest
import urllib.error

from engine.free_model_router import (
    FreeModelRouter,
    ModelRouterError,
    GEMINI_FREE_CONFIRM_ENV,
    PAID_OPT_IN_ENV,
    PAID_BUDGET_ENV,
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


class FreeFirstRouterTests(unittest.TestCase):
    def test_openrouter_free_is_default_and_tool_calls_work(self):
        payload = {"choices": [{"message": {"tool_calls": [{
            "function": {"name": "research.search", "arguments": json.dumps({"query": "topic"})}
        }]}}]}
        seen = {}

        def opener(request, timeout):
            seen["body"] = json.loads(request.data)
            return FakeResponse(json.dumps(payload).encode())

        router = FreeModelRouter({"OPENROUTER_API_KEY": "key"}, opener=opener)
        result = router([{"role": "user", "content": "Research"}], [
            {"name": "research.search", "description": "Search"}
        ])
        self.assertEqual(result["type"], "tool_call")
        self.assertEqual(result["tier"], "free")
        self.assertEqual(seen["body"]["model"], "openrouter/free")
        self.assertEqual(seen["body"]["tools"][0]["function"]["name"], "research.search")

    def test_openrouter_free_route_rejects_paid_model_override(self):
        router = FreeModelRouter({
            "OPENROUTER_API_KEY": "key",
            "CS_OPENROUTER_MODEL": "provider/model",
        })
        with self.assertRaises(ModelRouterError):
            router.configured_routes()

    def test_gemini_free_requires_explicit_confirmation(self):
        router = FreeModelRouter({"GEMINI_API_KEY": "key"})
        self.assertEqual(router.configured_routes(), [])
        self.assertTrue(router.status()["gemini_free_tier_requires_confirmation"])

    def test_paid_routes_are_disabled_without_both_opt_in_and_budget(self):
        router = FreeModelRouter({
            "OPENROUTER_API_KEY": "key",
            "CS_OPENROUTER_PAID_MODEL": "provider/paid-model",
            PAID_OPT_IN_ENV: "true",
        })
        self.assertEqual([r.tier for r in router.configured_routes()], ["free"])
        self.assertFalse(router.status()["paid_enabled"])

    def test_paid_routes_are_ordered_after_free_routes(self):
        router = FreeModelRouter({
            "OPENROUTER_API_KEY": "or-key",
            "GEMINI_API_KEY": "gem-key",
            GEMINI_FREE_CONFIRM_ENV: "true",
            "CS_OPENROUTER_PAID_MODEL": "provider/paid-model",
            "CS_GEMINI_PAID_MODEL": "gemini-paid-model",
            PAID_OPT_IN_ENV: "true",
            PAID_BUDGET_ENV: "3.50",
        })
        routes = router.configured_routes()
        self.assertEqual([r.tier for r in routes], ["free", "free", "paid", "paid"])
        self.assertEqual(routes[2].model, "provider/paid-model")
        self.assertEqual(router.status()["paid_budget_limit_usd"], 3.5)

    def test_paid_route_requires_explicit_model(self):
        router = FreeModelRouter({
            "OPENROUTER_API_KEY": "key",
            PAID_OPT_IN_ENV: "true",
            PAID_BUDGET_ENV: "1",
        })
        self.assertEqual([r.tier for r in router.configured_routes()], ["free"])

    def test_free_failure_falls_through_to_explicit_paid_route(self):
        payload = {"choices": [{"message": {"content": "paid answer"}}]}
        calls = []

        def opener(request, timeout):
            body = json.loads(request.data)
            calls.append(body["model"])
            if len(calls) == 1:
                raise urllib.error.HTTPError(request.full_url, 429, "limited", {}, None)
            return FakeResponse(json.dumps(payload).encode())

        router = FreeModelRouter({
            "OPENROUTER_API_KEY": "key",
            "CS_OPENROUTER_PAID_MODEL": "provider/paid-model",
            PAID_OPT_IN_ENV: "true",
            PAID_BUDGET_ENV: "1.00",
        }, opener=opener)
        result = router([], [])
        self.assertEqual(calls, ["openrouter/free", "provider/paid-model"])
        self.assertEqual(result["tier"], "paid")
        self.assertEqual(router.last_model, "provider/paid-model")

    def test_auth_error_does_not_trigger_paid_fallback(self):
        calls = []

        def opener(request, timeout):
            calls.append(json.loads(request.data)["model"])
            raise urllib.error.HTTPError(request.full_url, 401, "unauthorized", {}, None)

        router = FreeModelRouter({
            "OPENROUTER_API_KEY": "key",
            "CS_OPENROUTER_PAID_MODEL": "provider/paid-model",
            PAID_OPT_IN_ENV: "true",
            PAID_BUDGET_ENV: "1",
        }, opener=opener)
        with self.assertRaisesRegex(ModelRouterError, "HTTP 401"):
            router([], [])
        self.assertEqual(calls, ["openrouter/free"])

    def test_paid_fallback_not_enabled_by_budget_alone(self):
        router = FreeModelRouter({
            "OPENROUTER_API_KEY": "key",
            "CS_OPENROUTER_PAID_MODEL": "provider/paid-model",
            PAID_BUDGET_ENV: "5",
        })
        self.assertEqual([r.tier for r in router.configured_routes()], ["free"])

    def test_invalid_tool_arguments_are_rejected(self):
        from engine.free_model_router import _decode_response
        payload = {"choices": [{"message": {"tool_calls": [{
            "function": {"name": "x", "arguments": "[]"}
        }]}}]}
        with self.assertRaises(ModelRouterError):
            _decode_response(json.dumps(payload).encode())


if __name__ == "__main__":
    unittest.main()
