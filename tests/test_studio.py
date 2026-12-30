"""Tests for Conversation-bound editing sessions, legacy migration and rendering."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from engine import studio
from engine.asset_records import import_asset, list_assets
from engine.bridge import CAPABILITIES, dispatch, make_handler
from engine.content import create_content
from engine.conversations import create_conversation, ensure_default_conversation
from engine.editing import create_edit_project, get_edit_project
from engine.workspaces import create_workspace, list_workspaces


class StudioBase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": str(self.base / "workspaces"),
            "CSNEXT_STUDIO_DIR": str(self.base / "studio"),
            "CSNEXT_DATA_DIR": str(self.base / "data"),
            "CSNEXT_IMPORT_DIR": str(self.base / "incoming"),
            "CSNEXT_STUDIO_IMPORT_DIR": str(self.base / "incoming"),
        })
        self.env.start()
        (self.base / "incoming").mkdir(parents=True)
        self.ffmpeg = os.environ.get("CSNEXT_FFMPEG") or shutil.which("ffmpeg")
        self.ffprobe = os.environ.get("CSNEXT_FFPROBE") or shutil.which("ffprobe")
        if self.ffmpeg and self.ffprobe:
            os.environ["CSNEXT_FFMPEG"] = self.ffmpeg
            os.environ["CSNEXT_FFPROBE"] = self.ffprobe

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def _make_image(self, name="still.png", color="blue"):
        if not self.ffmpeg:
            self.skipTest("FFmpeg nyata tidak tersedia di lingkungan ini")
        path = self.base / name
        subprocess.run([
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"color=c={color}:s=160x90", "-frames:v", "1", str(path),
        ], check=True, timeout=60)
        return path


class StudioSessionTests(StudioBase):
    def test_session_is_isolated_from_workspace_listing_and_persists(self):
        workspace = create_workspace("Real Workspace")
        session = studio.create_studio_session("Edit Mandiri", "Mulai dari nol")
        self.assertEqual(session["status"], "active")
        self.assertEqual([item["id"] for item in list_workspaces()], [workspace["id"]])
        listed = studio.list_studio_sessions()
        self.assertEqual([item["id"] for item in listed], [session["id"]])
        fetched = studio.get_studio_session(session["id"])
        self.assertEqual(fetched["title"], "Edit Mandiri")
        updated = studio.update_studio_session(session["id"], title="Edit Baru", status="archived")
        self.assertEqual(updated["title"], "Edit Baru")
        self.assertEqual(updated["status"], "archived")
        with self.assertRaises(Exception):
            studio.get_studio_session("not-a-uuid")

    def test_conversation_bound_session_uses_workspace_assets_and_timeline_in_place(self):
        workspace = create_workspace("Integrated Workspace")
        conversation = create_conversation(workspace["id"], "Integrated Conversation", "Brief produksi")
        composition = create_edit_project(workspace["id"], conversation["id"], "Timeline Asli", {
            "deliverable_type": "video",
            "tracks": [],
        })

        session = studio.bind_studio_session_to_conversation(workspace["id"], conversation["id"])
        again = studio.bind_studio_session_to_conversation(workspace["id"], conversation["id"])

        self.assertEqual(session["id"], again["id"])
        self.assertEqual(session["backing_scope"], "conversation")
        self.assertEqual(session["backing_workspace_id"], workspace["id"])
        self.assertEqual(session["backing_project_id"], conversation["id"])
        source_image = self._make_image("conversation-source.png", "purple")
        imported = import_asset(
            workspace["id"], conversation["id"], str(source_image),
            "Aset Conversation", asset_type="image",
        )
        staged_upload = self.base / "incoming" / "picker-upload.png"
        shutil.copy2(source_image, staged_upload)
        from engine.csnext_api import _internal_import_conversation_media, _internal_studio_asset_path

        upload_result = _internal_import_conversation_media({
            "workspace_id": workspace["id"],
            "conversation_id": conversation["id"],
            "source_path": str(staged_upload),
            "title": "Media dari picker",
            "asset_type": "image",
        })
        self.assertEqual(upload_result["session_id"], session["id"])
        self.assertIn(
            upload_result["asset"]["id"],
            [item["id"] for item in studio.list_studio_assets(session["id"])],
        )

        resolved = _internal_studio_asset_path({
            "studio_id": session["id"],
            "asset_id": imported["id"],
        })
        self.assertTrue(Path(resolved["path"]).is_file())
        self.assertIn("workspaces", resolved["path"])
        self.assertEqual(
            [item["id"] for item in studio.list_studio_compositions(session["id"])],
            [composition["id"]],
        )
        created = studio.create_studio_composition(session["id"], "Edit Terintegrasi")
        self.assertEqual(created["title"], "Edit Terintegrasi")
        self.assertEqual(
            {item["id"] for item in studio.list_studio_compositions(session["id"])},
            {composition["id"], created["id"]},
        )

        bound = dispatch("studio.session.bind_conversation", {
            "workspace_id": workspace["id"],
            "conversation_id": conversation["id"],
        })
        self.assertEqual(bound["id"], session["id"])
        from engine.csnext_tools import execute_csnext_tool

        api_bound = json.loads(execute_csnext_tool({
            "operation": "bind_studio_session_to_conversation",
            "workspace_id": workspace["id"],
            "conversation_id": conversation["id"],
        }))
        self.assertEqual(api_bound["id"], session["id"])

    def test_editing_chat_persists_and_validates(self):
        session = studio.create_studio_session("Studio Chat")
        first = studio.append_studio_message(session["id"], "user", "Potong klip pertama", {"source": "chat"})
        second = studio.append_studio_message(session["id"], "assistant", "Klip dipotong.")
        listed = studio.list_studio_messages(session["id"])
        self.assertEqual([item["seq"] for item in listed["messages"]], [1, 2])
        self.assertEqual(listed["messages"][0]["metadata"]["source"], "chat")
        paged = studio.list_studio_messages(session["id"], limit=1, since_seq=first["id"] and 1)
        self.assertEqual([item["seq"] for item in paged["messages"]], [2])
        self.assertEqual(studio.get_studio_session(session["id"])["message_count"], 2)
        with self.assertRaises(Exception):
            studio.append_studio_message(session["id"], "root", "no")
        with self.assertRaises(Exception):
            studio.append_studio_message(session["id"], "user", "")

    def test_transfer_copies_assets_and_compositions_with_provenance(self):
        workspace = create_workspace("Transfer WS")
        conversation = create_conversation(workspace["id"], "Transfer Conv", "Brief")
        source_image = self._make_image("source.png", "red")
        asset = import_asset(
            workspace["id"], conversation["id"], str(source_image), "Sumber Merah", asset_type="image",
        )
        edit = create_edit_project(workspace["id"], conversation["id"], "Master Edit", {
            "deliverable_type": "image",
            "settings": {"width": 160, "height": 90},
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [{
                    "clip_type": "image", "asset_id": asset["id"],
                    "start_ms": 0, "duration_ms": 1000,
                }],
            }],
        })
        content = create_content(
            workspace["id"], conversation["id"], "Naskah", content_type="article",
            body="Isi naskah", status="draft",
        )
        from engine.csnext_tools import execute_csnext_tool
        outputs = json.loads(execute_csnext_tool({
            "operation": "list_conversation_outputs",
            "workspace_id": workspace["id"], "conversation_id": conversation["id"],
        }))
        self.assertEqual([item["id"] for item in outputs["assets"]], [asset["id"]])
        self.assertEqual([item["id"] for item in outputs["compositions"]], [edit["id"]])
        self.assertEqual([item["id"] for item in outputs["content"]], [content["id"]])
        session = studio.transfer_from_workspace(
            workspace["id"], conversation["id"],
            title="Transfer Studio", asset_ids=[asset["id"]],
            edit_ids=[edit["id"]], content_ids=[content["id"]],
        )
        self.assertEqual(session["source_workspace_id"], workspace["id"])
        self.assertEqual(session["source_conversation_id"], conversation["id"])
        self.assertEqual(session["source_title"], "Transfer Conv")
        assets = studio.list_studio_assets(session["id"])
        self.assertEqual(len(assets), 1)
        copied_asset = assets[0]
        self.assertNotEqual(copied_asset["id"], asset["id"])
        self.assertEqual(copied_asset["title"], "Sumber Merah")
        compositions = studio.list_studio_compositions(session["id"])
        self.assertEqual(len(compositions), 1)
        copied_comp = compositions[0]
        self.assertEqual(copied_comp["title"], "Master Edit")
        clip = copied_comp["data"]["tracks"][0]["clips"][0]
        self.assertEqual(clip["asset_id"], copied_asset["id"])
        self.assertNotEqual(clip["asset_id"], asset["id"])
        # Source Workspace records remain unchanged.
        self.assertEqual(
            get_edit_project(workspace["id"], conversation["id"], edit["id"])["data"]["tracks"][0]["clips"][0]["asset_id"],
            asset["id"],
        )
        self.assertEqual(len(list_assets(workspace["id"], conversation["id"])), 1)
        source_types = {item["source_type"] for item in session["provenance"]}
        self.assertEqual(source_types, {"asset", "composition", "content"})
        self.assertEqual(session["transferred_content"][0]["body"], "Isi naskah")
        with self.assertRaises(Exception):
            studio.transfer_from_workspace(workspace["id"], conversation["id"])

    def test_transfer_rejects_assets_from_another_conversation(self):
        workspace = create_workspace("Transfer Scope")
        first = create_conversation(workspace["id"], "Pertama")
        second = create_conversation(workspace["id"], "Kedua")
        source_image = self._make_image("scope.png", "green")
        asset = import_asset(workspace["id"], first["id"], str(source_image), "Scope", asset_type="image")
        with self.assertRaises(Exception):
            studio.transfer_from_workspace(
                workspace["id"], second["id"], asset_ids=[asset["id"]],
            )


class StudioEditingTests(StudioBase):
    def _session_with_image(self):
        session = studio.create_studio_session("Edit Image Studio")
        incoming = self._make_image("incoming.png", "blue")
        staged = self.base / "incoming" / incoming.name
        staged.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(str(incoming), str(staged))
        asset = studio.import_studio_asset(
            session["id"], str(staged), "Gambar Masuk", asset_type="image",
            allowed_root=str(self.base / "incoming"),
        )
        return session, asset

    def test_import_rejects_path_outside_staging_dir(self):
        session = studio.create_studio_session("Import Guard")
        outside = self._make_image("outside.png", "white")
        with self.assertRaises(Exception):
            studio.import_studio_asset(
                session["id"], str(outside), "Outside", asset_type="image",
                allowed_root=str(self.base / "incoming"),
            )

    def test_independent_composition_edit_revisions_captions_and_render(self):
        session, asset = self._session_with_image()
        composition = studio.create_studio_composition(session["id"], "Komposisi", {
            "deliverable_type": "image",
            "settings": {"width": 160, "height": 90},
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [{
                    "clip_type": "image", "asset_id": asset["id"],
                    "start_ms": 0, "duration_ms": 2000,
                }],
            }],
        })
        self.assertEqual(composition["revision"], 1)
        track_id = composition["data"]["tracks"][0]["id"]
        clip_id = composition["data"]["tracks"][0]["clips"][0]["id"]
        # Add a text overlay track and clip; caption generation needs text or script.
        with_text = studio.update_studio_composition(session["id"], composition["id"], data={
            "deliverable_type": "image",
            "settings": {"width": 160, "height": 90},
            "tracks": [
                {
                    "name": "Visual", "track_type": "video",
                    "clips": [{
                        "clip_type": "image", "asset_id": asset["id"],
                        "start_ms": 0, "duration_ms": 2000,
                    }],
                },
                {
                    "name": "Teks", "track_type": "text", "order": 1,
                    "clips": [{
                        "clip_type": "text", "start_ms": 0, "duration_ms": 1500,
                        "properties": {"text": "Halo Studio"},
                    }],
                },
            ],
        })
        self.assertEqual(with_text["revision"], 2)
        captions = studio.generate_studio_captions(session["id"], composition["id"], max_chars=30)
        self.assertGreaterEqual(captions["caption_count"], 1)
        listed = studio.list_studio_captions(session["id"], composition["id"])
        self.assertGreaterEqual(listed["caption_count"], 1)
        srt = studio.export_studio_srt(session["id"], composition["id"])
        self.assertGreaterEqual(srt["cue_count"], 1)
        revisions = studio.list_studio_composition_revisions(session["id"], composition["id"])
        self.assertGreaterEqual(len(revisions), 2)
        # Render the current image composition to a real PNG output asset.
        rendered = studio.render_studio_composition(session["id"], composition["id"])
        self.assertTrue(rendered.get("output", {}).get("asset_id"))
        self.assertTrue(rendered.get("qc", {}).get("passed"))
        verified = studio.verify_studio_render(session["id"], rendered["id"])
        self.assertTrue(verified["verified"])
        stream, asset_record = studio.open_studio_asset_stream(
            session["id"], rendered["output"]["asset_id"],
        )
        with stream:
            data = stream.read()
        self.assertTrue(asset_record["asset_type"] in {"image", "video"})
        if asset_record["file_name"].endswith(".png"):
            self.assertTrue(data.startswith(b"\x89PNG"))
        # Restore an earlier revision and confirm non-destructive history.
        restored = studio.restore_studio_composition_revision(session["id"], composition["id"], 1)
        self.assertEqual(restored["revision"], len(revisions) + 1)

    def test_clip_operations_on_studio_composition(self):
        session, asset = self._session_with_image()
        composition = studio.create_studio_composition(session["id"], "Ops", {
            "deliverable_type": "image",
            "settings": {"width": 160, "height": 90},
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [{
                    "clip_type": "image", "asset_id": asset["id"],
                    "start_ms": 0, "duration_ms": 2000,
                }],
            }],
        })
        track_id = composition["data"]["tracks"][0]["id"]
        clip_id = composition["data"]["tracks"][0]["clips"][0]["id"]
        split = studio.split_studio_clip(session["id"], composition["id"], track_id, clip_id, 1000)
        self.assertEqual(len(split["data"]["tracks"][0]["clips"]), 2)
        trimmed = studio.trim_studio_clip(
            session["id"], composition["id"], track_id, clip_id, duration_ms=800,
        )
        self.assertEqual(trimmed["data"]["tracks"][0]["clips"][0]["duration_ms"], 800)
        moved = studio.move_studio_clip(
            session["id"], composition["id"], track_id, clip_id, position=0,
        )
        self.assertEqual(moved["data"]["tracks"][0]["clips"][0]["clip_id"] if "clip_id" in moved["data"]["tracks"][0]["clips"][0] else moved["data"]["tracks"][0]["clips"][0]["id"], clip_id)
        removed = studio.remove_studio_clip(session["id"], composition["id"], track_id, clip_id)
        self.assertEqual(len(removed["data"]["tracks"][0]["clips"]), 1)


class StudioBridgeTests(StudioBase):
    def setUp(self):
        super().setUp()
        self.token = "test-token-that-is-long-enough-for-bridge"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.token))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"
        self.workspace = create_workspace("Bridge Studio WS")
        self.conversation = ensure_default_conversation(self.workspace["id"])

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        super().tearDown()

    def test_bridge_actions_and_capabilities(self):
        for action in ("studio.session.bind_conversation", "studio.session.list",
                       "studio.composition.create", "studio.render.timeline"):
            self.assertIn(action, CAPABILITIES["domain_operations"])
        for action in ("studio.session.create", "studio.transfer",
                       "studio.chat.message.append", "studio.chat.turn"):
            self.assertNotIn(action, CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["conversation_bound_studio"])
        self.assertFalse(CAPABILITIES["implemented"]["standalone_studio_product_surface"])
        self.assertFalse(CAPABILITIES["implemented"]["studio_workspace_transfer"])
        session = dispatch("studio.session.create", {"title": "Bridge Studio"})
        listed = dispatch("studio.session.list", {})
        self.assertEqual([item["id"] for item in listed["sessions"]], [session["id"]])
        message = dispatch("studio.chat.message.append", {
            "studio_id": session["id"], "role": "user", "content": "Mulai edit",
        })
        messages = dispatch("studio.chat.message.list", {"studio_id": session["id"]})
        self.assertEqual(messages["messages"][0]["id"], message["id"])
        dispatch("studio.session.update", {
            "studio_id": session["id"], "description": "Diperbarui",
        })
        fetched = dispatch("studio.session.get", {"studio_id": session["id"]})
        self.assertEqual(fetched["description"], "Diperbarui")

    def test_csnext_tool_studio_operations_and_internal_stream_path(self):
        from engine.csnext_tools import execute_csnext_tool
        created = json.loads(execute_csnext_tool({
            "operation": "create_studio_session", "title": "Tool Studio",
        }))
        studio_id = created["id"]
        listed = json.loads(execute_csnext_tool({"operation": "list_studio_sessions"}))
        self.assertIn(studio_id, [item["id"] for item in listed["sessions"]])
        message = json.loads(execute_csnext_tool({
            "operation": "append_studio_message", "studio_id": studio_id,
            "role": "assistant", "content": "Siap mengedit",
        }))
        self.assertEqual(message["seq"], 1)
        composition = json.loads(execute_csnext_tool({
            "operation": "create_studio_composition", "studio_id": studio_id,
            "title": "Komposisi Tool",
            "data": {"deliverable_type": "image", "settings": {"width": 160, "height": 90}, "tracks": []},
        }))
        added = json.loads(execute_csnext_tool({
            "operation": "studio_composition_action", "studio_id": studio_id,
            "composition_id": composition["id"], "studio_action": "track.add",
            "name": "Visual", "track_type": "video",
        }))
        self.assertEqual(added["data"]["tracks"][0]["name"], "Visual")
        incoming = self._make_image("tool-studio.png", "purple")
        (self.base / "incoming").mkdir(parents=True, exist_ok=True)
        import shutil
        source = self.base / "incoming" / incoming.name
        shutil.copy(str(incoming), str(source))
        asset = dispatch("studio.asset.import", {
            "studio_id": studio_id, "source_path": str(source),
            "title": "Tool Asset", "asset_type": "image",
        })
        clip = json.loads(execute_csnext_tool({
            "operation": "studio_composition_action", "studio_id": studio_id,
            "composition_id": composition["id"], "studio_action": "clip.add",
            "track_id": added["data"]["tracks"][0]["id"], "clip_type": "image",
            "asset_id": asset["id"], "duration_ms": 2000,
            "transition_in": {"type": "fade", "duration_ms": 250},
        }))
        clip_id = clip["data"]["tracks"][0]["clips"][0]["id"]
        updated_clip = json.loads(execute_csnext_tool({
            "operation": "studio_composition_action", "studio_id": studio_id,
            "composition_id": composition["id"], "studio_action": "clip.update",
            "track_id": added["data"]["tracks"][0]["id"], "clip_id": clip_id,
            "transition_out": {"type": "wipeleft", "duration_ms": 300},
        }))
        saved_clip = updated_clip["data"]["tracks"][0]["clips"][0]
        self.assertEqual(saved_clip["transition_in"]["type"], "fade")
        self.assertEqual(saved_clip["transition_out"]["type"], "wipeleft")
        from engine.csnext_api import _internal_studio_asset_path
        info = _internal_studio_asset_path({"studio_id": studio_id, "asset_id": asset["id"]})
        self.assertTrue(info["path"].endswith(".png"))
        candidate = Path(info["path"])
        resolved = candidate.resolve() if candidate.is_absolute() else (self.base / "data" / candidate).resolve()
        self.assertTrue(resolved.is_file())

    def test_download_endpoint_serves_studio_asset_with_auth(self):
        session = dispatch("studio.session.create", {"title": "Unduh Studio"})
        incoming = self._make_image("download.png", "yellow")
        (self.base / "incoming").mkdir(exist_ok=True)
        import shutil
        shutil.copy(str(incoming), str(self.base / "incoming" / "download.png"))
        asset = dispatch("studio.asset.import", {
            "studio_id": session["id"], "source_path": str(self.base / "incoming" / "download.png"),
            "title": "Unduh", "asset_type": "image",
        })
        query = urlencode({"studio_id": session["id"], "asset_id": asset["id"]})
        request = Request(
            self.base_url + "/v1/studio/media/download?" + query,
            headers={"Authorization": f"Bearer {self.token}"},
        )
        with urlopen(request, timeout=10) as response:
            self.assertEqual(response.status, 200)
            data = response.read()
        self.assertEqual(data[:4], b"\x89PNG")
        unauth = Request(self.base_url + "/v1/studio/media/download?" + query)
        with self.assertRaises(HTTPError) as raised:
            urlopen(unauth, timeout=10)
        self.assertEqual(raised.exception.code, 401)


class StudioChatAgentTests(StudioBase):
    def test_studio_chat_uses_scoped_tools_and_persists_tool_steps(self):
        from engine import llm_hub

        session = studio.create_studio_session("Tool-enabled Studio")
        mocked_result = {
            "content": "Clip berhasil dipisah.",
            "provider": "openrouter",
            "model": "test-model",
            "tool_steps": ['studio_workspace: {"status":"ok","action":"clip.split"}'],
        }
        with patch("engine.provider_config.load_config", return_value={}), \
             patch("engine.task_router.classify_task", return_value={"requires_tools": True}), \
             patch("engine.llm_hub.direct_chat", return_value=mocked_result) as direct_chat:
            result = studio.studio_chat_turn(
                session["id"], "Pisahkan clip ini di tengah.", provider="openrouter", model="test-model",
            )

        kwargs = direct_chat.call_args.kwargs
        self.assertTrue(kwargs["tools"])
        self.assertTrue(kwargs["required_tool_call"])
        self.assertEqual(kwargs["tool_schemas"], llm_hub.STUDIO_TOOL_SCHEMAS)
        self.assertIn(session["id"], direct_chat.call_args.args[2]["system"])
        operations = kwargs["tool_schemas"][0]["function"]["parameters"]["properties"]["operation"]["enum"]
        self.assertIn("studio_composition_action", operations)
        self.assertIn("studio_render_media", operations)
        self.assertNotIn("create_workspace", operations)
        self.assertEqual(result["tool_steps"], mocked_result["tool_steps"])

        messages = studio.list_studio_messages(session["id"])["messages"]
        self.assertEqual(messages[-1]["metadata"]["tool_steps"], mocked_result["tool_steps"])
        self.assertEqual(messages[-1]["metadata"]["tool_count"], 1)

    def test_studio_tool_schema_rejects_workspace_mutations(self):
        from engine import llm_hub

        with self.assertRaises(llm_hub.HubError):
            llm_hub._validate_tool_call_arguments(
                {"operation": "create_workspace", "studio_id": "studio-1"},
                "test-provider",
                "studio_workspace",
                tool_schemas=llm_hub.STUDIO_TOOL_SCHEMAS,
            )


if __name__ == "__main__":
    unittest.main()
