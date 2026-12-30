"""P0 regressions: task routing, CS-next context, error mapping and Studio chat turn."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine import llm_hub, operator, studio, task_router
from engine.conversations import create_conversation
from engine.workspaces import WorkspaceError, create_workspace


class TaskRoutingTests(unittest.TestCase):
    def test_short_message_is_plain_chat_without_tools(self):
        profile = task_router.classify_task("tea")
        self.assertEqual(profile["task_type"], "fast_chat")
        self.assertFalse(profile["requires_tools"])
        self.assertFalse(profile["requires_multimodal"])

    def test_forced_tools_profile_requires_tool_capable_route(self):
        profile = task_router.classify_task("content production with tools", requires_tools=True)
        self.assertEqual(profile["task_type"], "pipeline_execution")
        self.assertTrue(profile["requires_tools"])

    def test_ordinary_question_is_not_tool_task(self):
        profile = task_router.classify_task("Apakah bisa produksi video panjang?")
        self.assertFalse(profile["requires_tools"])

    def test_capability_question_with_trailing_bisa_is_plain_chat(self):
        for prompt in (
            "buat video panjang bisa?",
            "bisa buat video panjang?",
            "kamu bisa bikin video 10 menit?",
            "bisakah produksi video panjang?",
        ):
            with self.subTest(prompt=prompt):
                profile = task_router.classify_task(prompt)
                self.assertEqual(profile["task_type"], "fast_chat")
                self.assertFalse(profile["requires_tools"])

    def test_explicit_action_request_still_requires_tools(self):
        for prompt in ("buat video panjang", "buatkan video panjang bisa?", "render sekarang bisa?"):
            with self.subTest(prompt=prompt):
                profile = task_router.classify_task(prompt)
                self.assertEqual(profile["task_type"], "pipeline_execution")
                self.assertTrue(profile["requires_tools"])

    def test_keyword_video_search_is_a_tool_required_task(self):
        profile = task_router.classify_task("Carikan video referensi sepakbola")
        self.assertEqual(profile["task_type"], "pipeline_execution")
        self.assertTrue(profile["requires_tools"])

    def test_system_prompt_requires_video_search_instead_of_false_access_denial(self):
        prompt = llm_hub._base_system_prompt("director").lower()
        self.assertIn("search_stock_media", prompt)
        self.assertIn("jangan mengklaim tidak punya akses web", prompt)


class FriendlyErrorTests(unittest.TestCase):
    def test_errors_are_mapped_to_concise_messages(self):
        self.assertIn("kredensial", operator._friendly_chat_error(RuntimeError("HTTP 401 unauthorized")).lower())
        self.assertIn("kuota", operator._friendly_chat_error(RuntimeError("HTTP 429 rate limit")).lower())
        self.assertIn("tool", operator._friendly_chat_error(RuntimeError("model does not support tool calling")).lower())
        self.assertIn("batas waktu", operator._friendly_chat_error(TimeoutError("timed out")).lower())
        self.assertIn("terhubung", operator._friendly_chat_error(OSError("connection refused")).lower())
        generic = operator._friendly_chat_error(RuntimeError("Traceback: raw backend exception"))
        self.assertNotIn("Traceback", generic)
        self.assertNotIn("raw backend", generic)
        unknown_model = operator._friendly_chat_error(RuntimeError("model tidak dikenal"))
        self.assertIn("model", unknown_model.lower())
        self.assertNotIn("kredensial", unknown_model.lower())


class CsNextContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": str(self.base / "workspaces"),
            "CSNEXT_STUDIO_DIR": str(self.base / "studio"),
            "CSNEXT_DATA_DIR": str(self.base / "data"),
            "CSNEXT_ACTIVE_WORKSPACE_ID": "",
            "CSNEXT_ACTIVE_PROJECT_ID": "",
        })
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_active_workspace_and_conversation_context_injected(self):
        ws = create_workspace("Ruang Kopi", "Kanal kopi harian", {"tone": "hangat"})
        conv = create_conversation(ws["id"], "Episode Teh", "Bahas teh dan kopi")
        os.environ["CSNEXT_ACTIVE_WORKSPACE_ID"] = ws["id"]
        os.environ["CSNEXT_ACTIVE_PROJECT_ID"] = conv["id"]
        block = llm_hub._csnext_context_block()
        self.assertIn("Ruang Kopi", block)
        self.assertIn("hangat", block)
        self.assertIn("Episode Teh", block)
        self.assertIn("Bahas teh dan kopi", block)
        prompt = llm_hub._base_system_prompt("director")
        self.assertIn("jangan beri jawaban onboarding", prompt)
        self.assertIn("jangan dianggap salah ketik", prompt)
        self.assertIn(ws["id"], prompt)

    def test_durable_task_uses_orchestrator_and_ordinary_skips_it(self):
        ws = create_workspace("Agent Space")
        os.environ["CSNEXT_ACTIVE_WORKSPACE_ID"] = ws["id"]
        fake_run = {
            "run_id": "run-1", "project_id": None, "status": "completed",
            "provider": "openrouter", "model": "free-tools:free",
            "messages": [
                {"role": "user", "content": "x"},
                {"role": "tool", "name": "csnext_workspace", "content": "{}"},
            ],
            "result": {"content": "Selesai lewat orchestrator."},
        }
        route = {"provider": "openrouter", "model": "free-tools:free", "kind": "direct"}
        profile = task_router.classify_task("buat video", requires_tools=True)
        with patch("engine.agent_service.start_agent_run", return_value=fake_run) as start:
            result = llm_hub._run_durable_csnext_task(
                "buat video", "", "sess-1", [], "auto", None, "medium", "director",
                None, None, {}, route, profile, 0.0, [],
            )
        self.assertIsNotNone(result)
        self.assertEqual(result["reply"], "Selesai lewat orchestrator.")
        self.assertEqual(result["meta"]["orchestrator"], "durable")
        start.assert_called_once()

    def test_durable_task_skips_public_no_auth_provider(self):
        ws = create_workspace("Agent Space")
        os.environ["CSNEXT_ACTIVE_WORKSPACE_ID"] = ws["id"]
        route = {"provider": "kilo", "model": "kilo-auto/free", "kind": "no-auth"}
        profile = task_router.classify_task("buat video", requires_tools=True)
        self.assertIsNone(llm_hub._run_durable_csnext_task(
            "buat video", "", None, [], "auto", None, "medium", "director",
            None, None, {}, route, profile, 0.0, [],
        ))


class StudioChatTurnTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": str(self.base / "workspaces"),
            "CSNEXT_STUDIO_DIR": str(self.base / "studio"),
            "CSNEXT_DATA_DIR": str(self.base / "data"),
        })
        self.env.start()
        self.session = studio.create_studio_session("Edit Chat")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_ai_turn_persists_user_and_assistant_messages(self):
        with patch("engine.llm_hub.direct_chat", return_value={
            "content": "Potong klip 1 di detik 2.", "provider": "openrouter",
            "model": "free-model", "tokens": 5,
        }) as direct:
            result = studio.studio_chat_turn(
                self.session["id"], "Potong klip pertama", provider="openrouter", model="free-model",
            )
        self.assertEqual(result["reply"], "Potong klip 1 di detik 2.")
        self.assertTrue(direct.call_args.kwargs["tools"])
        self.assertEqual(
            direct.call_args.kwargs["tool_schemas"],
            __import__("engine.llm_hub", fromlist=["STUDIO_TOOL_SCHEMAS"]).STUDIO_TOOL_SCHEMAS,
        )
        messages = studio.list_studio_messages(self.session["id"])["messages"]
        self.assertEqual([m["role"] for m in messages], ["user", "assistant"])
        self.assertEqual(messages[1]["metadata"]["provider"], "openrouter")

    def test_failed_provider_keeps_user_message_and_returns_concise_error(self):
        with patch("engine.llm_hub.direct_chat", side_effect=RuntimeError("HTTP 429 kuota habis")):
            with self.assertRaises(WorkspaceError) as ctx:
                studio.studio_chat_turn(
                    self.session["id"], "Render sekarang", provider="openrouter", model="free-model",
                )
        message = str(ctx.exception)
        self.assertIn("Kuota", message)
        self.assertNotIn("429", message)
        messages = studio.list_studio_messages(self.session["id"])["messages"]
        self.assertEqual([m["role"] for m in messages], ["user"])


class IntegratedStudioCapabilityTests(unittest.TestCase):
    def test_bridge_exposes_conversation_bound_editor_not_a_second_chat(self):
        from engine.bridge import CAPABILITIES
        self.assertIn("studio.session.bind_conversation", CAPABILITIES["domain_operations"])
        self.assertNotIn("studio.chat.turn", CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["conversation_bound_studio"])
        self.assertFalse(CAPABILITIES["implemented"]["studio_ai_editing_chat"])
        self.assertTrue(CAPABILITIES["implemented"]["durable_agent_runs_in_chat_loop"])


if __name__ == "__main__":
    unittest.main()
