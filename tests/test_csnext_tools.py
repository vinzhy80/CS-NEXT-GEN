import json
import os
import tempfile
import unittest
from unittest.mock import patch

from engine.csnext_tools import execute_csnext_tool


class CsNextChatDomainToolTests(unittest.TestCase):
    def test_workspace_and_project_operations_are_scoped(self):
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
                "operation": "create_project",
                "workspace_id": workspace_id,
                "title": "Launch Short",
                "brief": "Original short-form content",
            }))
            project_id = project["id"]

            projects = json.loads(execute_csnext_tool({
                "operation": "list_projects",
                "workspace_id": workspace_id,
            }))
            self.assertEqual([item["id"] for item in projects["projects"]], [project_id])

            fetched = json.loads(execute_csnext_tool({
                "operation": "get_project",
                "workspace_id": workspace_id,
                "project_id": project_id,
            }))
            self.assertEqual(fetched["title"], "Launch Short")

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
            with self.assertRaisesRegex(ValueError, "persetujuan eksplisit"):
                execute_csnext_tool({
                    "operation": "update_content",
                    "workspace_id": workspace["id"],
                    "project_id": project["id"],
                    "content_id": content["id"],
                    "content_status": "approved",
                })
            approved = json.loads(execute_csnext_tool({
                "operation": "update_content",
                "workspace_id": workspace["id"],
                "project_id": project["id"],
                "content_id": content["id"],
                "content_status": "approved",
                "approval_confirmed": True,
            }))
            self.assertEqual(approved["status"], "approved")

    def test_unknown_operations_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "tidak dikenal"):
            execute_csnext_tool({"operation": "arbitrary_shell"})


if __name__ == "__main__":
    unittest.main()
