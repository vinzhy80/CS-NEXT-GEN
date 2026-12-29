"""Free-only hosted LLM routing for CS-NEXT-GEN.

No model is bundled or run on-device. Credentials are read from environment
variables and are never written to run state. Every route is pinned to a model
whose provider currently documents a no-cost tier; OpenRouter is accepted only
when the configured model ID ends in :free. There is deliberately no paid route.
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


# IDs are deliberately explicit. Update them only after checking the provider's
# current free-tier catalogue; do not replace with a generic paid model alias.
_ENDPOINTS = (
    FreeEndpoint(
        "groq", "GROQ_API_KEY", "https://api.groq.com/openai/v1",
        "openai/gpt-oss-120b", "CS_GROQ_MODEL",
        ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"),
    ),
    FreeEndpoint(
        "gemini", "GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai",
        "gemini-3.8-flash", "CS_GEMINI_MODEL",
        ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"),
    ),
    FreeEndpoint(
        "openrouter", "OPENROUTER_API_KEY", "https://openrouter.ai/api/v1",
        "", "CS_OPENROUTER_MODEL",
    ),
)


def _selected_model(endpoint: FreeEndpoint, environ: Mapping[str, str]) -> str:
    model = (environ.get(endpoint.model_env) or endpoint.default_model).strip()
    if endpoint.provider == "openrouter":
        if not model or not model.endswith(":free"):
            raise FreeModelError("OpenRouter hanya menerima model dengan akhiran :free.")
    elif model not in endpoint.free_models:
        raise FreeModelError(
            f"Model {model!r} tidak ada dalam allowlist free {endpoint.provider}."
        )
    return model


def _normalise_messages(messages: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Convert orchestrator history to portable chat messages.

    The orchestrator persists tool output as named tool messages without
    provider-specific call IDs. Reframe those outputs as clearly labelled
    assistant-context messages so all OpenAI-compatible endpoints can resume.
    """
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
            "parameters": {"type": "object", "properties": {}, "additionalProperties": True},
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
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise FreeModelError("Argumen tool dari model tidak valid.") from exc
        if not isinstance(arguments, dict):
            raise FreeModelError("Argumen tool harus berupa objek JSON.")
        return {"type": "tool_call", "name": function["name"], "arguments": arguments}
    content = message.get("content")
    if not isinstance(content, str):
        raise FreeModelError("Model tidak mengembalikan teks atau tool call.")
    return {"type": "final", "content": content}


class FreeModelRouter:
    """Callable adapter for AgentOrchestrator; only documented free routes."""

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

    def configured_routes(self) -> list[tuple[FreeEndpoint, str, str]]:
        routes = []
        for endpoint in _ENDPOINTS:
            key = (self.environ.get(endpoint.api_key_env) or "").strip()
            if not key:
                continue
            model = _selected_model(endpoint, self.environ)
            routes.append((endpoint, key, model))
        return routes

    def __call__(
        self, messages: list[dict[str, Any]], tools: list[dict[str, str]]
    ) -> Mapping[str, Any]:
        routes = self.configured_routes()
        if not routes:
            raise FreeModelError(
                "Belum ada provider gratis yang dikonfigurasi. Tambahkan GROQ_API_KEY, "
                "GEMINI_API_KEY, atau OPENROUTER_API_KEY dengan model free yang valid."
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
            request = urllib.request.Request(
                endpoint.base_url.rstrip("/") + "/chat/completions",
                data=json.dumps(body).encode("utf-8"),
                headers={
                    "Authorization": "Bearer " + key,
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                method="POST",
            )
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    raw = response.read(MAX_RESPONSE_BYTES + 1)
                result = _decode_response(raw)
                self.last_provider = endpoint.provider
                return result
            except urllib.error.HTTPError as exc:
                # Only retry transient throttling/server failures. Auth, policy,
                # and malformed-request errors are surfaced instead of hidden.
                if exc.code not in (408, 429, 500, 502, 503, 504):
                    raise FreeModelError(
                        f"{endpoint.provider} menolak permintaan (HTTP {exc.code})."
                    ) from exc
                failures.append(f"{endpoint.provider}: HTTP {exc.code}")
            except (TimeoutError, urllib.error.URLError, OSError) as exc:
                failures.append(f"{endpoint.provider}: koneksi/timeout ({type(exc).__name__})")
            except FreeModelError as exc:
                failures.append(f"{endpoint.provider}: {exc}")
        raise FreeModelError("Semua rute gratis gagal: " + "; ".join(failures))
