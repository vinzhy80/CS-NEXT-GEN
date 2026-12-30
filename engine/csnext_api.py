#!/usr/bin/env python3
"""JSON stdin/stdout adapter for the authenticated Android CS-next API routes."""
from __future__ import annotations

import os
import sys

# Cegah engine/ membayangi modul stdlib 'operator' saat dijalankan langsung.
# Harus terjadi sebelum import stdlib lain (json -> re -> enum -> operator).
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
if sys.path and sys.path[0] == SCRIPT_DIR:
    sys.path.pop(0)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import json


def _internal_studio_asset_path(payload: dict) -> dict:
    """Resolve a Studio asset file to a path relative to CONTENTSTUDIO_ROOT.

    Used only by the authenticated Node bridge to stream downloads. It is not
    part of the model-facing csnext_workspace tool allowlist.
    """
    from pathlib import Path

    from engine import studio as studio_domain

    studio_id = str(payload.get("studio_id") or "")
    asset_id = str(payload.get("asset_id") or "")
    session = studio_domain.get_studio_session(studio_id)
    asset = studio_domain.get_studio_asset(studio_id, asset_id, verify_file=True)
    stored = asset.get("stored_path", "")
    if not isinstance(stored, str) or not stored.startswith("files/"):
        raise ValueError("Path aset Studio tidak valid")
    if session.get("backing_scope") == "conversation":
        # Conversation-bound sessions use the real Workspace media root, not
        # the private compatibility workspace used by legacy Studio sessions.
        from engine.asset_records import _root as asset_root

        base = asset_root(session["backing_workspace_id"], session["backing_project_id"])
    else:
        base = (
            studio_domain._studio_root()
            / "work"
            / session["backing_workspace_id"]
            / "projects"
            / session["backing_project_id"]
            / "media"
        )
    target = (base / stored).resolve(strict=True)
    if base.resolve() not in target.parents:
        raise ValueError("Path aset Studio berada di luar direktori media")
    root = Path(os.environ.get("CONTENTSTUDIO_ROOT", "") or ROOT_DIR).resolve()
    try:
        relative = target.relative_to(root).as_posix()
    except ValueError:
        relative = target.as_posix()
    return {"path": relative}



def _internal_import_conversation_media(payload: dict) -> dict:
    """Import a staged file into the selected Conversation's editing assets."""
    from pathlib import Path

    from engine import studio as studio_domain

    workspace_id = str(payload.get("workspace_id") or "").strip()
    conversation_id = str(payload.get("conversation_id") or "").strip()
    source_path = str(payload.get("source_path") or "").strip()
    title = str(payload.get("title") or "").strip()
    asset_type = str(payload.get("asset_type") or "").strip().lower()
    import_dir = os.environ.get("CSNEXT_IMPORT_DIR", "").strip()
    if not import_dir:
        import_dir = str(Path.home() / ".cs-next" / "incoming")
        os.environ["CSNEXT_IMPORT_DIR"] = import_dir
    staging = Path(import_dir).expanduser()
    if staging.is_symlink():
        raise ValueError("Direktori impor tidak aman")
    staging.mkdir(parents=True, exist_ok=True, mode=0o700)
    session = studio_domain.bind_studio_session_to_conversation(workspace_id, conversation_id)
    asset = studio_domain.import_studio_asset(
        session["id"], source_path, title, asset_type=asset_type,
        allowed_root=str(staging),
    )
    return {"session_id": session["id"], "asset": asset}


def _internal_delete_conversation(payload: dict) -> dict:
    """Authenticated UI-only destructive operation; not exposed as an agent tool."""
    from engine.conversations import delete_conversation

    workspace_id = str(payload.get("workspace_id") or "").strip()
    conversation_id = str(payload.get("conversation_id") or "").strip()
    return delete_conversation(workspace_id, conversation_id)

def _internal_import_workspace(payload: dict) -> dict:
    """Create a Workspace, default Conversation, and verified source archive as one transaction."""
    import base64
    import hashlib
    import re
    import shutil
    import tempfile
    from pathlib import Path

    from engine.workspaces import create_workspace, _workspace_dir
    from engine.conversations import ensure_default_conversation, update_conversation

    encoded = payload.get("archive_base64")
    expected_hash = str(payload.get("archive_sha256") or "").lower()
    if not isinstance(encoded, str) or len(encoded) > 700_000:
        raise ValueError("Arsip impor tidak valid atau melebihi batas")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
        raise ValueError("Hash arsip impor tidak valid")
    try:
        archive_bytes = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise ValueError("Encoding arsip impor tidak valid") from exc
    if not archive_bytes or len(archive_bytes) > 512 * 1024:
        raise ValueError("Ukuran arsip impor tidak diizinkan")
    actual_hash = hashlib.sha256(archive_bytes).hexdigest()
    if actual_hash != expected_hash:
        raise ValueError("Verifikasi hash arsip impor gagal")

    name = payload.get("name")
    description = payload.get("description", "")
    dna = payload.get("dna", {})
    title = payload.get("conversation_title")
    brief = payload.get("brief", "")
    context = payload.get("context", {})
    if not isinstance(context, dict):
        raise ValueError("Konteks impor harus berupa objek")

    created = create_workspace(name, description, dna)
    workspace_id = created["id"]
    try:
        conversation = ensure_default_conversation(workspace_id)
        workspace_dir = _workspace_dir(workspace_id)
        archive_dir = workspace_dir / "imports"
        archive_dir.mkdir(mode=0o700)
        if archive_dir.is_symlink() or archive_dir.resolve(strict=True).parent != workspace_dir:
            raise ValueError("Direktori arsip Workspace tidak aman")
        destination = archive_dir / "source.csproject"
        fd, temporary = tempfile.mkstemp(prefix=".source-", suffix=".part", dir=str(archive_dir))
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(archive_bytes)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, destination)
            temporary = ""
        finally:
            if temporary:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass
        if hashlib.sha256(destination.read_bytes()).hexdigest() != expected_hash:
            raise ValueError("Verifikasi arsip Workspace setelah penyimpanan gagal")
        updated = update_conversation(
            workspace_id, conversation["id"],
            title=title, brief=brief,
            context={
                **context,
                "source_import": {
                    **(context.get("source_import") if isinstance(context.get("source_import"), dict) else {}),
                    "archive_storage": "engine_workspace_private",
                    "archive_relative_path": "imports/source.csproject",
                    "archive_sha256": expected_hash,
                    "archive_size_bytes": len(archive_bytes),
                    "archive_sync_status": "verified",
                },
            },
        )
        return {
            "workspace": created,
            "conversation": updated,
            "archive": {
                "storage": "engine_workspace_private",
                "relative_path": "imports/source.csproject",
                "sha256": expected_hash,
                "size_bytes": len(archive_bytes),
                "verified": True,
            },
        }
    except BaseException:
        # This Workspace was created in this transaction and its ID has not
        # been returned to the caller. Remove its entire private tree on failure.
        try:
            shutil.rmtree(_workspace_dir(workspace_id))
        except Exception:
            pass
        raise


def main() -> int:
    try:
        raw = sys.stdin.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError("Payload CS-next melebihi 1 MB")
        payload = json.loads(raw or "{}")
        if not isinstance(payload, dict):
            raise ValueError("Payload CS-next harus berupa objek JSON")
        os.environ["CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER"] = "1"
        if payload.get("operation") == "internal_studio_asset_stream_path":
            parsed = _internal_studio_asset_path(payload)
            print(json.dumps({"status": "ok", "result": parsed}, ensure_ascii=False))
            return 0
        if payload.get("operation") == "internal_import_workspace":
            parsed = _internal_import_workspace(payload)
            print(json.dumps({"status": "ok", "result": parsed}, ensure_ascii=False))
            return 0
        if payload.get("operation") == "internal_delete_conversation":
            parsed = _internal_delete_conversation(payload)
            print(json.dumps({"status": "ok", "result": parsed}, ensure_ascii=False))
            return 0
        if payload.get("operation") == "internal_import_conversation_media":
            parsed = _internal_import_conversation_media(payload)
            print(json.dumps({"status": "ok", "result": parsed}, ensure_ascii=False))
            return 0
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
