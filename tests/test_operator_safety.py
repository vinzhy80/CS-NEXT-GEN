import os
import tempfile
import unittest
from unittest.mock import patch

from engine.operator import execute_local_tool


class OperatorSafetyTests(unittest.TestCase):
    def test_legacy_operator_exposes_only_read_only_mcp_tools(self):
        from engine.operator import _load_read_only_mcp_tools
        discovered = [
            {"type": "function", "annotations": {"readOnlyHint": True}, "function": {
                "name": "mcp__docs__search", "description": "Search docs",
                "parameters": {"type": "object", "properties": {}},
            }},
            {"type": "function", "annotations": {"readOnlyHint": True}, "function": {
                "name": "mcp__docs__delete_record", "description": "Delete a record",
                "parameters": {"type": "object", "properties": {}},
            }},
            {"type": "function", "annotations": {"readOnlyHint": True}, "function": {
                "name": "mcp__docs__export_report", "description": "Export report",
                "parameters": {"type": "object", "properties": {}},
            }},
            {"type": "function", "annotations": {"readOnlyHint": True}, "function": {
                "name": "mcp__system__shell", "description": "Run shell command",
                "parameters": {"type": "object", "properties": {}},
            }},
        ]
        with patch("engine.operator.get_all_mcp_tools", return_value=discovered):
            tools, names = _load_read_only_mcp_tools()
        self.assertEqual(names, {"mcp__docs__search"})
        self.assertEqual([item["function"]["name"] for item in tools], ["mcp__docs__search"])

    def test_legacy_operator_mcp_catalog_is_bounded(self):
        from engine.operator import _load_read_only_mcp_tools
        discovered = [{
            "type": "function",
            "annotations": {"readOnlyHint": True},
            "function": {
                "name": f"mcp__docs__search_{index}",
                "description": "Search documentation",
                "parameters": {"type": "object", "properties": {}},
            },
        } for index in range(40)]
        with patch("engine.operator.get_all_mcp_tools", return_value=discovered):
            tools, names = _load_read_only_mcp_tools()
        self.assertEqual(len(tools), 24)
        self.assertEqual(len(names), 24)

    def test_agent_cannot_delete_workspace_files(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CONTENTSTUDIO_ROOT": root}
        ):
            result = execute_local_tool("delete_path", {"path": "drafts/script.md"}, {})
        self.assertIn("[BLOCKED]", result)

    def test_external_channel_link_requires_user_approval(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CONTENTSTUDIO_ROOT": root}
        ):
            result = execute_local_tool(
                "run_studio_cli",
                {"args": ["channel", "link", "--channel", "youtube"]},
                {},
            )
        self.assertIn("[BLOCKED]", result)

    def test_agent_cannot_mark_content_published(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CONTENTSTUDIO_ROOT": root}
        ):
            result = execute_local_tool(
                "run_studio_cli",
                {"args": ["topic-history", "set-status", "--status=published"]},
                {},
            )
        self.assertIn("[BLOCKED]", result)

    def test_project_delete_and_memory_remove_are_blocked(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CONTENTSTUDIO_ROOT": root}
        ):
            delete_project = execute_local_tool(
                "run_studio_cli", {"args": ["project", "delete", "--name", "demo"]}, {}
            )
            delete_memory = execute_local_tool(
                "run_studio_cli", {"args": ["memory", "remove", "--id", "item"]}, {}
            )
        self.assertIn("[BLOCKED]", delete_project)
        self.assertIn("[BLOCKED]", delete_memory)


if __name__ == "__main__":
    unittest.main()
