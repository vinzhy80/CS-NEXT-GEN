#!/usr/bin/env python3
"""JSON stdin/stdout adapter for the authenticated Android CS-next API routes."""
from __future__ import annotations

import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
if sys.path and sys.path[0] == SCRIPT_DIR:
    sys.path.pop(0)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


def main() -> int:
    try:
        raw = sys.stdin.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError("Payload CS-next melebihi 1 MB")
        payload = json.loads(raw or "{}")
        if not isinstance(payload, dict):
            raise ValueError("Payload CS-next harus berupa objek JSON")
        os.environ["CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER"] = "1"
        from engine.csnext_tools import execute_csnext_tool

        result = execute_csnext_tool(
            payload,
            str(payload.get("active_workspace") or ""),
        )
        parsed = json.loads(result)
        print(json.dumps({"status": "ok", "result": parsed}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({
            "status": "error",
            "error": str(exc)[:500],
        }, ensure_ascii=False))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
