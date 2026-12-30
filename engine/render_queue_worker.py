#!/usr/bin/env python3
"""Long-lived CS-next render queue worker for the embedded Android runtime."""
from __future__ import annotations

import os
import sys

# Cegah engine/ membayangi modul stdlib 'operator' saat dijalankan langsung.
# Harus terjadi sebelum import stdlib lain (argparse/pathlib -> re -> enum -> operator).
_ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_ENGINE_DIR)
if sys.path and sys.path[0] == _ENGINE_DIR:
    sys.path.pop(0)
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

import argparse
import fcntl
import stat
from pathlib import Path

ENGINE_DIR = Path(_ENGINE_DIR)
ROOT_DIR = Path(_ROOT_DIR)

# This process owns render scheduling. Short-lived API subprocesses set this to 1.
os.environ.pop("CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER", None)

from engine.render_queue import run_persistent_worker


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CS-NEXT-GEN persistent render queue worker")
    parser.add_argument("--poll-interval", type=float, default=1.0)
    options = parser.parse_args(argv)
    workspace_root = Path(os.environ.get("CSNEXT_WORKSPACES_DIR") or (ROOT_DIR / "csnext-data" / "workspaces"))
    workspace_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock_path = workspace_root / ".render-worker.lock"
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    lock_fd = os.open(lock_path, flags, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(lock_fd).st_mode):
            raise RuntimeError("Render worker lock must be a regular file")
        # A second app/bridge process waits for the current worker instead of
        # running the same durable render queue concurrently.
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        try:
            run_persistent_worker(poll_interval=options.poll_interval)
        except KeyboardInterrupt:
            return 0
        return 0
    finally:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
        finally:
            os.close(lock_fd)


if __name__ == "__main__":
    raise SystemExit(main())
