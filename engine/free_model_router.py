"""Free-first hybrid hosted model router for CS-NEXT-GEN.

Free endpoints are always preferred. Paid endpoints are only added when the
operator explicitly opts in and configures a positive spend ceiling. The
provider-side API key/workspace budget must be set to the same or a lower cap:
this adapter cannot independently enforce a monetary ceiling against token
prices that can change between requests.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Mapping

MAX_RESPONSE_BYTES = 2_000_000
TIMEOUT_SECONDS = 45
GEMINI_FREE_CONFIRM_ENV = "CS_GEMINI_FREE_TIER_CONFIRMED"
PAID_OPT_IN_ENV = "CS_ALLOW_PAID_MODELS"
PAID_BUDGET_ENV = "CS_PAID_SPEND_LIMIT_USD"
GEMINI_FREE_MODELS = (
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
)


class ModelRouterError(RuntimeError):
    pass


# Compatibility for callers that used the earlier free-only adapter name.
FreeModelError = ModelRouterError


@dataclass(frozen=True)
class Route:
    provider: str
    api_key: str
    base_url: str
    model: str
    tier: str


def _truthy(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _positive_budget(environ: Mapping[str, str]) -> float | None:
    try:
        value = float(environ.get(PAID_BUDGET_ENV, ""))
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _normalise_messages(messages: list[dict[str, Any]]) -> list[dict[str, str]]:
    normalised: list[dict[str, str]] = []
    for item in messages:
        role = str(item.get("role") or "user")
        content = item.get("content")
        if role == "tool":
            name = str(item.get("name") or "tool")
            normalised.append({
                "role": "user",
                "content": f"[HASIL TOOL {name}]\n{str(content or '')}",
            })
        elif role in ("user", "assistant", "system"):
            normalised.append({"role": role, "content": str(content or "")})
    return normalised


def _tool_schema(tools: list[dict[str, str]]) -> list[dict[str, Any]]:
    return [{
        "type": "function",
        "function": {
            "name": item["name"],
            "description": item.get("description") or item["name"],
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": True,
            },
        },
    } for item in tools]


def _decode_response(payload: bytes) -> Mapping[str, Any]:
    if len(payload) > MAX_RESPONSE_BYTES:
        raise ModelRouterError("Respons model melewati batas ukuran.")
    try:
        data = json.loads(payload.decode("utf-8"))
        message = data["choices"][0]["message"]
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
        raise ModelRouterError("Format respons model tidak valid.") from exc

    calls = message.get("tool_calls") or []
    if calls:
        try:
            function = calls[0]["function"]
            arguments = json.loads(function.get("arguments") or "{}")
            name = function["name"]
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ModelRouterError("Argumen tool dari model tidak valid.") from exc
        if not isinstance(arguments, dict) or not isinstance(name, str):
            raise ModelRouterError("Nama tool atau argumennya tidak valid.")
        return {"type": "tool_call", "name": name, "arguments": arguments}

    content = message.get("content")
    if not isinstance(content, str):
        raise ModelRouterError("Model tidak mengembalikan teks atau tool call.")
    return {"type": "final", "content": content}


class FreeModelRouter:
    """Backward-compatible name; now routes free-first with opt-in paid routes."""

    def __init__(
        self,
        environ: Mapping[str, str] | None = None,
        opener: Callable[..., Any] | None = None,
        timeout: int = TIMEOUT_SECONDS,
    ):
        self.environ = environ if environ is not None else os.environ
        self.opener = opener or urllib.request.urlopen
        self.timeout = timeout
        self.last_provider: str | None = None
        self.last_model: str | None = None
        self.last_tier: str | None = None

    def configured_routes(self) -> list[Route]:
        env = self.environ
        routes: list[Route] = []
        openrouter_key = (env.get("OPENROUTER_API_KEY") or "").strip()
        gemini_key = (env.get("GEMINI_API_KEY") or "").strip()

        # Free routes are always ordered before every paid route.
        if openrouter_key:
            model = (env.get("CS_OPENROUTER_MODEL") or "openrouter/free").strip()
            if model != "openrouter/free" and not model.endswith(":free"):
                raise ModelRouterError(
                    "Model OpenRouter gratis harus openrouter/free atau berakhiran :free."
                )
            routes.append(Route(
                "openrouter", openrouter_key, "https://openrouter.ai/api/v1",
                model, "free",
            ))

        if gemini_key and _truthy(env.get(GEMINI_FREE_CONFIRM_ENV)):
            model = (env.get("CS_GEMINI_MODEL") or GEMINI_FREE_MODELS[0]).strip()
            if model not in GEMINI_FREE_MODELS:
                raise ModelRouterError("Model Gemini gratis tidak ada dalam allowlist.")
            routes.append(Route(
                "gemini", gemini_key,
                "https://generativelanguage.googleapis.com/v1beta/openai",
                model, "free",
            ))

        paid_enabled = _truthy(env.get(PAID_OPT_IN_ENV))
        budget = _positive_budget(env)
        if paid_enabled and budget is not None:
            paid_or_model = (env.get("CS_OPENROUTER_PAID_MODEL") or "").strip()
            if openrouter_key and paid_or_model:
                if paid_or_model == "openrouter/free" or paid_or_model.endswith(":free"):
                    raise ModelRouterError(
                        "CS_OPENROUTER_PAID_MODEL harus menunjuk model berbayar, bukan model gratis."
                    )
                routes.append(Route(
                    "openrouter", openrouter_key, "https://openrouter.ai/api/v1",
                    paid_or_model, "paid",
                ))

            gemini_paid_model = (env.get("CS_GEMINI_PAID_MODEL") or "").strip()
            if gemini_key and gemini_paid_model:
                if gemini_paid_model in GEMINI_FREE_MODELS:
                    raise ModelRouterError(
                        "CS_GEMINI_PAID_MODEL harus menunjuk model berbayar, bukan model gratis."
                    )
                routes.append(Route(
                    "gemini", gemini_key,
                    "https://generativelanguage.googleapis.com/v1beta/openai",
                    gemini_paid_model, "paid",
                ))
        return routes

    def status(self) -> dict[str, Any]:
        env = self.environ
        budget = _positive_budget(env)
        routes = self.configured_routes()
        paid_enabled = any(route.tier == "paid" for route in routes)
        return {
            "ready": bool(routes),
            "strategy": "free_first",
            "providers": [
                {"provider": r.provider, "model": r.model, "tier": r.tier}
                for r in routes
            ],
            "paid_enabled": paid_enabled,
            "paid_budget_limit_usd": budget if paid_enabled else None,
            "paid_requires_opt_in_and_budget": not paid_enabled,
            "gemini_free_tier_requires_confirmation": bool(
                (env.get("GEMINI_API_KEY") or "").strip()
                and not _truthy(env.get(GEMINI_FREE_CONFIRM_ENV))
            ),
            "provider_side_budget_required": paid_enabled,
            "on_device_model": False,
        }

    def __call__(
        self, messages: list[dict[str, Any]], tools: list[dict[str, str]]
    ) -> Mapping[str, Any]:
        routes = self.configured_routes()
        if not routes:
            raise ModelRouterError(
                "Belum ada backend aktif. Atur OPENROUTER_API_KEY atau Gemini Free tier. "
                "Model berbayar memerlukan CS_ALLOW_PAID_MODELS=true, "
                "CS_PAID_SPEND_LIMIT_USD positif, dan model berbayar eksplisit."
            )

        failures: list[str] = []
        for route in routes:
            try:
                output_limit = int(self.environ.get("CS_MAX_OUTPUT_TOKENS", "2048"))
            except (TypeError, ValueError):
                output_limit = 2048
            body: dict[str, Any] = {
                "model": route.model,
                "messages": _normalise_messages(messages),
                "temperature": 0.4,
                "max_tokens": max(1, min(output_limit, 8192)),
            }
            schemas = _tool_schema(tools)
            if schemas:
                body["tools"] = schemas
                body["tool_choice"] = "auto"

            headers = {
                "Authorization": "Bearer " + route.api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
            if route.provider == "openrouter":
                headers["HTTP-Referer"] = "https://github.com/vinzhy80/CS-NEXT-GEN"
                headers["X-Title"] = "CS-NEXT-GEN"

            request = urllib.request.Request(
                route.base_url.rstrip("/") + "/chat/completions",
                data=json.dumps(body).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    raw = response.read(MAX_RESPONSE_BYTES + 1)
                result = _decode_response(raw)
                self.last_provider = route.provider
                self.last_model = route.model
                self.last_tier = route.tier
                if isinstance(result, dict):
                    result.update({
                        "provider": route.provider,
                        "model": route.model,
                        "tier": route.tier,
                    })
                return result
            except urllib.error.HTTPError as exc:
                if exc.code not in (408, 429, 500, 502, 503, 504):
                    raise ModelRouterError(
                        f"{route.provider}/{route.tier} menolak permintaan (HTTP {exc.code})."
                    ) from exc
                failures.append(f"{route.provider}/{route.tier}: HTTP {exc.code}")
            except (TimeoutError, urllib.error.URLError, OSError) as exc:
                failures.append(
                    f"{route.provider}/{route.tier}: koneksi/timeout ({type(exc).__name__})"
                )
            except ModelRouterError as exc:
                failures.append(f"{route.provider}/{route.tier}: {exc}")

        raise ModelRouterError(
            "Semua route yang diizinkan gagal: " + "; ".join(failures)
        )
