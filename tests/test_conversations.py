"""Tests for Workspace-scoped Conversations and legacy Project migration."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from engine import conversations as conversations_module
from engine.bridge import CAPABILITIES, dispatch, make_handler
from engine.csnext_tools import execute_csnext_tool
from engine.projects import create_project, get_project
from engine.workspaces import WorkspaceError, create_workspace, update_workspace_dna
from engine.conversations import (
    append_conversation_message, create_conversation, ensure_default_conversation,
    get_conversation, list_conversation_messages, list_conversations, delete_conversation,
    migrate_legacy_projects, update_conversation,
)


class ConversationPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": str(Path(self.temp.name) / "workspaces"),
        })
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_workspace_gets_one_dedicated_default_conversation(self):
        workspace = create_workspace("Conv Default")
        first = ensure_default_conversation(workspace["id"])
        second = ensure_default_conversation(workspace["id"])
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(first["kind"], "default")
        self.assertEqual(first["title"], "Percakapan Utama")
        listed = list_conversations(workspace["id"])
        self.assertEqual([item["id"] for item in listed], [first["id"]])
        self.assertTrue((Path(self.temp.name) / "workspaces" / workspace["id"] / "conversations" / first["id"] / "conversation.json").is_file())

    def test_conversations_are_isolated_between_workspaces(self):
        first_ws = create_workspace("Conv Alpha")
        second_ws = create_workspace("Conv Beta")
        alpha = create_conversation(first_ws["id"], "Alpha Talk", "Brief alpha")
        beta = create_conversation(second_ws["id"], "Beta Talk", "Brief beta")
        append_conversation_message(first_ws["id"], alpha["id"], "user", "Halo Alpha")
        append_conversation_message(second_ws["id"], beta["id"], "user", "Halo Beta")
        self.assertEqual(
            [item["content"] for item in list_conversation_messages(first_ws["id"], alpha["id"])["messages"]],
            ["Halo Alpha"],
        )
        self.assertEqual(
            [item["content"] for item in list_conversation_messages(second_ws["id"], beta["id"])["messages"]],
            ["Halo Beta"],
        )
        with self.assertRaises(WorkspaceError):
            get_conversation(first_ws["id"], beta["id"])
        with self.assertRaises(WorkspaceError):
            append_conversation_message(first_ws["id"], beta["id"], "user", "cross scope")
        self.assertEqual(get_conversation(second_ws["id"], beta["id"])["message_count"], 1)

    def test_messages_persist_sequence_pagination_and_validation(self):
        workspace = create_workspace("Conv Messages")
        conversation = ensure_default_conversation(workspace["id"])
        one = append_conversation_message(
            workspace["id"], conversation["id"], "user", "Rencanakan video",
            metadata={"source": "chat", "attachments": ["a.png"]},
        )
        two = append_conversation_message(
            workspace["id"], conversation["id"], "assistant", "Berikut konsepnya.",
            metadata={"tool_calls": 2},
        )
        three = append_conversation_message(
            workspace["id"], conversation["id"], "user", "Tampilkan versi terbaru.",
        )
        self.assertEqual((one["seq"], two["seq"], three["seq"]), (1, 2, 3))
        reopened = list_conversation_messages(workspace["id"], conversation["id"])
        self.assertEqual([m["role"] for m in reopened["messages"]], ["user", "assistant", "user"])
        self.assertEqual(reopened["messages"][0]["metadata"]["attachments"], ["a.png"])
        paged = list_conversation_messages(
            workspace["id"], conversation["id"], limit=1, since_seq=1,
        )
        self.assertEqual([m["seq"] for m in paged["messages"]], [2])
        self.assertEqual(paged["last_seq"], 2)
        tail = list_conversation_messages(
            workspace["id"], conversation["id"], limit=1, tail=True,
        )
        self.assertEqual([m["seq"] for m in tail["messages"]], [3])
        self.assertEqual(tail["last_seq"], 3)
        with self.assertRaises(WorkspaceError):
            append_conversation_message(workspace["id"], conversation["id"], "root", "no")
        with self.assertRaises(WorkspaceError):
            append_conversation_message(workspace["id"], conversation["id"], "user", "   ")
        with self.assertRaises(WorkspaceError):
            append_conversation_message(
                workspace["id"], conversation["id"], "user", "ok", metadata={"x": "y" * 20_000},
            )

    def test_update_conversation_keeps_backing_work_record_aligned(self):
        workspace = create_workspace("Conv Update")
        conversation = create_conversation(workspace["id"], "Awal", "Brief awal")
        updated = update_conversation(
            workspace["id"], conversation["id"], title="Judul Baru",
            brief="Brief baru", status="research", context={"platform": "blog"},
        )
        self.assertEqual(updated["title"], "Judul Baru")
        self.assertEqual(updated["status"], "research")
        self.assertEqual(updated["context"]["platform"], "blog")
        backing = get_project(workspace["id"], conversation["id"])
        self.assertEqual(backing["title"], "Judul Baru")
        self.assertEqual(backing["brief"], "Brief baru")
        self.assertEqual(backing["status"], "research")
        with self.assertRaises(WorkspaceError):
            update_conversation(workspace["id"], conversation["id"], status="published")


    def test_delete_conversation_removes_private_work_tree_and_preserves_workspace(self):
        workspace = create_workspace("Conv Delete")
        conversation = create_conversation(workspace["id"], "Delete Me", "Private work")
        append_conversation_message(workspace["id"], conversation["id"], "user", "Hapus seluruh percakapan")
        root = Path(self.temp.name) / "workspaces" / workspace["id"]
        conversation_dir = root / "conversations" / conversation["id"]
        project_dir = root / "projects" / conversation["id"]
        self.assertTrue(conversation_dir.is_dir())
        self.assertTrue(project_dir.is_dir())

        result = delete_conversation(workspace["id"], conversation["id"])

        self.assertEqual(result["deleted"], conversation["id"])
        self.assertFalse(conversation_dir.exists())
        self.assertFalse(project_dir.exists())
        with self.assertRaises(WorkspaceError):
            get_conversation(workspace["id"], conversation["id"])
        # Listing may provision a fresh default Conversation, but must not
        # resurrect the deleted ID or its history.
        listed = list_conversations(workspace["id"])
        self.assertNotIn(conversation["id"], [item["id"] for item in listed])
        self.assertTrue((root / "workspace.json").is_file() or root.is_dir())

    def test_delete_conversation_is_workspace_scoped(self):
        first = create_workspace("Conv Delete A")
        second = create_workspace("Conv Delete B")
        conversation = create_conversation(first["id"], "A only")
        with self.assertRaises(WorkspaceError):
            delete_conversation(second["id"], conversation["id"])
        self.assertEqual(get_conversation(first["id"], conversation["id"])["id"], conversation["id"])

    def test_legacy_projects_migrate_to_conversations_without_data_loss(self):
        workspace = create_workspace("Conv Legacy")
        legacy = create_project(workspace["id"], "Project Lama", "Brief lama")
        update_workspace_dna(workspace["id"], {"tone": "hangat"})
        migrated = migrate_legacy_projects(workspace["id"])
        self.assertEqual(migrated["migrated"], [legacy["id"]])
        conversation = get_conversation(workspace["id"], legacy["id"])
        self.assertEqual(conversation["id"], legacy["id"])
        self.assertEqual(conversation["title"], "Project Lama")
        self.assertEqual(conversation["migrated_from"], "legacy_project")
        again = migrate_legacy_projects(workspace["id"])
        self.assertEqual(again["migrated"], [])
        self.assertEqual(again["existing"], [legacy["id"]])
        # Underlying legacy record and Workspace DNA remain unchanged.
        self.assertEqual(get_project(workspace["id"], legacy["id"])["brief"], "Brief lama")
        from engine.workspaces import get_workspace
        self.assertEqual(get_workspace(workspace["id"])["dna"], {"tone": "hangat"})
        listed = list_conversations(workspace["id"])
        self.assertEqual([item["id"] for item in listed], [legacy["id"]])

    def test_legacy_projects_appear_when_listing_conversations(self):
        workspace = create_workspace("Conv Auto Legacy")
        legacy = create_project(workspace["id"], "Auto Lama")
        listed = list_conversations(workspace["id"])
        self.assertEqual([item["id"] for item in listed], [legacy["id"]])
        self.assertEqual(listed[0]["migrated_from"], "legacy_project")


class ConversationBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": str(Path(self.temp.name) / "workspaces"),
        })
        self.env.start()
        self.token = "test-token-that-is-long-enough-for-bridge"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.token))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.workspace = create_workspace("Conv Bridge")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.env.stop()
        self.temp.cleanup()

    def _post(self, path, payload, method="POST"):
        request = Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
            method=method,
        )
        try:
            with urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_bridge_actions_and_capabilities(self):
        self.assertIn("conversation.list", CAPABILITIES["domain_operations"])
        self.assertIn("conversation.message.append", CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["workspace_conversations"])
        created = dispatch("conversation.create", {
            "workspace_id": self.workspace["id"], "title": "Riset Pertama",
            "brief": "Cari sumber.",
        })
        listed = dispatch("conversation.list", {"workspace_id": self.workspace["id"]})
        self.assertEqual([item["id"] for item in listed["conversations"]], [created["id"]])
        message = dispatch("conversation.message.append", {
            "workspace_id": self.workspace["id"], "id": created["id"],
            "role": "user", "content": "Mulai riset", "metadata": {"channel": "chat"},
        })
        messages = dispatch("conversation.message.list", {
            "workspace_id": self.workspace["id"], "id": created["id"],
        })
        self.assertEqual(messages["messages"][0]["id"], message["id"])
        fetched = dispatch("conversation.get", {
            "workspace_id": self.workspace["id"], "id": created["id"],
        })
        self.assertEqual(fetched["message_count"], 1)

    def test_http_bridge_conversation_actions(self):
        status, response = self._post("/v1/execute", {
            "action": "conversation.create",
            "input": {
                "workspace_id": self.workspace["id"],
                "title": "Rute HTTP", "brief": "Brief",
            },
        })
        self.assertEqual(status, 200, response)
        conversation_id = response["data"]["id"]
        status, response = self._post("/v1/execute", {
            "action": "conversation.message.append",
            "input": {
                "workspace_id": self.workspace["id"], "id": conversation_id,
                "role": "user", "content": "Halo dari HTTP",
            },
        })
        self.assertEqual(status, 200, response)
        status, listed = self._post("/v1/execute", {
            "action": "conversation.message.list",
            "input": {"workspace_id": self.workspace["id"], "id": conversation_id},
        })
        self.assertEqual(status, 200, listed)
        self.assertEqual(listed["data"]["messages"][0]["content"], "Halo dari HTTP")
        status, patched = self._post("/v1/execute", {
            "action": "conversation.update",
            "input": {
                "workspace_id": self.workspace["id"], "id": conversation_id,
                "title": "Judul Baru", "status": "concept",
            },
        })
        self.assertEqual(status, 200, patched)
        self.assertEqual(patched["data"]["title"], "Judul Baru")
        self.assertEqual(patched["data"]["status"], "concept")

    def test_js_bridge_exposes_conversation_routes(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / "android/app/src/main/assets/studio-bridge.js").read_text(encoding="utf-8")
        self.assertTrue("csNextConversationsMatch" in source)
        self.assertTrue("operation: 'list_conversations'" in source)
        self.assertTrue("operation: 'append_conversation_message'" in source)
        self.assertTrue("operation: 'list_conversation_outputs'" in source)

    def test_csnext_tool_conversation_operations_and_scope_alias(self):
        created = json.loads(execute_csnext_tool({
            "operation": "create_conversation",
            "workspace_id": self.workspace["id"],
            "title": "Tool Conversation",
            "brief": "Dari tool",
        }))
        listed = json.loads(execute_csnext_tool({
            "operation": "list_conversations",
            "workspace_id": self.workspace["id"],
        }))
        self.assertIn(created["id"], [item["id"] for item in listed["conversations"]])
        appended = json.loads(execute_csnext_tool({
            "operation": "append_conversation_message",
            "workspace_id": self.workspace["id"],
            "conversation_id": created["id"],
            "role": "assistant",
            "content": "Catatan agen",
        }))
        self.assertEqual(appended["seq"], 1)
        # Domain operations accept conversation_id as the user-facing work id.
        with patch.dict(os.environ, {
            "CSNEXT_ACTIVE_WORKSPACE_ID": self.workspace["id"],
            "CSNEXT_ACTIVE_CONVERSATION_ID": created["id"],
        }):
            research = json.loads(execute_csnext_tool({
                "operation": "list_research",
            }))
        self.assertEqual(research["research"], [])


if __name__ == "__main__":
    unittest.main()
