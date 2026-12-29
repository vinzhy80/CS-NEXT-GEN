#!/usr/bin/env python3
"""Long-lived CS-next render queue worker for the embedded Android runtime."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parent
ROOT_DIR = ENGINE_DIR.parent
if sys.path and sys.path[0] == str(ENGINE_DIR):
    sys.path.pop(0)
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# This process owns render scheduling. Short-lived API subprocesses set this to 1.
os.environ.pop("CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER", None)

from engine.render_queue import run_persistent_worker


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CS-NEXT-GEN persistent render queue worker")
    parser.add_argument("--poll-interval", type=float, default=1.0)
    options = parser.parse_args(argv)
    try:
        run_persistent_worker(poll_interval=options.poll_interval)
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
