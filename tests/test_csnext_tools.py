import json
import os
import tempfile
import unittest
from unittest.mock import patch

from engine.csnext_tools import execute_csnext_tool
from engine.llm_hub import TOOL_SCHEMAS


class CsNextChatDomainToolTests(unittest.TestCase):
    def test_workspace_and_conversation_operations_are_scoped(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSNEXT_WORKSPACES_DIR": root}
        ):
            created = json.loads(execute_csnext_tool({
                "operation": "create_workspace",
                "name": "Studio Test",
                "description": "Test workspace",
                "dna": {"voice": "clear"},
            }))
            workspace_id = created["id"]

            listed = json.loads(execute_csnext_tool({
                "operation": "list_workspaces",
            }))
            self.assertEqual(len(listed["workspaces"]), 1)
            self.assertEqual(listed["workspaces"][0]["id"], workspace_id)

            project = json.loads(execute_csnext_tool({
                "operation": "create_conversation",
                "workspace_id": workspace_id,
                "title": "Launch Short",
                "brief": "Original short-form content",
            }))
            project_id = project["id"]

            projects = json.loads(execute_csnext_tool({
                "operation": "list_conversations",
                "workspace_id": workspace_id,
            }))
            self.assertEqual([item["id"] for item in projects["conversations"]], [project_id])

            fetched = json.loads(execute_csnext_tool({
                "operation": "get_conversation",
                "workspace_id": workspace_id,
                "conversation_id": project_id,
            }))
            self.assertEqual(fetched["title"], "Launch Short")

    def test_public_tool_contract_uses_only_conversation_scope(self):
        schema = next(item for item in TOOL_SCHEMAS if item.get("function", {}).get("name") == "csnext_workspace")["function"]["parameters"]
        properties = schema["properties"]
        operations = set(properties["operation"]["enum"])
        self.assertIn("create_conversation", operations)
        self.assertIn("list_conversations", operations)
        self.assertTrue({"list_projects", "create_project", "get_project", "update_project"}.isdisjoint(operations))
        self.assertNotIn("project_id", properties)
        self.assertNotIn("project_title", properties)
        self.assertIn("conversation_id", properties)
        self.assertNotIn("creative_overrides", properties)

    def test_legacy_project_operation_alias_creates_a_conversation(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": root}):
            workspace = json.loads(execute_csnext_tool({"operation": "create_workspace", "name": "Legacy Alias"}))
            created = json.loads(execute_csnext_tool({"operation": "create_project", "workspace_id": workspace["id"], "title": "Mapped Conversation"}))
            self.assertEqual(created["title"], "Mapped Conversation")
            self.assertNotIn("project_id", created)
            listed = json.loads(execute_csnext_tool({"operation": "list_conversations", "workspace_id": workspace["id"]}))
            self.assertEqual([item["id"] for item in listed["conversations"]], [created["id"]])

    def test_conversation_message_tool_forwards_tail_pagination(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSNEXT_WORKSPACES_DIR": root}
        ):
            workspace = json.loads(execute_csnext_tool({
                "operation": "create_workspace", "name": "Transcript Preview"
            }))
            conversation = json.loads(execute_csnext_tool({
                "operation": "create_conversation",
                "workspace_id": workspace["id"],
                "title": "Latest messages",
            }))
            for content in ("Pesan awal", "Balasan AI", "Pesan terbaru"):
                execute_csnext_tool({
                    "operation": "append_conversation_message",
                    "workspace_id": workspace["id"],
                    "conversation_id": conversation["id"],
                    "role": "user",
                    "content": content,
                })
            latest = json.loads(execute_csnext_tool({
                "operation": "list_conversation_messages",
                "workspace_id": workspace["id"],
                "conversation_id": conversation["id"],
                "limit": 1,
                "tail": True,
            }))
            self.assertEqual([item["content"] for item in latest["messages"]], ["Pesan terbaru"])

    def test_active_workspace_name_resolves_without_exposing_paths(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSNEXT_WORKSPACES_DIR": root, "CONTENTSTUDIO_ROOT": root}
        ):
            created = json.loads(execute_csnext_tool({
                "operation": "create_workspace",
                "name": "Active Studio",
            }))
            fetched = json.loads(execute_csnext_tool({
                "operation": "get_workspace",
            }, active_workspace="Active Studio"))
            self.assertEqual(fetched["id"], created["id"])
            self.assertNotIn(root, json.dumps(fetched))

    def test_agent_context_is_bounded_valid_json_and_not_duplicated(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSNEXT_WORKSPACES_DIR": root}
        ):
            workspace = json.loads(execute_csnext_tool({
                "operation": "create_workspace",
                "name": "Context Studio",
                "dna": {"identity": "Independent educational studio"},
            }))
            project = json.loads(execute_csnext_tool({
                "operation": "create_project",
                "workspace_id": workspace["id"],
                "title": "Context test",
                "brief": "Create an original short video",
            }))
            context = json.loads(execute_csnext_tool({
                "operation": "get_agent_context",
                "workspace_id": workspace["id"],
                "project_id": project["id"],
                "current_instruction": "Develop an original concept",
            }))
            self.assertIn("system_prompt", context)
            self.assertNotIn("context", context)
            self.assertIn(workspace["id"], context["system_prompt"])
            self.assertIn(project["id"], context["system_prompt"])

    def test_selected_workspace_and_conversation_are_enforced_as_tool_scope(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSNEXT_WORKSPACES_DIR": root}
        ):
            first = json.loads(execute_csnext_tool({
                "operation": "create_workspace", "name": "Selected Workspace"
            }))
            first_project = json.loads(execute_csnext_tool({
                "operation": "create_project", "workspace_id": first["id"], "title": "Selected Project"
            }))
            other = json.loads(execute_csnext_tool({
                "operation": "create_workspace", "name": "Other Workspace"
            }))
            other_project = json.loads(execute_csnext_tool({
                "operation": "create_project", "workspace_id": other["id"], "title": "Other Project"
            }))
            with patch.dict(os.environ, {
                "CSNEXT_ACTIVE_WORKSPACE_ID": first["id"],
                "CSNEXT_ACTIVE_CONVERSATION_ID": first_project["id"],
            }):
                context = json.loads(execute_csnext_tool({
                    "operation": "get_agent_context",
                    "current_instruction": "Use the selected project.",
                }))
                self.assertEqual(context["workspace_id"], first["id"])
                self.assertEqual(context["project_id"], first_project["id"])
                self.assertIn(first["id"], context["system_prompt"])
                self.assertIn(first_project["id"], context["system_prompt"])
                with self.assertRaisesRegex(PermissionError, "Workspace ID berbeda"):
                    execute_csnext_tool({
                        "operation": "get_workspace", "workspace_id": other["id"]
                    })
                with self.assertRaisesRegex(PermissionError, "Conversation ID berbeda"):
                    execute_csnext_tool({
                        "operation": "get_project", "workspace_id": first["id"],
                        "project_id": other_project["id"],
                    })

    def test_workspace_and_conversation_creation_rejects_workspace_dna_override(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSNEXT_WORKSPACES_DIR": root}
        ):
            with self.assertRaisesRegex(ValueError, "dna harus berupa objek"):
                execute_csnext_tool({
                    "operation": "create_workspace",
                    "name": "Invalid DNA",
                    "dna": ["not", "an", "object"],
                })
            workspace = json.loads(execute_csnext_tool({
                "operation": "create_workspace",
                "name": "Valid Workspace",
            }))
            with self.assertRaisesRegex(ValueError, "creative_overrides harus berupa objek"):
                execute_csnext_tool({
                    "operation": "create_project",
                    "workspace_id": workspace["id"],
                    "title": "Invalid Project",
                    "creative_overrides": ["not", "an", "object"],
                })

    def test_content_approval_requires_explicit_confirmation(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSNEXT_WORKSPACES_DIR": root}
        ):
            workspace = json.loads(execute_csnext_tool({
                "operation": "create_workspace", "name": "Approval Studio"
            }))
            project = json.loads(execute_csnext_tool({
                "operation": "create_project",
                "workspace_id": workspace["id"],
                "title": "Approval test",
            }))
            content = json.loads(execute_csnext_tool({
                "operation": "create_content",
                "workspace_id": workspace["id"],
                "project_id": project["id"],
                "title": "Draft",
                "content_type": "article",
                "body": "Draft body",
            }))
            with self.assertRaisesRegex(PermissionError, "aksi UI"):
                execute_csnext_tool({
                    "operation": "update_content",
                    "workspace_id": workspace["id"],
                    "project_id": project["id"],
                    "content_id": content["id"],
                    "content_status": "approved",
                })
            # A model-supplied approval flag is not trusted either.
            with self.assertRaisesRegex(PermissionError, "aksi UI"):
                execute_csnext_tool({
                    "operation": "update_content",
                    "workspace_id": workspace["id"],
                    "project_id": project["id"],
                    "content_id": content["id"],
                    "content_status": "approved",
                    "approval_confirmed": True,
                })

    def test_agent_cannot_mutate_workspace_dna_directly(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSNEXT_WORKSPACES_DIR": root}
        ):
            workspace = json.loads(execute_csnext_tool({
                "operation": "create_workspace", "name": "DNA Protection Studio",
                "dna": {"identity": "Original identity"},
            }))
            for operation, payload in (
                ("update_workspace_dna", {"dna": {"identity": "Changed"}}),
                ("patch_workspace_dna", {"patch": {"identity": "Changed"}}),
            ):
                with self.assertRaisesRegex(PermissionError, "aksi UI Workspace"):
                    execute_csnext_tool({
                        "operation": operation,
                        "workspace_id": workspace["id"],
                        **payload,
                    })
            current = json.loads(execute_csnext_tool({
                "operation": "get_workspace", "workspace_id": workspace["id"],
            }))
            self.assertEqual(current["dna"]["identity"], "Original identity")

    def test_research_discovery_is_exposed_through_allowlisted_tool(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSNEXT_WORKSPACES_DIR": root}
        ):
            workspace = json.loads(execute_csnext_tool({
                "operation": "create_workspace", "name": "Research Studio"
            }))
            with patch(
                "engine.research_discovery.search_public_sources",
                return_value={"results": [{"title": "Primary source", "url": "https://example.org"}]},
            ) as search:
                result = json.loads(execute_csnext_tool({
                    "operation": "discover_sources",
                    "workspace_id": workspace["id"],
                    "query": "research topic",
                    "search_provider": "wikipedia",
                    "limit": 5,
                }))
            self.assertEqual(result["results"][0]["title"], "Primary source")
            search.assert_called_once()

    def test_source_capture_creates_reference_with_provenance(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSNEXT_WORKSPACES_DIR": root}
        ):
            workspace = json.loads(execute_csnext_tool({
                "operation": "create_workspace", "name": "Capture Studio"
            }))
            project = json.loads(execute_csnext_tool({
                "operation": "create_project",
                "workspace_id": workspace["id"],
                "title": "Source review",
            }))
            capture = {
                "capture_state": "captured",
                "captured_at": "2026-12-29T00:00:00Z",
                "content_type": "text/html",
                "final_url": "https://example.org/article",
                "text_sha256": "abc123",
                "text": "Captured primary source text.",
                "http_status": 200,
                "body_bytes": 128,
                "verification_state": "captured",
            }
            with patch("engine.source_capture.capture_source", return_value=capture):
                result = json.loads(execute_csnext_tool({
                    "operation": "capture_reference",
                    "workspace_id": workspace["id"],
                    "project_id": project["id"],
                    "source_url": "https://example.org/article",
                    "title": "Primary source",
                }))
            self.assertEqual(result["capture"]["sha256"], "abc123")
            self.assertEqual(result["capture"]["text_excerpt"], "Captured primary source text.")
            self.assertEqual(result["reference"]["analysis"]["capture_status"], "captured")

    def test_reference_breakdown_can_be_analyzed_and_persisted(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSNEXT_WORKSPACES_DIR": root}
        ):
            workspace = json.loads(execute_csnext_tool({
                "operation": "create_workspace", "name": "Reference Breakdown Studio"
            }))
            project = json.loads(execute_csnext_tool({
                "operation": "create_project",
                "workspace_id": workspace["id"],
                "title": "Reference breakdown",
            }))
            capture = {
                "capture_state": "captured",
                "captured_at": "2026-12-29T00:00:00Z",
                "content_type": "text/html",
                "final_url": "https://example.org/reference",
                "text_sha256": "sha-reference",
                "text": "POV: when everything goes wrong. Yeah right, this is great. Wkwk.",
                "http_status": 200,
                "body_bytes": 160,
                "verification_state": "captured",
            }
            with patch("engine.source_capture.capture_source", return_value=capture):
                captured = json.loads(execute_csnext_tool({
                    "operation": "capture_reference",
                    "workspace_id": workspace["id"],
                    "project_id": project["id"],
                    "source_url": "https://example.org/reference",
                    "title": "Reference sample",
                    "source_type": "video",
                }))
            reference_id = captured["reference"]["id"]
            breakdown = json.loads(execute_csnext_tool({
                "operation": "analyze_reference",
                "workspace_id": workspace["id"],
                "project_id": project["id"],
                "reference_id": reference_id,
            }))
            self.assertEqual(breakdown["lexical_analysis"]["analysis_state"], "text_signals_only")
            self.assertIn("REFERENCE MATERIAL JSON", breakdown["analysis_prompt"])
            self.assertIn("Yeah right", breakdown["analysis_prompt"])

            saved = json.loads(execute_csnext_tool({
                "operation": "update_reference",
                "workspace_id": workspace["id"],
                "project_id": project["id"],
                "reference_id": reference_id,
                "reference_status": "analyzed",
                "analysis": {
                    "analysis_state": "agent_reviewed",
                    "content_modes": ["humor", "storytelling"],
                    "confidence": "medium",
                    "unknowns": ["visual edit and audio not inspected"],
                },
            }))
            self.assertEqual(saved["status"], "analyzed")
            self.assertEqual(saved["analysis"]["analysis_state"], "agent_reviewed")

    def test_render_queue_is_exposed_without_external_agent_runtime(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSNEXT_WORKSPACES_DIR": root}
        ):
            workspace = json.loads(execute_csnext_tool({
                "operation": "create_workspace", "name": "Render Studio"
            }))
            project = json.loads(execute_csnext_tool({
                "operation": "create_project",
                "workspace_id": workspace["id"],
                "title": "Render test",
            }))
            render_data = {"title": "Preview render", "operation": "timeline"}
            with patch(
                "engine.render_queue.submit_render_job",
                return_value={"id": "render-1", "status": "queued"},
            ) as submit:
                result = json.loads(execute_csnext_tool({
                    "operation": "submit_render",
                    "workspace_id": workspace["id"],
                    "project_id": project["id"],
                    "render_kind": "timeline",
                    "render_data": render_data,
                }))
            self.assertEqual(result["status"], "queued")
            submit.assert_called_once_with(
                workspace["id"], project["id"], "timeline", render_data
            )

    def test_unknown_operations_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "tidak dikenal"):
            execute_csnext_tool({"operation": "arbitrary_shell"})


if __name__ == "__main__":
    unittest.main()


class ConversationStudioToolSchemaTests(unittest.TestCase):
    def test_shared_conversation_tool_exposes_bound_studio_editing_without_a_second_chat(self):
        tool = next(
            item["function"] for item in TOOL_SCHEMAS
            if item.get("function", {}).get("name") == "csnext_workspace"
        )
        properties = tool["parameters"]["properties"]
        operations = set(properties["operation"]["enum"])

        expected_operations = {
            "bind_studio_session_to_conversation",
            "list_studio_assets",
            "get_studio_asset",
            "list_studio_compositions",
            "create_studio_composition",
            "get_studio_composition",
            "update_studio_composition",
            "studio_composition_action",
            "studio_captions",
            "studio_render_timeline",
            "studio_verify_render",
            "studio_render_media",
        }
        self.assertTrue(expected_operations.issubset(operations))
        self.assertNotIn("create_studio_session", operations)
        self.assertNotIn("studio_chat_turn", operations)
        self.assertNotIn("list_studio_messages", operations)
        self.assertNotIn(
            "studio_workspace",
            {item["function"]["name"] for item in TOOL_SCHEMAS},
        )

        required_fields = {
            "studio_id", "composition_id", "studio_action", "asset_id",
            "clip_type", "start_ms", "duration_ms", "properties",
            "track_type", "target_track_id", "caption_action", "render_id",
        }
        self.assertTrue(required_fields.issubset(properties))
