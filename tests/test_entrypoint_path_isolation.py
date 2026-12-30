"""Regression: engine/ must never shadow stdlib when entrypoints run as scripts.

Direct execution like ``python engine/csnext_api.py`` puts ``engine/`` first on
sys.path. ``engine/operator.py`` (and ``engine/inspect.py``) then shadow stdlib
modules imported by json/re/argparse, which broke Studio and the render worker.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class EntrypointPathIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.env = {
            **os.environ,
            "CONTENTSTUDIO_ROOT": str(ROOT),
            "CSNEXT_DATA_DIR": str(base / "data"),
            "CSNEXT_WORKSPACES_DIR": str(base / "workspaces"),
            "CSNEXT_STUDIO_DIR": str(base / "studio"),
            "CSNEXT_IMPORT_DIR": str(base / "import"),
            "CSNEXT_STUDIO_IMPORT_DIR": str(base / "import"),
            "PYTHONPATH": str(ROOT),
        }
        self.env.pop("PYTHONSAFEPATH", None)

    def tearDown(self):
        self.temp.cleanup()

    def test_csnext_api_runs_as_direct_script(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "engine" / "csnext_api.py")],
            input=json.dumps({"operation": "list_workspaces"}),
            text=True,
            capture_output=True,
            cwd=str(ROOT),
            env=self.env,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "ok", proc.stdout)

    def test_render_queue_worker_help_as_direct_script(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "engine" / "render_queue_worker.py"), "--help"],
            text=True,
            capture_output=True,
            cwd=str(ROOT),
            env=self.env,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_bridge_python_env_disables_script_dir_on_sys_path(self):
        bridge = (ROOT / "android" / "app" / "src" / "main" / "assets" / "studio-bridge.js").read_text(
            encoding="utf-8"
        )
        self.assertIn("PYTHONSAFEPATH: '1'", bridge)
        self.assertIn("function boundedErrorTail", bridge)


if __name__ == "__main__":
    unittest.main()
