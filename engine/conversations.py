"""Workspace-scoped Conversation persistence for CS-NEXT-GEN.

A Conversation is the durable, user-facing unit of work inside a Workspace.
Each Conversation owns an internal work record (stored behind the scenes in
the legacy Project storage directory) so existing research, reference,
planning, editing, render, QC and export modules continue to work with the
same identifiers. Legacy Projects are migrated by creating a Conversation
with the same id, title, brief and status; no user data is moved or deleted.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any

from engine.file_lock import serialized_update
from engine.projects import (
    PROJECT_STATUSES,
    create_project,
    get_project,
    _project_dir,
    list_projects,
    update_project,
)
from engine.workspaces import WorkspaceError, _now, _read_record, _workspace_dir

MESSAGE_ROLES = frozenset({"user", "assistant", "system", "tool"})
MAX_MESSAGES = 5_000
MAX_MESSAGE_CHARS = 64_000
MAX_MESSAGE_METADATA_BYTES = 16_000
DEFAULT_CONVERSATION_TITLE = "Percakapan Utama"

_message_locks: dict[str, threading.RLock] = {}
_message_locks_guard = threading.Lock()


def _lock_for(path: Path) -> threading.RLock:
    key = str(path)
    with _message_locks_guard:
        lock = _message_locks.get(key)
        if lock is None:
            lock = threading.RLock()
            _message_locks[key] = lock
        return lock


def _conversation_root(workspace_id: str, *, create: bool = False) -> Path:
    workspace_dir = _workspace_dir(workspace_id)
    _read_record(workspace_dir)
    root = workspace_dir / "conversations"
    if root.is_symlink():
        raise WorkspaceError("Direktori Conversation tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir():
        raise WorkspaceError("Lokasi Conversation bukan direktori")
    resolved = root.resolve(strict=True)
    if resolved.parent != workspace_dir:
        raise WorkspaceError("Direktori Conversation berada di luar Workspace")
    return resolved


def _conversation_dir(workspace_id: str, conversation_id: str, *, create: bool = False) -> Path:
    if not isinstance(conversation_id, str) or not _is_uuid(conversation_id):
        raise WorkspaceError("ID Conversation tidak valid")
    root = _conversation_root(workspace_id, create=create)
    candidate = root / conversation_id.lower()
    if candidate.is_symlink():
        raise WorkspaceError("Lokasi Conversation tidak aman")
    if create:
        candidate.mkdir(mode=0o700, exist_ok=True)
    try:
        mode = candidate.lstat().st_mode
    except FileNotFoundError as exc:
        raise WorkspaceError("Conversation tidak ditemukan") from exc
    if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
        raise WorkspaceError("Lokasi Conversation tidak aman")
    resolved = candidate.resolve(strict=True)
    if resolved.parent != root:
        raise WorkspaceError("Conversation berada di luar Workspace")
    return resolved


def _is_uuid(value: str) -> bool:
    import re
    return bool(re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        value, re.IGNORECASE,
    ))


def _atomic_write_json(path: Path, payload: Any, prefix: str) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=prefix, suffix=".tmp", dir=str(path.parent))
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except OSError as exc:
        raise WorkspaceError("Gagal menyimpan data Conversation") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _read_json_file(path: Path, label: str) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError(f"{label} tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError(f"{label} rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError(f"Versi data {label} tidak didukung")
    return record


def _read_conversation(directory: Path) -> dict[str, Any]:
    return _read_json_file(directory / "conversation.json", "Conversation")


def _write_conversation(directory: Path, record: dict[str, Any]) -> None:
    _atomic_write_json(directory / "conversation.json", record, ".conversation-")


def _validate_text(value: Any, field: str, limit: int) -> str:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    clean = value.strip()
    if len(clean) > limit:
        raise WorkspaceError(f"{field} maksimal {limit} karakter")
    if any(ord(char) < 32 and char not in "\n\t" for char in clean):
        raise WorkspaceError(f"{field} mengandung karakter kontrol")
    return clean


def _conversation_record(
    workspace_id: str, project: dict[str, Any], *, kind: str = "workspace",
    migrated_from: str = "",
) -> dict[str, Any]:
    now = _now()
    return {
        "schema_version": 1,
        "id": project["id"],
        "workspace_id": workspace_id,
        "title": project["title"],
        "brief": project.get("brief", ""),
        "status": project.get("status", "draft"),
        "kind": kind,
        "migrated_from": migrated_from,
        "context": {},
        "created_at": project.get("created_at", now),
        "updated_at": now,
    }


def migrate_legacy_projects(workspace_id: str) -> dict[str, Any]:
    """Expose legacy Project records as Conversations without moving data."""
    root = _conversation_root(workspace_id, create=True)
    migrated: list[str] = []
    already: list[str] = []
    for project in list_projects(workspace_id, include_conversations=True):
        directory = root / project["id"].lower()
        record_path = directory / "conversation.json"
        if record_path.is_file() and not record_path.is_symlink():
            existing_record = _read_conversation(directory)
            if existing_record.get("migrated_from") == "legacy_project":
                already.append(project["id"])
            continue
        directory.mkdir(mode=0o700, exist_ok=True)
        record = _conversation_record(
            workspace_id, project, kind="workspace", migrated_from="legacy_project",
        )
        record["updated_at"] = project.get("updated_at", record["updated_at"])
        _write_conversation(directory, record)
        migrated.append(project["id"])
    return {"migrated": migrated, "existing": already}


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / ".conversations-default.lock")
def ensure_default_conversation(workspace_id: str) -> dict[str, Any]:
    """Return the dedicated Conversation for a Workspace, creating it once."""
    migrate_legacy_projects(workspace_id)
    root = _conversation_root(workspace_id)
    existing = _list_records(workspace_id)
    if existing:
        default = next((item for item in existing if item.get("kind") == "default"), None)
        if default is not None:
            return default
        # Adopt the oldest Conversation as the Workspace's dedicated one.
        adopted = existing[-1]
        directory = _conversation_dir(workspace_id, adopted["id"])
        adopted["kind"] = "default"
        adopted["updated_at"] = adopted.get("updated_at", _now())
        _write_conversation(directory, adopted)
        return adopted
    project = create_project(workspace_id, DEFAULT_CONVERSATION_TITLE, "")
    directory = _conversation_dir(workspace_id, project["id"], create=True)
    record = _conversation_record(workspace_id, project, kind="default")
    _write_conversation(directory, record)
    return record


def create_conversation(
    workspace_id: str, title: str, brief: str = "",
    creative_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a new Conversation with its own isolated internal work record."""
    clean_title = _validate_text(title, "Judul Conversation", 120)
    if not clean_title:
        raise WorkspaceError("Judul Conversation wajib diisi")
    clean_brief = _validate_text(brief, "Brief Conversation", 8_000)
    project = create_project(
        workspace_id, clean_title, clean_brief, creative_overrides=creative_overrides,
    )
    directory = _conversation_dir(workspace_id, project["id"], create=True)
    record = _conversation_record(workspace_id, project)
    _write_conversation(directory, record)
    return record


def _read_all_conversations(workspace_id: str) -> list[dict[str, Any]]:
    root = _conversation_root(workspace_id)
    if not root.exists():
        return []
    records: list[dict[str, Any]] = []
    for child in root.iterdir():
        if child.is_symlink() or not child.is_dir():
            continue
        try:
            resolved = child.resolve(strict=True)
            if resolved.parent != root:
                continue
            record = _read_conversation(resolved)
            if (
                record.get("workspace_id") == workspace_id
                and record.get("id") == child.name
            ):
                records.append(record)
        except (OSError, WorkspaceError):
            continue
    return records


def _list_records(workspace_id: str) -> list[dict[str, Any]]:
    records = _read_all_conversations(workspace_id)
    return sorted(records, key=lambda item: item.get("created_at", ""), reverse=True)


def list_conversations(workspace_id: str) -> list[dict[str, Any]]:
    """List Conversations, migrating legacy Projects and ensuring a default."""
    migrate_legacy_projects(workspace_id)
    records = _list_records(workspace_id)
    if not records:
        ensure_default_conversation(workspace_id)
        records = _list_records(workspace_id)
    return records


def get_conversation(workspace_id: str, conversation_id: str) -> dict[str, Any]:
    directory = _conversation_dir(workspace_id, conversation_id)
    record = _read_conversation(directory)
    if record.get("workspace_id") != workspace_id or record.get("id") != conversation_id.lower():
        raise WorkspaceError("Conversation tidak cocok dengan Workspace")
    # Confirm the internal work record still exists and matches the Workspace.
    project = get_project(workspace_id, conversation_id)
    record["work_status"] = project.get("status", record.get("status", "draft"))
    record["message_count"] = len(_read_messages(directory))
    return record


@serialized_update(lambda args, kwargs: _conversation_dir(args[0], args[1]) / ".conversation-update.lock")
def update_conversation(
    workspace_id: str, conversation_id: str, *,
    title: str | None = None, brief: str | None = None,
    status: str | None = None, context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if title is None and brief is None and status is None and context is None:
        raise WorkspaceError("Tidak ada perubahan Conversation yang diminta")
    directory = _conversation_dir(workspace_id, conversation_id)
    record = _read_conversation(directory)
    if record.get("workspace_id") != workspace_id or record.get("id") != conversation_id.lower():
        raise WorkspaceError("Conversation tidak cocok dengan Workspace")
    project_changes: dict[str, Any] = {}
    if title is not None:
        project_changes["title"] = title
    if brief is not None:
        project_changes["brief"] = brief
    if status is not None:
        if not isinstance(status, str) or status not in PROJECT_STATUSES:
            raise WorkspaceError(
                "Status Conversation harus salah satu dari: " + ", ".join(sorted(PROJECT_STATUSES))
            )
        project_changes["status"] = status
    if project_changes:
        updated_project = update_project(workspace_id, conversation_id, **project_changes)
        record["title"] = updated_project["title"]
        record["brief"] = updated_project.get("brief", "")
        record["status"] = updated_project.get("status", record.get("status", "draft"))
    if context is not None:
        if not isinstance(context, dict):
            raise WorkspaceError("Konteks Conversation harus berupa objek JSON")
        try:
            encoded = json.dumps(context, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError, RecursionError) as exc:
            raise WorkspaceError("Konteks Conversation harus berisi JSON yang valid") from exc
        if len(encoded.encode("utf-8")) > 32_000:
            raise WorkspaceError("Konteks Conversation maksimal 32 KB")
        record["context"] = context
    record["updated_at"] = _now()
    _write_conversation(directory, record)
    return record



@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / ".conversations-delete.lock")
def delete_conversation(workspace_id: str, conversation_id: str) -> dict[str, Any]:
    """Permanently remove one Conversation and its private work tree.

    Workspace-level library assets/references/accounts remain intact; only their
    links to this Conversation are removed. Active render jobs block deletion.
    """
    directory = _conversation_dir(workspace_id, conversation_id)
    record = _read_conversation(directory)
    if record.get("workspace_id") != workspace_id or record.get("id") != conversation_id.lower():
        raise WorkspaceError("Conversation tidak cocok dengan Workspace")
    project_dir = _project_dir(workspace_id, conversation_id)

    from engine import render_queue
    from engine.workspace_library import list_project_reference_links, unlink_reference_from_project
    from engine.workspace_accounts import list_project_account_links, unlink_account_from_project

    with render_queue._QUEUE_LOCK:
        active_jobs = [
            job for job in render_queue.list_render_jobs(workspace_id, conversation_id, limit=100)
            if job.get("status") in render_queue.ACTIVE_STATUSES
        ]
        if active_jobs:
            raise WorkspaceError("Conversation tidak dapat dihapus saat render masih berjalan. Tunggu atau batalkan render terlebih dahulu.")

        with _lock_for(directory):
            reference_links = list_project_reference_links(workspace_id, conversation_id)
            account_links = list_project_account_links(workspace_id, conversation_id)
            for item in reference_links:
                reference = item.get("reference") if isinstance(item, dict) else {}
                reference_id = str((reference or {}).get("id") or "").strip()
                if reference_id:
                    unlink_reference_from_project(workspace_id, conversation_id, reference_id)
            for item in account_links:
                account = item.get("account") if isinstance(item, dict) else {}
                account_id = str((account or {}).get("id") or "").strip()
                if account_id:
                    unlink_account_from_project(workspace_id, conversation_id, account_id)

            # Both directories were resolved through symlink-safe domain helpers.
            # shutil.rmtree does not follow symlinks found inside the work tree.
            shutil.rmtree(project_dir)
            shutil.rmtree(directory)

    return {
        "deleted": conversation_id.lower(),
        "workspace_id": workspace_id,
        "deleted_work_data": True,
        "shared_workspace_assets_preserved": True,
    }

def _read_messages(directory: Path) -> list[dict[str, Any]]:
    path = directory / "messages.json"
    if not path.exists():
        return []
    record = _read_json_file(path, "Pesan Conversation")
    messages = record.get("messages")
    if not isinstance(messages, list):
        raise WorkspaceError("Data pesan Conversation rusak")
    return messages


def _write_messages(directory: Path, messages: list[dict[str, Any]]) -> None:
    _atomic_write_json(
        directory / "messages.json",
        {"schema_version": 1, "messages": messages},
        ".messages-",
    )


def append_conversation_message(
    workspace_id: str, conversation_id: str, role: str, content: str,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Append one durable message to a Conversation transcript."""
    if not isinstance(role, str) or role not in MESSAGE_ROLES:
        raise WorkspaceError("Peran pesan harus user, assistant, system, atau tool")
    clean_content = _validate_text(content, "Isi pesan", MAX_MESSAGE_CHARS)
    if not clean_content:
        raise WorkspaceError("Isi pesan tidak boleh kosong")
    meta: dict[str, Any] = {} if metadata is None else metadata
    if not isinstance(meta, dict):
        raise WorkspaceError("Metadata pesan harus berupa objek JSON")
    try:
        encoded = json.dumps(meta, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("Metadata pesan harus berisi JSON yang valid") from exc
    if len(encoded.encode("utf-8")) > MAX_MESSAGE_METADATA_BYTES:
        raise WorkspaceError("Metadata pesan maksimal 16 KB")
    directory = _conversation_dir(workspace_id, conversation_id)
    record = _read_conversation(directory)
    if record.get("workspace_id") != workspace_id or record.get("id") != conversation_id.lower():
        raise WorkspaceError("Conversation tidak cocok dengan Workspace")
    with _lock_for(directory):
        messages = _read_messages(directory)
        if len(messages) >= MAX_MESSAGES:
            raise WorkspaceError(f"Jumlah pesan Conversation mencapai batas {MAX_MESSAGES}")
        message = {
            "id": str(uuid.uuid4()),
            "seq": (messages[-1]["seq"] + 1) if messages else 1,
            "role": role,
            "content": clean_content,
            "metadata": meta,
            "created_at": _now(),
        }
        messages.append(message)
        _write_messages(directory, messages)
    record["updated_at"] = message["created_at"]
    _write_conversation(directory, record)
    return message


def list_conversation_messages(
    workspace_id: str, conversation_id: str, *,
    limit: int = 100, since_seq: int = 0, tail: bool = False,
) -> dict[str, Any]:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise WorkspaceError("limit harus berupa bilangan bulat 1–500")
    if isinstance(since_seq, bool) or not isinstance(since_seq, int) or since_seq < 0:
        raise WorkspaceError("since_seq harus berupa bilangan bulat >= 0")
    if not isinstance(tail, bool):
        raise WorkspaceError("tail harus berupa boolean")
    directory = _conversation_dir(workspace_id, conversation_id)
    record = _read_conversation(directory)
    if record.get("workspace_id") != workspace_id or record.get("id") != conversation_id.lower():
        raise WorkspaceError("Conversation tidak cocok dengan Workspace")
    all_messages = _read_messages(directory)
    messages = [item for item in all_messages if item.get("seq", 0) > since_seq]
    selected = messages[-limit:] if tail else messages[:limit]
    return {
        "conversation_id": conversation_id,
        "messages": selected,
        "count": len(selected),
        "total": len(all_messages),
        "last_seq": selected[-1]["seq"] if selected else since_seq,
        "has_more": len(messages) > len(selected),
    }
