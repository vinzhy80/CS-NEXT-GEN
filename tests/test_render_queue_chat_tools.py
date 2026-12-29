import json
import os
import tempfile
import unittest
from unittest.mock import patch

from engine.csnext_tools import execute_csnext_tool
from engine.projects import create_project
from engine.workspaces import create_workspace


class RenderQueueChatToolTests(unittest.TestCase):
    def test_render_queue_operations_dispatch_only_with_selected_project(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSNEXT_WORKSPACES_DIR": root}
        ):
            workspace = create_workspace("Render Tool Studio")
            project = create_project(
                workspace["id"], "Render Tool Project",
            )
            workspace_id = workspace["id"]
            project_id = project["id"]

            with patch(
                "engine.render_queue.submit_render_job",
                return_value={"id": "render-1", "status": "queued"},
            ) as submit:
                result = json.loads(execute_csnext_tool({
                    "operation": "submit_render",
                    "workspace_id": workspace_id,
                    "project_id": project_id,
                    "render_kind": "timeline",
                    "render_data": {"edit_project_id": "edit-1"},
                }))
            self.assertEqual(result["id"], "render-1")
            submit.assert_called_once_with(
                workspace_id, project_id, "timeline",
                {"edit_project_id": "edit-1"},
            )

            with patch(
                "engine.render_queue.list_render_jobs",
                return_value=[{"id": "render-1"}],
            ) as list_jobs:
                result = json.loads(execute_csnext_tool({
                    "operation": "list_render_jobs",
                    "workspace_id": workspace_id,
                    "project_id": project_id,
                    "limit": 5,
                }))
            self.assertEqual(result, [{"id": "render-1"}])
            list_jobs.assert_called_once_with(
                workspace_id, project_id,
                edit_project_id=None, limit=5,
            )

            for operation, function_name in (
                ("get_render", "get_render_job"),
                ("cancel_render", "cancel_render_job"),
                ("retry_render", "retry_render_job"),
            ):
                with patch(
                    f"engine.render_queue.{function_name}",
                    return_value={"id": "render-1", "status": "queued"},
                ) as action:
                    result = json.loads(execute_csnext_tool({
                        "operation": operation,
                        "workspace_id": workspace_id,
                        "project_id": project_id,
                        "render_id": "render-1",
                    }))
                self.assertEqual(result["id"], "render-1")
                action.assert_called_once_with(
                    workspace_id, project_id, "render-1",
                )


if __name__ == "__main__":
    unittest.main()
