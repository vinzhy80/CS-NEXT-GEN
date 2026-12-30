import base64
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.csnext_api import _internal_import_workspace
from engine.workspaces import list_workspaces


class CsNextImportTransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": str(self.root / "workspaces"),
            "CSNEXT_DATA_DIR": str(self.root / "data"),
        })
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def payload(self):
        archive = b'{"type":"com.contentstudio.engine-project","schema_version":1}'
        return {
            "name": "Imported Workspace",
            "description": "Imported fixture",
            "dna": {"identity": {"name": "Fixture"}},
            "conversation_title": "Imported Conversation",
            "brief": "Imported brief",
            "context": {"source_import": {"source_project_id": "fixture-1"}},
            "archive_base64": base64.b64encode(archive).decode("ascii"),
            "archive_sha256": hashlib.sha256(archive).hexdigest(),
        }

    def test_import_commits_workspace_conversation_and_verified_archive(self):
        result = _internal_import_workspace(self.payload())
        workspace_id = result["workspace"]["id"]
        conversation_id = result["conversation"]["id"]
        self.assertEqual(result["conversation"]["title"], "Imported Conversation")
        self.assertTrue(result["archive"]["verified"])
        archive_path = self.root / "workspaces" / workspace_id / "imports" / "source.csproject"
        self.assertEqual(archive_path.read_bytes(), base64.b64decode(self.payload()["archive_base64"]))
        self.assertEqual(result["archive"]["sha256"], hashlib.sha256(archive_path.read_bytes()).hexdigest())
        self.assertEqual(len(list_workspaces()), 1)
        self.assertTrue(conversation_id)

    def test_invalid_hash_does_not_create_workspace(self):
        payload = self.payload()
        payload["archive_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "hash"):
            _internal_import_workspace(payload)
        self.assertEqual(list_workspaces(), [])

    def test_conversation_failure_rolls_back_workspace_and_archive(self):
        with patch("engine.conversations.update_conversation", side_effect=RuntimeError("simulated failure")):
            with self.assertRaisesRegex(RuntimeError, "simulated failure"):
                _internal_import_workspace(self.payload())
        self.assertEqual(list_workspaces(), [])
        workspace_root = self.root / "workspaces"
        self.assertFalse(any(
            child.is_dir() and len(child.name) == 36
            for child in workspace_root.iterdir()
        ))


if __name__ == "__main__":
    unittest.main()
