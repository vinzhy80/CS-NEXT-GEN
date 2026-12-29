import os
import tempfile
import unittest
from unittest.mock import patch

from engine.operator import execute_local_tool


class OperatorSafetyTests(unittest.TestCase):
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
