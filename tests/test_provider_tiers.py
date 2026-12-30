import io
import io
import json
import time
import unittest
import urllib.error
from unittest.mock import patch

from engine import provider_config as pc
from engine.task_router import _route_for, select_best_route


class ProviderTierTests(unittest.TestCase):
    def test_gemini_paid_models_remain_visible_for_manual_selection(self):
        free_model = sorted(pc.GEMINI_FREE_CHAT_MODELS)[0]
        paid_model = "gemini-paid-manual-test"
        cfg = pc.default_config()
        cfg["keys"]["gemini"] = "test-key"
        cfg["verified_models"]["gemini"] = [
            {"id": free_model, "label": "Free allowlist model"},
            {"id": paid_model, "label": "Paid model"},
        ]

        models = pc.provider_models("gemini", cfg)
        by_id = {item["id"]: item for item in models}

        self.assertIn(free_model, by_id)
        self.assertTrue(by_id[free_model]["free"])
        self.assertFalse(by_id[free_model]["auto_free"])
        self.assertIn(paid_model, by_id)
        self.assertFalse(by_id[paid_model]["free"])
        self.assertFalse(by_id[paid_model]["auto_free"])
        self.assertIn("berbayar", by_id[paid_model]["billing_note"].lower())
        self.assertIsNotNone(pc.get_model("gemini", paid_model, cfg))

    def test_groq_free_allowlist_survives_empty_model_discovery(self):
        cfg = pc.default_config()
        cfg["keys"]["groq"] = "test-key"
        cfg["verified_models"]["groq"] = []

        models = {item["id"]: item for item in pc.provider_models("groq", cfg)}
        self.assertTrue(pc.GROQ_FREE_CHAT_MODELS.issubset(set(models)))
        for model_id in pc.GROQ_TOOL_MODELS:
            self.assertTrue(models[model_id]["auto_free"])
            self.assertTrue(models[model_id]["tool_call_candidate"])
            self.assertFalse(models[model_id]["capabilities"]["tools"])

        provider = next(row for row in pc.list_providers(cfg) if row["id"] == "groq")
        route = select_best_route(
            {
                "task_type": "pipeline_execution",
                "requires_multimodal": False,
                "requires_tools": True,
                "requires_reasoning": False,
            },
            {"providers": [provider], "fallback_order": ["groq"]},
        )
        self.assertEqual(route["provider"], "")
        self.assertEqual(route["model"], "")
        self.assertFalse(route["fallback_chain"])

    def test_groq_free_plan_models_are_auto_routable_with_verified_tools(self):
        cfg = pc.default_config()
        cfg["keys"]["groq"] = "test-key"
        verified_at = time.time()
        cfg["verified_models"]["groq"] = [
            {"id": "openai/gpt-oss-20b", "label": "GPT OSS 20B", "tool_call_verified": True, "tool_call_probe_at": verified_at},
            {"id": "openai/gpt-oss-120b", "label": "GPT OSS 120B", "tool_call_verified": True, "tool_call_probe_at": verified_at},
            {"id": "qwen/qwen3.8-27b", "label": "Qwen 3.8 27B", "tool_call_verified": True, "tool_call_probe_at": verified_at},
            {"id": "unknown/paid-model", "label": "Unknown model"},
        ]

        models = {item["id"]: item for item in pc.provider_models("groq", cfg)}
        for model_id in ("openai/gpt-oss-20b", "openai/gpt-oss-120b", "qwen/qwen3.8-27b"):
            self.assertTrue(models[model_id]["free"])
            self.assertTrue(models[model_id]["auto_free"])
            self.assertTrue(models[model_id]["capabilities"]["tools"])
        self.assertTrue(models["qwen/qwen3.8-27b"]["capabilities"]["multimodal"])
        self.assertFalse(models["openai/gpt-oss-20b"]["capabilities"]["multimodal"])
        self.assertFalse(models["unknown/paid-model"]["auto_free"])

        route = _route_for(
            {"id": "groq", "label": "Groq", "kind": "direct", "configured": True,
             "models": list(models.values())},
            [],
            {"requires_multimodal": True, "requires_tools": True, "requires_reasoning": True},
        )
        self.assertIsNotNone(route)
        self.assertEqual(route["model"], "qwen/qwen3.8-27b")


    def test_auto_router_keeps_other_groq_models_as_quota_fallbacks(self):
        cfg = pc.default_config()
        cfg["keys"]["groq"] = "test-key"
        cfg["verified_models"]["groq"] = [
            {"id": "openai/gpt-oss-20b", "label": "GPT OSS 20B"},
            {"id": "openai/gpt-oss-120b", "label": "GPT OSS 120B"},
            {"id": "qwen/qwen3.8-27b", "label": "Qwen 3.8 27B"},
        ]
        provider = next(row for row in pc.list_providers(cfg) if row["id"] == "groq")
        from engine.task_router import select_best_route
        route = select_best_route(
            {
                "task_type": "fast_chat",
                "requires_multimodal": False,
                "requires_tools": False,
                "requires_reasoning": False,
            },
            {"providers": [provider], "fallback_order": ["groq"]},
        )
        self.assertEqual(route["provider"], "groq")
        fallback_models = [item["model"] for item in route["fallback_chain"]]
        self.assertIn("openai/gpt-oss-120b", fallback_models)
        self.assertIn("qwen/qwen3.8-27b", fallback_models)

    def test_openrouter_paid_models_are_visible_but_not_auto_free(self):
        cfg = pc.default_config()
        cfg["keys"]["openrouter"] = "test-key"
        cfg["verified_models"]["openrouter"] = [
            {
                "id": "provider/free-model:free",
                "label": "Verified free variant",
                "pricing_evidence": {
                    "source": "openrouter_models_api",
                    "prompt": "0",
                    "completion": "0",
                },
                "capability_evidence": {
                    "source": "openrouter_models_api",
                    "modality": "text->text",
                    "supported_parameters": ["tools"],
                },
            },
            {
                "id": "provider/paid-model",
                "label": "Paid model",
                "pricing_evidence": {
                    "source": "openrouter_models_api",
                    "prompt": "0.000001",
                    "completion": "0.000002",
                },
                "capability_evidence": {
                    "source": "openrouter_models_api",
                    "modality": "text->text",
                    "supported_parameters": ["tools"],
                },
            },
        ]

        with patch.object(pc, "_openrouter_price_evidence_is_fresh", return_value=True):
            models = pc.provider_models("openrouter", cfg)
            paid_selection = pc.get_model("openrouter", "provider/paid-model", cfg)

        by_id = {item["id"]: item for item in models}
        self.assertTrue(by_id["provider/free-model:free"]["free"])
        self.assertTrue(by_id["provider/free-model:free"]["auto_free"])
        self.assertFalse(by_id["provider/paid-model"]["free"])
        self.assertFalse(by_id["provider/paid-model"]["auto_free"])
        self.assertIn("USD/token", by_id["provider/paid-model"]["billing_note"])
        self.assertIsNotNone(paid_selection)

    def test_auto_router_never_selects_paid_model_by_default(self):
        provider = {
            "id": "openrouter",
            "label": "OpenRouter",
            "kind": "direct",
            "configured": True,
            "models": [{
                "id": "provider/paid-model",
                "label": "Paid",
                "free": False,
                "auto_free": False,
                "capabilities": {},
            }],
        }
        route = _route_for(provider, [], {
            "requires_multimodal": False,
            "requires_tools": False,
            "requires_reasoning": False,
        })
        self.assertIsNone(route)

    def test_auto_router_can_still_select_verified_free_variant(self):
        provider = {
            "id": "openrouter",
            "label": "OpenRouter",
            "kind": "direct",
            "configured": True,
            "models": [{
                "id": "provider/free-model:free",
                "label": "Free",
                "free": True,
                "auto_free": True,
                "capabilities": {},
            }],
        }
        route = _route_for(provider, [], {
            "requires_multimodal": False,
            "requires_tools": False,
            "requires_reasoning": False,
        })
        self.assertIsNotNone(route)
        self.assertEqual(route["model"], "provider/free-model:free")

    def test_required_tools_excludes_public_text_only_provider(self):
        provider = {
            "id": "kilo", "label": "Kilo", "kind": "no-auth", "configured": True,
            "models": [{
                "id": "kilo-auto/free", "free": True, "auto_free": True,
                "capabilities": {"multimodal": True, "tools": False},
            }],
        }
        route = _route_for(provider, [], {
            "requires_multimodal": False,
            "requires_tools": True,
            "requires_reasoning": False,
        })
        self.assertIsNone(route)

    def test_required_tools_accepts_verified_tool_capable_free_model(self):
        provider = {
            "id": "openrouter", "label": "OpenRouter", "kind": "direct", "configured": True,
            "models": [{
                "id": "provider/free-tools:free", "free": True, "auto_free": True,
                "capabilities": {"tools": True},
            }],
        }
        route = _route_for(provider, [], {
            "requires_multimodal": False,
            "requires_tools": True,
            "requires_reasoning": False,
        })
        self.assertIsNotNone(route)
        self.assertEqual(route["model"], "provider/free-tools:free")

    def test_missing_free_tool_route_explains_provider_setup_without_catalog_blame(self):
        provider = {
            "id": "openrouter", "label": "OpenRouter", "kind": "direct", "configured": True,
            "models": [{
                "id": "openrouter/free", "free": True, "auto_free": True,
                "capabilities": {"tools": False},
            }],
        }
        route = select_best_route(
            {
                "task_type": "pipeline_execution",
                "requires_multimodal": False,
                "requires_tools": True,
                "requires_reasoning": False,
            },
            {"providers": [provider], "fallback_order": ["openrouter"]},
        )
        self.assertEqual(route["provider"], "")
        self.assertIn("Pengaturan AI", route["no_provider_reason"])
        self.assertIn("tool calling", route["no_provider_reason"])
        self.assertIn("tidak akan dipilih otomatis", route["no_provider_reason"])
        self.assertNotIn("Perbarui katalog", route["no_provider_reason"])

    def test_cli_route_remains_eligible_for_tool_required_task(self):
        provider = {
            "id": "cline", "label": "Cline CLI", "kind": "cli", "configured": True,
            "models": [{
                "id": "default", "free": False,
                "capabilities": {"tools": False},
            }],
        }
        route = _route_for(provider, [], {
            "requires_multimodal": False,
            "requires_tools": True,
            "requires_reasoning": False,
        })
        self.assertIsNotNone(route)
        self.assertEqual(route["provider"], "cline")

    def test_optional_local_endpoint_is_manual_only(self):
        cfg = pc.default_config()
        cfg["local"]["ollama"] = {
            "base_url": "http://127.0.0.1:11434",
            "model_id": "llama3",
        }
        with patch.object(pc, "resolve_base_url", return_value="http://127.0.0.1:11434"):
            models = pc.provider_models("ollama", cfg)
        self.assertEqual(len(models), 1)
        self.assertFalse(models[0]["auto_free"])
        self.assertEqual(models[0]["billing_tier_status"], "unknown")

    def test_custom_endpoint_billing_is_not_assumed_free(self):
        cfg = pc.default_config()
        cfg["custom"] = {
            "base_url": "https://example.invalid/v1",
            "model_id": "custom-model",
        }
        with patch.object(pc, "resolve_base_url", return_value="https://example.invalid/v1"):
            models = pc.provider_models("custom", cfg)
        self.assertEqual(len(models), 1)
        self.assertFalse(models[0]["free"])
        self.assertFalse(models[0]["auto_free"])
        self.assertEqual(models[0]["billing_tier_status"], "unknown")


    def test_auto_router_excludes_unreliable_horde_and_kilo_but_keeps_manual_route(self):
        providers = [
            {
                "id": provider_id, "label": provider_id.title(), "kind": "no-auth",
                "configured": True,
                "models": [{
                    "id": f"{provider_id}-free", "free": True, "auto_free": True,
                    "capabilities": {"tools": True},
                }],
            }
            for provider_id in ("horde", "kilo")
        ]
        profile = {
            "task_type": "fast_chat",
            "requires_multimodal": False,
            "requires_tools": False,
            "requires_reasoning": False,
        }
        route = select_best_route(
            profile, {"providers": providers, "fallback_order": ["horde", "kilo"]}
        )
        self.assertEqual(route["provider"], "")
        # Exclusion is an Auto Router policy, not a removal of manual access.
        manual = _route_for(providers[0], [], profile)
        self.assertIsNotNone(manual)
        self.assertEqual(manual["provider"], "horde")


    def test_openrouter_media_capabilities_are_mapped_to_agent_media_gates(self):
        cfg = pc.default_config()
        cfg["keys"]["openrouter"] = "test-key"
        cfg["verified_models"]["openrouter"] = [{
            "id": "provider/vision-audio:free",
            "label": "Vision and audio free model",
            "pricing_evidence": {
                "source": "openrouter_models_api", "prompt": "0", "completion": "0",
            },
            "capability_evidence": {
                "source": "openrouter_models_api",
                "modality": "text+image+audio->text",
                "input_modalities": ["text", "image", "audio"],
                "supported_parameters": ["tools"],
            },
            "tool_call_verified": True,
            "tool_call_probe_at": time.time(),
        }]
        with patch.object(pc, "_openrouter_price_evidence_is_fresh", return_value=True):
            model = pc.get_model("openrouter", "provider/vision-audio:free", cfg)
        self.assertIsNotNone(model)
        self.assertTrue(model["capabilities"]["multimodal"])
        self.assertTrue(model["capabilities"]["vision"])
        self.assertTrue(model["capabilities"]["audio_input"])
        self.assertFalse(model["capabilities"]["video_input"])
        self.assertTrue(model["capabilities"]["tools"])

    def test_nvidia_nim_is_manual_trial_only_until_account_billing_is_verified(self):
        self.assertIn("nvidia", pc.PROVIDER_IDS)
        self.assertEqual(pc.PROVIDER_META["nvidia"]["free_status"], "trial")
        self.assertEqual(
            pc.PROVIDER_META["nvidia"]["base_url"],
            "https://integrate.api.nvidia.com/v1",
        )
        cfg = pc.default_config()
        cfg["keys"]["nvidia"] = "test-key"
        cfg["verified_models"]["nvidia"] = [
            {"id": "nvidia/test-chat-model", "label": "NVIDIA test model"}
        ]
        model = pc.get_model("nvidia", "nvidia/test-chat-model", cfg)
        self.assertIsNotNone(model)
        self.assertFalse(model["free"])
        self.assertFalse(model["auto_free"])
        self.assertEqual(model["billing_tier_status"], "trial")
        self.assertIn("prototyping", model["billing_note"].lower())
        route = _route_for(
            {
                "id": "nvidia", "label": "NVIDIA NIM", "kind": "direct",
                "configured": True, "models": [model],
            },
            [],
            {
                "requires_multimodal": False,
                "requires_tools": False,
                "requires_reasoning": False,
            },
        )
        self.assertIsNone(route)


    def test_nvidia_catalog_is_discovered_but_capabilities_and_free_tier_are_not_guessed(self):
        cfg = pc.default_config()
        cfg["keys"]["nvidia"] = "test-key"
        response = {
            "data": [
                {"id": "nvidia/test-chat-model", "name": "Test chat model", "context_length": 65536},
                {"id": "nvidia/test-embedding-model", "name": "Embedding model"},
            ]
        }
        requests = []

        def fake_urlopen(request, timeout=15):
            requests.append(request)
            return io.BytesIO(json.dumps(response).encode("utf-8"))

        with patch.object(pc, "load_config", return_value=cfg):
            with patch.object(pc, "save_config", return_value=True):
                with patch.object(pc.urllib.request, "urlopen", side_effect=fake_urlopen):
                    result = pc.verify_and_fetch_models("nvidia", probe_inference=False)

        self.assertTrue(result["ok"], result)
        self.assertEqual(result["count"], 1)
        self.assertEqual(requests[0].full_url, "https://integrate.api.nvidia.com/v1/models")
        self.assertEqual(requests[0].get_header("Authorization"), "Bearer test-key")
        discovered = result["models"][0]
        self.assertEqual(discovered["id"], "nvidia/test-chat-model")
        self.assertFalse(discovered["free"])
        self.assertFalse(discovered["auto_free"])
        self.assertFalse(discovered["capabilities"]["tools"])
        self.assertFalse(discovered["capabilities"]["multimodal"])
        self.assertEqual(discovered["billing_tier_status"], "trial")

    def test_openrouter_free_router_does_not_claim_unverified_tool_or_vision_support(self):
        cfg = pc.default_config()
        cfg["keys"]["openrouter"] = "test-key"
        cfg["verified_models"]["openrouter"] = []
        models = pc.provider_models("openrouter", cfg)
        free_router = next(item for item in models if item["id"] == "openrouter/free")
        self.assertTrue(free_router["auto_free"])
        self.assertFalse(free_router["capabilities"]["tools"])
        self.assertFalse(free_router["capabilities"]["multimodal"])
        provider = next(row for row in pc.list_providers(cfg) if row["id"] == "openrouter")
        route = select_best_route(
            {
                "task_type": "pipeline_execution",
                "requires_multimodal": False,
                "requires_tools": True,
                "requires_reasoning": False,
            },
            {"providers": [provider], "fallback_order": ["openrouter"]},
        )
        self.assertEqual(route["provider"], "")


class ProviderToolProbeTests(unittest.TestCase):
    def test_openai_compatible_tool_call_probe_requires_valid_function_arguments(self):
        response = {
            "choices": [{
                "message": {
                    "tool_calls": [{
                        "function": {"name": "cs_probe", "arguments": "{\"ok\":true}"}
                    }]
                }
            }]
        }
        with patch.object(pc.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(response).encode())):
            result = pc._probe_tool_call("groq", "openai/gpt-oss-20b", "test-key",
                                         "https://api.groq.com/openai/v1")
        self.assertEqual(result, (True, "verified", ""))

    def test_tool_probe_does_not_accept_text_only_response(self):
        response = {"choices": [{"message": {"content": "I can call tools"}}]}
        with patch.object(pc.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(response).encode())):
            ok, status, _ = pc._probe_tool_call("nvidia", "nvidia/test-model", "test-key",
                                                "https://integrate.api.nvidia.com/v1")
        self.assertFalse(ok)
        self.assertEqual(status, "unsupported")

    def test_tool_probe_classifies_rate_limit_as_inconclusive(self):
        error = urllib.error.HTTPError(
            "https://api.groq.com/openai/v1/chat/completions", 429,
            "Too Many Requests", {}, io.BytesIO(b"rate limit"),
        )
        with patch.object(pc.urllib.request, "urlopen", side_effect=error):
            ok, status, _ = pc._probe_tool_call("groq", "openai/gpt-oss-20b", "test-key",
                                                "https://api.groq.com/openai/v1")
        self.assertFalse(ok)
        self.assertEqual(status, "rate_limited")

    def test_gemini_function_call_probe(self):
        response = {
            "candidates": [{
                "content": {"parts": [{
                    "functionCall": {"name": "cs_probe", "args": {"ok": True}}
                }]}
            }]
        }
        with patch.object(pc.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(response).encode())):
            result = pc._probe_tool_call("gemini", "gemini-3.8-flash", "test-key",
                                         "https://generativelanguage.googleapis.com/v1beta")
        self.assertEqual(result, (True, "verified", ""))

    def test_selected_nvidia_model_can_be_manually_verified_without_becoming_auto_free(self):
        cfg = pc.default_config()
        cfg["keys"]["nvidia"] = "test-key"
        cfg["verified_models"]["nvidia"] = [{
            "id": "nvidia/test-chat-model",
            "label": "NVIDIA test model",
            "tool_call_verified": True,
            "tool_call_probe_at": time.time(),
        }]
        model = pc.get_model("nvidia", "nvidia/test-chat-model", cfg)
        self.assertTrue(model["capabilities"]["tools"])
        self.assertFalse(model["free"])
        self.assertFalse(model["auto_free"])

    def test_groq_provider_probe_persists_verified_tool_capability(self):
        cfg = pc.default_config()
        cfg["keys"]["groq"] = "test-key"

        def fake_urlopen(request, timeout=15):
            if request.get_method() == "GET":
                payload = {"data": [{"id": "openai/gpt-oss-20b", "context_window": 32768}]}
            elif b'"tools"' in (request.data or b""):
                payload = {"choices": [{"message": {"tool_calls": [{
                    "function": {"name": "cs_probe", "arguments": "{\"ok\":true}"}
                }]}}]}
            else:
                payload = {"choices": [{"message": {"content": "ok"}}]}
            return io.BytesIO(json.dumps(payload).encode())

        with patch.object(pc, "load_config", return_value=cfg):
            with patch.object(pc, "save_config", return_value=True):
                with patch.object(pc.urllib.request, "urlopen", side_effect=fake_urlopen):
                    result = pc.verify_and_fetch_models("groq", api_key="test-key", probe_inference=True)
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["tool_call_verified"], result)
        self.assertEqual(result["tool_call_probe_model"], "openai/gpt-oss-20b")
        model = pc.get_model("groq", "openai/gpt-oss-20b", cfg)
        self.assertTrue(model["capabilities"]["tools"])


if __name__ == "__main__":
    unittest.main()
