"""Free-only hosted model backends for CS-NEXT-GEN.

Primary: OpenRouter's openrouter/free router. It selects only currently
available free models and can filter for tool-calling/image capabilities.
Optional fallback: Gemini Developer API, enabled only after the operator
explicitly confirms that the key belongs to a Free-tier AI Studio project.

No model runs on-device. There is no Groq paid endpoint, paid fallback,
model alias that can silently bill, or external framework dependency.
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


class FreeModelError(RuntimeError):
    pass


@dataclass(frozen=True)
class FreeEndpoint:
    provider: str
    api_key_env: str
    base_url: str
    default_model: str
    model_env: str
    free_models: tuple[str, ...] = ()


_ENDPOINTS = (
    FreeEndpoint(
        "openrouter",
        "OPENROUTER_API_KEY",
        "https://openrouter.ai/api/v1",
        "openrouter/free",
        "CS_OPENROUTER_MODEL",
    ),
    FreeEndpoint(
        "gemini",
        "GEMINI_API_KEY",
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "gemini-3.8-flash",
        "CS_GEMINI_MODEL",
        ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"),
    ),
)


def _truthy(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _selected_model(endpoint: FreeEndpoint, environ: Mapping[str, str]) -> str:
    model = (environ.get(endpoint.model_env) or endpoint.default_model).strip()
    if endpoint.provider == "openrouter":
        if model != "openrouter/free" and not model.endswith(":free"):
            raise FreeModelError(
                "OpenRouter hanya menerima openrouter/free atau ID model berakhiran :free."
            )
    elif model not in endpoint.free_models:
        raise FreeModelError(
            f"Model {model!r} tidak ada dalam daftar model gratis Gemini yang diizinkan."
        )
    return model


def _normalise_messages(messages: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Convert persisted orchestrator history to OpenAI-compatible messages."""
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
        raise FreeModelError("Respons model melewati batas ukuran.")
    try:
        data = json.loads(payload.decode("utf-8"))
        message = data["choices"][0]["message"]
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
        raise FreeModelError("Format respons model tidak valid.") from exc

    calls = message.get("tool_calls") or []
    if calls:
        call = calls[0]
        try:
            function = call["function"]
            arguments = json.loads(function.get("arguments") or "{}")
            name = function["name"]
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise FreeModelError("Argumen tool dari model tidak valid.") from exc
        if not isinstance(arguments, dict) or not isinstance(name, str):
            raise FreeModelError("Nama tool atau argumennya tidak valid.")
        return {"type": "tool_call", "name": name, "arguments": arguments}

    content = message.get("content")
    if not isinstance(content, str):
        raise FreeModelError("Model tidak mengembalikan teks atau tool call.")
    return {"type": "final", "content": content}


class FreeModelRouter:
    """Callable adapter for AgentOrchestrator; every enabled route is free-only."""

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

    def configured_routes(self) -> list[tuple[FreeEndpoint, str, str]]:
        routes: list[tuple[FreeEndpoint, str, str]] = []
        for endpoint in _ENDPOINTS:
            key = (self.environ.get(endpoint.api_key_env) or "").strip()
            if not key:
                continue
            if endpoint.provider == "gemini" and not _truthy(
                self.environ.get(GEMINI_FREE_CONFIRM_ENV)
            ):
                continue
            model = _selected_model(endpoint, self.environ)
            routes.append((endpoint, key, model))
        return routes

    def status(self) -> dict[str, Any]:
        routes = self.configured_routes()
        return {
            "ready": bool(routes),
            "providers": [
                {"provider": endpoint.provider, "model": model, "free_only": True}
                for endpoint, _key, model in routes
            ],
            "missing": [
                name for name in ("OPENROUTER_API_KEY",)
                if not (self.environ.get(name) or "").strip()
            ],
            "gemini_requires_confirmation": bool(
                (self.environ.get("GEMINI_API_KEY") or "").strip()
                and not _truthy(self.environ.get(GEMINI_FREE_CONFIRM_ENV))
            ),
            "paid_fallback": False,
            "on_device_model": False,
        }

    def __call__(
        self, messages: list[dict[str, Any]], tools: list[dict[str, str]]
    ) -> Mapping[str, Any]:
        routes = self.configured_routes()
        if not routes:
            raise FreeModelError(
                "Belum ada backend gratis aktif. Atur OPENROUTER_API_KEY. "
                "Gemini opsional hanya aktif jika GEMINI_API_KEY berasal dari "
                "proyek AI Studio Free tier dan CS_GEMINI_FREE_TIER_CONFIRMED=true."
            )

        failures: list[str] = []
        for endpoint, key, model in routes:
            body: dict[str, Any] = {
                "model": model,
                "messages": _normalise_messages(messages),
                "temperature": 0.4,
            }
            schemas = _tool_schema(tools)
            if schemas:
                body["tools"] = schemas
                body["tool_choice"] = "auto"

            headers = {
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
            if endpoint.provider == "openrouter":
                headers["HTTP-Referer"] = "https://github.com/vinzhy80/CS-NEXT-GEN"
                headers["X-Title"] = "CS-NEXT-GEN"

            request = urllib.request.Request(
                endpoint.base_url.rstrip("/") + "/chat/completions",
                data=json.dumps(body).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    raw = response.read(MAX_RESPONSE_BYTES + 1)
                result = _decode_response(raw)
                self.last_provider = endpoint.provider
                self.last_model = model
                return result
            except urllib.error.HTTPError as exc:
                # Never mask auth, billing, policy, or malformed-request errors.
                if exc.code not in (408, 429, 500, 502, 503, 504):
                    raise FreeModelError(
                        f"{endpoint.provider} menolak permintaan (HTTP {exc.code})."
                    ) from exc
                failures.append(f"{endpoint.provider}: HTTP {exc.code}")
            except (TimeoutError, urllib.error.URLError, OSError) as exc:
                failures.append(
                    f"{endpoint.provider}: koneksi/timeout ({type(exc).__name__})"
                )
            except FreeModelError as exc:
                failures.append(f"{endpoint.provider}: {exc}")

        raise FreeModelError(
            "Semua backend gratis yang aktif gagal: " + "; ".join(failures)
        )
