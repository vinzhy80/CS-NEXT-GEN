import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.projects import create_project
from engine.render import RENDER_OPERATIONS
from engine.render_queue import (
    cancel_render_job,
    discover_queued_jobs,
    get_render_job,
    list_render_jobs,
    retry_render_job,
    submit_render_job,
)
from engine.workspaces import WorkspaceError, create_workspace


class RenderQueueContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": self.temp.name,
        })
        self.env.start()
        self.workspace = create_workspace("Render Queue Tests")
        self.project = create_project(
            self.workspace["id"], "Queue lifecycle",
        )
        self.workspace_id = self.workspace["id"]
        self.project_id = self.project["id"]

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_submit_cancel_retry_and_list_preserve_job_identity(self):
        # Keep the worker dormant so the lifecycle assertions are deterministic.
        with patch("engine.render_queue._enqueue_job"):
            created = submit_render_job(
                self.workspace_id,
                self.project_id,
                "media",
                {
                    "operation": RENDER_OPERATIONS[0],
                    "asset_id": "a" * 36,
                    "title": "Queue contract",
                },
            )
            self.assertEqual(created["status"], "queued")
            self.assertTrue(created["cancellable"])
            self.assertEqual(created["attempt"], 0)

            cancelled = cancel_render_job(
                self.workspace_id, self.project_id, created["id"],
            )
            self.assertEqual(cancelled["status"], "cancelled")
            self.assertTrue(cancelled["retryable"])
            self.assertFalse(cancelled["cancellable"])

            retried = retry_render_job(
                self.workspace_id, self.project_id, created["id"],
            )
            self.assertEqual(retried["id"], created["id"])
            self.assertEqual(retried["status"], "queued")
            self.assertEqual(retried["attempt"], 0)

            fetched = get_render_job(
                self.workspace_id, self.project_id, created["id"],
            )
            self.assertEqual(fetched["id"], created["id"])
            self.assertEqual(fetched["request"]["asset_id"], "a" * 36)

            listed = list_render_jobs(
                self.workspace_id, self.project_id, limit=10,
            )
            self.assertEqual([item["id"] for item in listed], [created["id"]])

    def test_invalid_kind_and_media_operation_are_rejected_before_enqueue(self):
        with patch("engine.render_queue._enqueue_job") as enqueue:
            with self.assertRaisesRegex(WorkspaceError, "Jenis render job"):
                submit_render_job(
                    self.workspace_id, self.project_id, "audio", {},
                )
            with self.assertRaisesRegex(WorkspaceError, "Operasi render"):
                submit_render_job(
                    self.workspace_id,
                    self.project_id,
                    "media",
                    {"operation": "__invalid__", "asset_id": "a" * 36},
                )
            enqueue.assert_not_called()

    def test_short_lived_api_process_defers_scheduling_to_persistent_worker(self):
        with patch.dict(os.environ, {"CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER": "1"}):
            with patch("engine.render_queue._enqueue_job") as enqueue:
                created = submit_render_job(
                    self.workspace_id,
                    self.project_id,
                    "media",
                    {
                        "operation": RENDER_OPERATIONS[0],
                        "asset_id": "c" * 36,
                        "title": "Persistent queue",
                    },
                )
                enqueue.assert_not_called()
                fetched = get_render_job(
                    self.workspace_id, self.project_id, created["id"]
                )
                self.assertEqual(fetched["status"], "queued")

    def test_external_api_reconcile_does_not_mark_active_worker_job_interrupted(self):
        with patch.dict(os.environ, {"CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER": "1"}):
            created = submit_render_job(
                self.workspace_id,
                self.project_id,
                "media",
                {
                    "operation": RENDER_OPERATIONS[0],
                    "asset_id": "d" * 36,
                },
            )
        queue_dir = (
            Path(self.temp.name) / self.workspace_id / "projects" /
            self.project_id / "renders" / "queue"
        )
        job_path = queue_dir / f"{created['id']}.json"
        record = json.loads(job_path.read_text(encoding="utf-8"))
        record["status"] = "running"
        record["started_at"] = "2026-12-29T00:00:00Z"
        job_path.write_text(json.dumps(record), encoding="utf-8")

        with patch.dict(os.environ, {"CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER": "1"}):
            fetched = get_render_job(
                self.workspace_id, self.project_id, created["id"]
            )
        self.assertEqual(fetched["status"], "running")

    def test_short_lived_api_can_cancel_job_owned_by_persistent_worker(self):
        with patch.dict(os.environ, {"CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER": "1"}):
            created = submit_render_job(
                self.workspace_id, self.project_id, "media",
                {"operation": RENDER_OPERATIONS[0], "asset_id": "f" * 36},
            )
        queue_dir = (
            Path(self.temp.name) / self.workspace_id / "projects" /
            self.project_id / "renders" / "queue"
        )
        job_path = queue_dir / f"{created['id']}.json"
        record = json.loads(job_path.read_text(encoding="utf-8"))
        record["status"] = "running"
        record["started_at"] = "2026-12-29T00:00:00Z"
        job_path.write_text(json.dumps(record), encoding="utf-8")
        with patch.dict(os.environ, {"CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER": "1"}):
            cancelled = cancel_render_job(self.workspace_id, self.project_id, created["id"])
        self.assertEqual(cancelled["status"], "cancelling")
        self.assertTrue(cancelled["cancel_requested"])

    def test_short_lived_api_retry_defers_scheduling_to_persistent_worker(self):
        with patch.dict(os.environ, {"CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER": "1"}):
            created = submit_render_job(
                self.workspace_id, self.project_id, "media",
                {"operation": RENDER_OPERATIONS[0], "asset_id": "a" * 36},
            )
        queue_dir = (
            Path(self.temp.name) / self.workspace_id / "projects" /
            self.project_id / "renders" / "queue"
        )
        job_path = queue_dir / f"{created['id']}.json"
        record = json.loads(job_path.read_text(encoding="utf-8"))
        record["status"] = "failed"
        job_path.write_text(json.dumps(record), encoding="utf-8")
        with patch.dict(os.environ, {"CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER": "1"}):
            with patch("engine.render_queue._enqueue_job") as enqueue:
                retried = retry_render_job(self.workspace_id, self.project_id, created["id"])
                enqueue.assert_not_called()
        self.assertEqual(retried["status"], "queued")

    def test_persistent_worker_discovers_jobs_created_by_short_lived_api(self):
        with patch.dict(os.environ, {"CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER": "1"}):
            created = submit_render_job(
                self.workspace_id,
                self.project_id,
                "media",
                {
                    "operation": RENDER_OPERATIONS[0],
                    "asset_id": "e" * 36,
                },
            )
        with patch.dict(os.environ, {"CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER": "0"}):
            with patch("engine.render_queue._enqueue_job") as enqueue:
                discovered = discover_queued_jobs()
                self.assertGreaterEqual(discovered, 1)
                enqueue.assert_called()

    def test_render_job_cannot_be_read_from_another_project(self):
        with patch("engine.render_queue._enqueue_job"):
            created = submit_render_job(
                self.workspace_id,
                self.project_id,
                "media",
                {
                    "operation": RENDER_OPERATIONS[0],
                    "asset_id": "b" * 36,
                },
            )
            other_project = create_project(
                self.workspace_id, "Isolated queue",
            )
            with self.assertRaises(WorkspaceError):
                get_render_job(
                    self.workspace_id, other_project["id"], created["id"],
                )


if __name__ == "__main__":
    unittest.main()
