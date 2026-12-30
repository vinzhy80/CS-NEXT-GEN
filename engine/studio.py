"""Editing-session metadata and editing operations for CS-NEXT-GEN.

A session may be backed by a private legacy workspace or directly by one
Workspace/Conversation. New sessions should bind to the existing Conversation
so assets, compositions and edits remain in their durable production context.
"""
from __future__ import annotations

import contextlib
import json
import os
import stat
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from engine.workspaces import WorkspaceError, _now

MESSAGE_ROLES = frozenset({"user", "assistant", "system", "tool"})
MAX_MESSAGES = 5_000
MAX_MESSAGE_CHARS = 64_000
MAX_MESSAGE_METADATA_BYTES = 16_000

_studio_lock = threading.RLock()


def _studio_root() -> Path:
    configured = os.environ.get("CSNEXT_STUDIO_DIR", "").strip()
    if configured:
        root = Path(configured).expanduser()
    else:
        data_root = os.environ.get("CSNEXT_DATA_DIR", "").strip()
        root = Path(data_root).expanduser() / "studio" if data_root else Path.home() / ".cs-next" / "studio"
    root = Path(os.path.abspath(os.path.normpath(str(root))))
    parent = root.parent
    if parent.exists() and parent.is_symlink():
        raise WorkspaceError("Direktori induk Studio tidak boleh berupa symlink")
    if root.exists() and root.is_symlink():
        raise WorkspaceError("Direktori Studio tidak boleh berupa symlink")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not root.is_dir():
        raise WorkspaceError("Lokasi Studio bukan direktori")
    return root.resolve()


def _studio_work_root() -> Path:
    root = _studio_root() / "work"
    if root.exists() and root.is_symlink():
        raise WorkspaceError("Direktori kerja Studio tidak aman")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    return root.resolve()


def _sessions_root(*, create: bool = False) -> Path:
    root = _studio_root() / "sessions"
    if root.is_symlink():
        raise WorkspaceError("Direktori sesi Studio tidak aman")
    if create:
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if root.exists() and (not root.is_dir() or root.resolve(strict=True).parent != _studio_root()):
        raise WorkspaceError("Lokasi sesi Studio tidak aman")
    return root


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
        raise WorkspaceError("Gagal menyimpan data Studio") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _read_json(
    path: Path, label: str, *, supported_versions: tuple[int, ...] = (1,),
) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError(f"{label} tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError(f"{label} rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") not in supported_versions:
        raise WorkspaceError(f"Versi data {label} tidak didukung")
    return record


def _text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    clean = value.strip()
    if required and not clean:
        raise WorkspaceError(f"{field} wajib diisi")
    if len(clean) > limit:
        raise WorkspaceError(f"{field} maksimal {limit} karakter")
    if any(ord(char) < 32 and char not in "\n\t" for char in clean):
        raise WorkspaceError(f"{field} mengandung karakter kontrol")
    return clean


def _session_dir(session_id: Any, *, create: bool = False) -> Path:
    if not isinstance(session_id, str) or not _is_uuid(session_id):
        raise WorkspaceError("ID Studio tidak valid")
    root = _sessions_root(create=create)
    candidate = root / session_id.lower()
    if candidate.is_symlink():
        raise WorkspaceError("Lokasi Studio tidak aman")
    if create:
        candidate.mkdir(mode=0o700, exist_ok=True)
    try:
        mode = candidate.lstat().st_mode
    except FileNotFoundError as exc:
        raise WorkspaceError("Sesi Studio tidak ditemukan") from exc
    if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
        raise WorkspaceError("Lokasi Studio tidak aman")
    resolved = candidate.resolve(strict=True)
    if resolved.parent != root:
        raise WorkspaceError("Sesi Studio berada di luar direktori Studio")
    return resolved


def _is_uuid(value: str) -> bool:
    import re
    return bool(re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        value, re.IGNORECASE,
    ))


def _read_session(directory: Path) -> dict[str, Any]:
    return _read_json(
        directory / "session.json", "Sesi Studio", supported_versions=(1, 2),
    )


def _write_session(directory: Path, record: dict[str, Any]) -> None:
    _atomic_write_json(directory / "session.json", record, ".studio-session-")


@contextlib.contextmanager
def _studio_scope():
    """Point the domain storage modules at Studio's private backing root."""
    previous = os.environ.get("CSNEXT_WORKSPACES_DIR")
    os.environ["CSNEXT_WORKSPACES_DIR"] = str(_studio_work_root())
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("CSNEXT_WORKSPACES_DIR", None)
        else:
            os.environ["CSNEXT_WORKSPACES_DIR"] = previous


def _with_backing(session_id: str, callback: Callable[[str, str, dict[str, Any]], Any]) -> Any:
    with _studio_lock:
        directory = _session_dir(session_id)
        session = _read_session(directory)
        if session.get("backing_scope") == "conversation":
            return callback(session["backing_workspace_id"], session["backing_project_id"], session)
        with _studio_scope():
            return callback(session["backing_workspace_id"], session["backing_project_id"], session)


def create_studio_session(title: str, description: str = "") -> dict[str, Any]:
    """Create a standalone Studio session with its own editing Chat."""
    clean_title = _text(title, "Judul Studio", 120, required=True)
    clean_description = _text(description, "Deskripsi Studio", 4_000)
    session_id = str(uuid.uuid4())
    now = _now()
    with _studio_lock, _studio_scope():
        from engine.projects import create_project
        from engine.workspaces import create_workspace

        workspace = create_workspace(
            f"Studio Backing {session_id[:8]}", "Internal Studio backing store",
            {"studio_internal": True},
        )
        project = create_project(workspace["id"], clean_title, clean_description)
    directory = _session_dir(session_id, create=True)
    record = {
        "schema_version": 1,
        "kind": "studio_session",
        "id": session_id,
        "title": clean_title,
        "description": clean_description,
        "status": "active",
        "backing_workspace_id": workspace["id"],
        "backing_project_id": project["id"],
        "source_workspace_id": "",
        "source_conversation_id": "",
        "source_title": "",
        "provenance": [],
        "transferred_content": [],
        "created_at": now,
        "updated_at": now,
    }
    _write_session(directory, record)
    return record


def bind_studio_session_to_conversation(
    workspace_id: str, conversation_id: str,
) -> dict[str, Any]:
    """Return the single editing session bound to an existing Conversation."""
    from engine.conversations import get_conversation

    workspace_id = _text(workspace_id, "Workspace ID", 128, required=True)
    conversation_id = _text(conversation_id, "Conversation ID", 128, required=True)
    conversation = get_conversation(workspace_id, conversation_id)
    with _studio_lock:
        for existing in list_studio_sessions():
            if (
                existing.get("backing_scope") == "conversation"
                and existing.get("source_workspace_id") == workspace_id
                and existing.get("source_conversation_id") == conversation_id
            ):
                return existing
        session_id = str(uuid.uuid4())
        now = _now()
        record = {
            "schema_version": 2,
            "kind": "conversation_editing_session",
            "id": session_id,
            "title": str(conversation.get("title") or "Conversation"),
            "description": str(conversation.get("brief") or ""),
            "status": "active",
            "backing_scope": "conversation",
            "backing_workspace_id": workspace_id,
            "backing_project_id": conversation_id,
            "source_workspace_id": workspace_id,
            "source_conversation_id": conversation_id,
            "source_title": str(conversation.get("title") or ""),
            "provenance": [],
            "transferred_content": [],
            "created_at": now,
            "updated_at": now,
        }
        _write_session(_session_dir(session_id, create=True), record)
        return record


def list_studio_sessions() -> list[dict[str, Any]]:
    root = _sessions_root()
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
            record = _read_session(resolved)
            if record.get("id") == child.name:
                records.append(record)
        except (OSError, WorkspaceError):
            continue
    return sorted(records, key=lambda item: item.get("updated_at", ""), reverse=True)


def get_studio_session(session_id: str) -> dict[str, Any]:
    directory = _session_dir(session_id)
    record = _read_session(directory)
    record["message_count"] = len(_read_messages(directory))
    return record


def update_studio_session(
    session_id: str, *, title: str | None = None, description: str | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    if title is None and description is None and status is None:
        raise WorkspaceError("Tidak ada perubahan Studio yang diminta")
    with _studio_lock:
        directory = _session_dir(session_id)
        record = _read_session(directory)
        if title is not None:
            record["title"] = _text(title, "Judul Studio", 120, required=True)
        if description is not None:
            record["description"] = _text(description, "Deskripsi Studio", 4_000)
        if status is not None:
            if status not in {"active", "archived"}:
                raise WorkspaceError("Status Studio harus active atau archived")
            record["status"] = status
        record["updated_at"] = _now()
        _write_session(directory, record)
        return record


def _read_messages(directory: Path) -> list[dict[str, Any]]:
    path = directory / "messages.json"
    if not path.exists():
        return []
    record = _read_json(path, "Pesan Studio")
    messages = record.get("messages")
    if not isinstance(messages, list):
        raise WorkspaceError("Data pesan Studio rusak")
    return messages


def _write_messages(directory: Path, messages: list[dict[str, Any]]) -> None:
    _atomic_write_json(
        directory / "messages.json",
        {"schema_version": 1, "messages": messages},
        ".studio-messages-",
    )


def append_studio_message(
    session_id: str, role: str, content: str, metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(role, str) or role not in MESSAGE_ROLES:
        raise WorkspaceError("Peran pesan harus user, assistant, system, atau tool")
    clean_content = _text(content, "Isi pesan", MAX_MESSAGE_CHARS, required=True)
    meta: dict[str, Any] = {} if metadata is None else metadata
    if not isinstance(meta, dict):
        raise WorkspaceError("Metadata pesan harus berupa objek JSON")
    try:
        encoded = json.dumps(meta, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("Metadata pesan harus berisi JSON yang valid") from exc
    if len(encoded.encode("utf-8")) > MAX_MESSAGE_METADATA_BYTES:
        raise WorkspaceError("Metadata pesan maksimal 16 KB")
    with _studio_lock:
        directory = _session_dir(session_id)
        record = _read_session(directory)
        messages = _read_messages(directory)
        if len(messages) >= MAX_MESSAGES:
            raise WorkspaceError(f"Jumlah pesan Studio mencapai batas {MAX_MESSAGES}")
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
        _write_session(directory, record)
        return message


def list_studio_messages(session_id: str, *, limit: int = 100, since_seq: int = 0) -> dict[str, Any]:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise WorkspaceError("limit harus berupa bilangan bulat 1–500")
    if isinstance(since_seq, bool) or not isinstance(since_seq, int) or since_seq < 0:
        raise WorkspaceError("since_seq harus berupa bilangan bulat >= 0")
    directory = _session_dir(session_id)
    messages = [item for item in _read_messages(directory) if item.get("seq", 0) > since_seq]
    selected = messages[:limit]
    return {
        "studio_id": session_id,
        "messages": selected,
        "count": len(selected),
        "total": len(_read_messages(directory)),
        "last_seq": selected[-1]["seq"] if selected else since_seq,
        "has_more": len(messages) > len(selected),
    }


def studio_chat_turn(
    session_id: str, message: str, *, provider: str = "", model: str = "",
) -> dict[str, Any]:
    """Run one tool-capable AI editing turn inside a standalone Studio session.

    The Studio tool surface is deliberately isolated from Workspace operations.
    User messages are persisted before provider execution; tool steps are stored
    with the assistant reply so the UI can show real actions and recovery state.
    """
    clean = _text(message, "Instruksi editing", 12_000, required=True)
    directory = _session_dir(session_id)
    session = _read_session(directory)
    previous = [
        item for item in _read_messages(directory)
        if item.get("role") in ("user", "assistant")
    ][-10:]
    assets = list_studio_assets(session_id)
    compositions = list_studio_compositions(session_id)
    append_studio_message(session_id, "user", clean)

    asset_lines = [
        f"- asset_id={item.get('id')} | {item.get('title') or 'Aset'} | "
        f"type={item.get('asset_type') or 'media'} | "
        f"duration_ms={item.get('duration_ms') or 0} | "
        f"rights={item.get('rights_state') or 'unknown'}"
        for item in assets[:24]
    ]
    composition_lines: list[str] = []
    for composition in compositions[:8]:
        composition_id = str(composition.get("id") or "")
        composition_lines.append(
            f"- composition_id={composition_id} | {composition.get('title') or 'Komposisi'} "
            f"| revision={composition.get('revision') or 1}"
        )
        data = composition.get("data") if isinstance(composition.get("data"), dict) else {}
        tracks = data.get("tracks") if isinstance(data.get("tracks"), list) else []
        for track in tracks[:12]:
            if not isinstance(track, dict):
                continue
            track_id = str(track.get("id") or "")
            composition_lines.append(
                f"  track_id={track_id} | name={track.get('name') or '-'} "
                f"| type={track.get('track_type') or '-'} | muted={bool(track.get('muted'))}"
            )
            clips = track.get("clips") if isinstance(track.get("clips"), list) else []
            for clip in clips[:16]:
                if not isinstance(clip, dict):
                    continue
                composition_lines.append(
                    f"    clip_id={clip.get('id')} | asset_id={clip.get('asset_id') or '-'} "
                    f"| type={clip.get('clip_type') or '-'} | title={clip.get('title') or '-'} "
                    f"| start_ms={clip.get('start_ms') or 0} | duration_ms={clip.get('duration_ms') or 0}"
                )

    asset_summary = "\n".join(asset_lines) or "- belum ada aset"
    comp_summary = "\n".join(composition_lines) or "- belum ada komposisi"
    system = (
        "Kamu adalah AI editing agent di Studio CS-NEXT-GEN, ruang post-production yang terhubung ke konteks Workspace/Conversation asal. "
        "Kamu memiliki tool nyata untuk mengubah aset dan timeline. Jangan hanya memberi "
        "langkah manual bila tool Studio dapat menjalankannya.\n"
        f"STUDIO SESSION ID: {session_id}\n"
        f"ASET STUDIO:\n{asset_summary}\n"
        f"KOMPOSISI DAN TIMELINE:\n{comp_summary}\n"
        "ATURAN EKSEKUSI:\n"
        "1. Untuk perubahan nyata, panggil tool studio_workspace dengan studio_id persis "
        "seperti di atas dan operation Studio yang sesuai.\n"
        "2. Untuk track/clip gunakan studio_composition_action; untuk edit gambar/video "
        "gunakan studio_render_media; untuk preview/render gunakan studio_render_timeline; "
        "verifikasi hasil render dengan studio_verify_render bila relevan.\n"
        "3. Periksa ID aset, komposisi, track, dan clip dari konteks atau baca ulang dengan "
        "tool sebelum mengubahnya. Jangan menebak ID.\n"
        "4. Jangan menyatakan perubahan, preview, atau render berhasil sebelum hasil tool "
        "mengonfirmasi keberhasilan. Jika tool gagal, jelaskan error dan jangan mengarang.\n"
        "5. Pertahankan fleksibilitas: jangan memaksakan naskah, narasi, subtitle, musik, "
        "atau urutan produksi jika tidak diminta.\n"
        "6. Tool Studio tidak boleh dipakai untuk membuat/mengubah Workspace, DNA, "
        "Conversation, Research, atau memublikasikan konten.\n"
        "7. Semua operasi editing dibatasi pada aset dan komposisi milik Conversation yang terikat; jangan membuat Workspace atau Conversation baru. "
        "Gunakan kondisi aset, komposisi, track, dan clip yang nyata untuk menentukan tindakan. "
        "Jika pengguna meminta perubahan, jalankan tool yang sesuai dan laporkan hasil aktualnya.\n"
        "8. Koreksi terbaru pengguna mengalahkan asumsi sebelumnya. Jangan mengulangi pola edit yang sudah ditolak.\n"
        "Jawab ringkas dalam bahasa pengguna."
    )

    # Attach the source Workspace/Conversation as read-only creative context.
    # Editing tools are scoped to the Conversation backing this editing session.
    source_workspace_id = str(session.get("source_workspace_id") or "").strip()
    source_conversation_id = str(session.get("source_conversation_id") or "").strip()
    if source_workspace_id and source_conversation_id:
        try:
            from engine.agent_context import build_agent_context
            scoped_context = build_agent_context(
                source_workspace_id,
                source_conversation_id,
                current_instruction=clean,
                max_chars=24_000,
                agent_interface="studio",
            )
            system += "\n\n" + str(scoped_context.get("system_prompt") or "")
        except Exception as exc:
            raise WorkspaceError(
                "Konteks Workspace/Conversation sumber Studio tidak dapat dimuat. "
                "Periksa koneksi sesi dan ulangi; konteks tidak akan ditebak."
            ) from exc
    else:
        system += (
            "\n\nStudio belum terhubung ke Workspace/Conversation sumber. "
            "Jangan mengarang DNA, brief, referensi, atau konteks Workspace."
        )

    from engine import llm_hub as hub
    from engine import provider_config as pc
    from engine import task_router as tr

    cfg = pc.load_config()
    action_profile = tr.classify_task(clean)
    requested = (provider or "").strip().lower()
    if requested and requested != "auto":
        chosen_provider = requested
        chosen_model = (model or "").strip()
    else:
        # Studio is an editing agent, so auto-routing must select a model that
        # actually supports function calling even for a conversational turn.
        route_profile = tr.classify_task(clean, requires_tools=True)
        route = tr.select_best_route(route_profile, pc.catalog(cfg))
        if not route.get("provider"):
            raise WorkspaceError(
                str(route.get("no_provider_reason") or "Belum ada provider AI yang mendukung tool Studio.")
            )
        chosen_provider = str(route["provider"])
        chosen_model = str(route.get("model") or "")
    if chosen_provider in pc.CLI_PROVIDERS:
        raise WorkspaceError("Provider CLI belum didukung untuk chat editing Studio; pilih provider API.")

    handoff = {
        "system": system,
        "messages": [
            {"role": item["role"], "content": item["content"]} for item in previous
        ],
        # Gemini uses the provider-native contents format and does not read
        # handoff["messages"]. Keep the same bounded conversation history in
        # both formats so Studio continuity is provider-independent.
        "contents": [
            {
                "role": "model" if item["role"] == "assistant" else "user",
                "parts": [{"text": str(item.get("content") or "")}],
            }
            for item in previous
            if str(item.get("content") or "").strip()
        ],
    }
    try:
        result = hub.direct_chat(
            chosen_provider, chosen_model, handoff, clean,
            tools=True,
            tool_schemas=hub.STUDIO_TOOL_SCHEMAS,
            cfg=cfg,
            workspace="",
            required_tool_call=bool(action_profile.get("requires_tools")),
        )
    except Exception as exc:
        text = str(exc).lower()
        if getattr(exc, "_contentstudio_tool_execution_started", False):
            friendly = (
                "Operasi Studio sudah mulai dijalankan, tetapi balasan AI gagal diterima. "
                "Muat ulang Editor/Media sebelum mengulangi instruksi agar perubahan tidak terduplikasi."
            )
        elif any(marker in text for marker in ("401", "403", "kredensial", "api key", "belum dikonfigurasi")):
            friendly = "Provider AI belum siap atau kredensial ditolak. Buka Pengaturan AI untuk memeriksa API Key."
        elif any(marker in text for marker in ("kuota", "quota", "429", "rate limit", "exhausted")):
            friendly = "Kuota provider AI sedang habis atau dibatasi. Coba lagi nanti atau pilih provider lain."
        elif any(marker in text for marker in ("timeout", "timed out", "batas waktu")):
            friendly = "Permintaan ke provider AI melewati batas waktu. Coba lagi."
        elif any(marker in text for marker in ("koneksi", "connection", "network", "jaringan")):
            friendly = "Tidak dapat terhubung ke provider AI. Periksa koneksi jaringan lalu coba lagi."
        else:
            friendly = "Asisten editing belum dapat menjalankan permintaan. Coba lagi atau periksa Pengaturan AI."
        raise WorkspaceError(friendly) from exc

    reply = str(result.get("content") or "").strip()
    if not reply:
        raise WorkspaceError("Provider mengembalikan jawaban kosong untuk chat editing.")
    used_provider = str(result.get("provider") or chosen_provider)
    used_model = str(result.get("model") or chosen_model)
    raw_steps = result.get("tool_steps") or []
    tool_steps = [str(step)[:500] for step in raw_steps if str(step).strip()] if isinstance(raw_steps, list) else []
    saved = append_studio_message(
        session_id, "assistant", reply,
        {
            "provider": used_provider,
            "model": used_model,
            "tool_steps": tool_steps,
            "tool_count": len(tool_steps),
        },
    )
    return {
        "studio_id": session_id,
        "reply": reply,
        "message": saved,
        "provider": used_provider,
        "model": used_model,
        "tool_steps": tool_steps,
    }

def _remap_asset_ids(value: Any, mapping: dict[str, str]) -> Any:
    if isinstance(value, str):
        return mapping.get(value, value)
    if isinstance(value, list):
        return [_remap_asset_ids(item, mapping) for item in value]
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if key in {"clip_id", "track_id"}:
                cleaned[key] = item
                continue
            cleaned[key] = _remap_asset_ids(item, mapping)
        return cleaned
    return value


def transfer_from_workspace(
    workspace_id: str, conversation_id: str, *,
    title: str | None = None,
    asset_ids: list[str] | None = None,
    edit_ids: list[str] | None = None,
    content_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Explicitly transfer selected Workspace/Conversation outputs into Studio."""
    from engine.asset_records import get_asset, import_asset, list_assets, open_asset_stream
    from engine.content import get_content
    from engine.conversations import get_conversation
    from engine.editing import create_edit_project, get_edit_project, list_edit_projects

    conversation = get_conversation(workspace_id, conversation_id)
    asset_ids = list(asset_ids or [])
    edit_ids = list(edit_ids or [])
    content_ids = list(content_ids or [])
    for value, label in ((asset_ids, "asset_ids"), (edit_ids, "edit_ids"), (content_ids, "content_ids")):
        if any(not isinstance(item, str) or not item.strip() for item in value):
            raise WorkspaceError(f"{label} harus berisi ID teks yang valid")
    if not asset_ids and not edit_ids and not content_ids:
        raise WorkspaceError("Pilih minimal satu aset, komposisi, atau konten untuk ditransfer ke Studio")

    session_title = _text(title, "Judul Studio", 120) if title is not None else f"Studio: {conversation['title']}"
    if not session_title:
        session_title = f"Studio: {conversation['title']}"
    session = create_studio_session(session_title, f"Transfer dari {conversation['title']}")
    provenance: list[dict[str, Any]] = []
    asset_mapping: dict[str, str] = {}

    try:
        # Assets referenced by a selected composition are part of that output;
        # include them automatically so the Studio composition stays editable.
        def collect_asset_ids(value: Any) -> set[str]:
            found: set[str] = set()
            if isinstance(value, dict):
                asset = value.get("asset_id")
                if isinstance(asset, str) and _is_uuid(asset):
                    found.add(asset)
                for item in value.values():
                    found |= collect_asset_ids(item)
            elif isinstance(value, list):
                for item in value:
                    found |= collect_asset_ids(item)
            return found

        source_edits = []
        for edit_id in edit_ids:
            source_edit = get_edit_project(workspace_id, conversation_id, edit_id)
            source_edits.append(source_edit)
            for referenced in collect_asset_ids(source_edit.get("data", {})):
                if referenced not in asset_ids:
                    asset_ids.append(referenced)
        explicit_assets = list(dict.fromkeys(asset_ids))
        for asset_id in explicit_assets:
            get_asset(workspace_id, conversation_id, asset_id)
        # Read source files while the normal Workspace root is active.
        temp_dir = Path(tempfile.mkdtemp(prefix="csnext-studio-transfer-"))
        staged: list[tuple[dict[str, Any], Path]] = []
        for asset_id in explicit_assets:
            asset = get_asset(workspace_id, conversation_id, asset_id, verify_file=True)
            stream, _ = open_asset_stream(workspace_id, conversation_id, asset_id)
            suffix = Path(str(asset.get("file_name", "asset.bin"))).suffix.lower()
            if not suffix or len(suffix) > 12:
                suffix = ".bin"
            destination = temp_dir / f"{asset['id']}{suffix}"
            with stream, open(destination, "wb") as output:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    output.write(chunk)
            staged.append((asset, destination))
        source_contents = [get_content(workspace_id, conversation_id, content_id) for content_id in content_ids]
        try:
            with _studio_lock, _studio_scope():
                from engine.editing import create_edit_project as studio_create_edit
                from engine.asset_records import import_asset as studio_import_asset

                ws_id = session["backing_workspace_id"]
                pr_id = session["backing_project_id"]
                for asset, path in staged:
                    imported = studio_import_asset(
                        ws_id, pr_id, str(path), asset.get("title", "Aset"),
                        asset_type=asset.get("asset_type", "document"),
                        description=asset.get("description", ""),
                        tags=asset.get("tags", []),
                    )
                    asset_mapping[asset["id"]] = imported["id"]
                    provenance.append({
                        "source_type": "asset",
                        "source_workspace_id": workspace_id,
                        "source_conversation_id": conversation_id,
                        "source_id": asset["id"],
                        "target_id": imported["id"],
                        "title": asset.get("title", ""),
                        "asset_type": asset.get("asset_type", ""),
                        "rights_state": asset.get("rights_state", "unknown"),
                        "transferred_at": _now(),
                    })
                for edit in source_edits:
                    source_data = edit.get("data", {})
                    payload = {
                        key: source_data.get(key)
                        for key in ("deliverable_type", "settings", "tracks", "notes")
                        if key in source_data
                    }
                    remapped = _remap_asset_ids(payload, asset_mapping)
                    remapped["tracks"] = [
                        {key: value for key, value in track.items() if key != "id"}
                        if isinstance(track, dict) else track
                        for track in remapped.get("tracks", [])
                    ]
                    def strip_clip_ids(track: Any) -> Any:
                        if not isinstance(track, dict):
                            return track
                        track = dict(track)
                        if isinstance(track.get("clips"), list):
                            track["clips"] = [
                                {key: value for key, value in clip.items() if key != "id"}
                                if isinstance(clip, dict) else clip
                                for clip in track["clips"]
                            ]
                        return track
                    remapped["tracks"] = [strip_clip_ids(track) for track in remapped.get("tracks", [])]
                    created = studio_create_edit(
                        ws_id, pr_id, edit["title"], remapped,
                    )
                    provenance.append({
                        "source_type": "composition",
                        "source_workspace_id": workspace_id,
                        "source_conversation_id": conversation_id,
                        "source_id": edit["id"],
                        "target_id": created["id"],
                        "title": edit["title"],
                        "transferred_at": _now(),
                    })
        finally:
            for _asset, path in staged:
                try:
                    path.unlink()
                except OSError:
                    pass
            try:
                temp_dir.rmdir()
            except OSError:
                pass
    except Exception:
        # Keep the failed Studio session recoverable with its error context removed
        # from the user's active list only when no data was written; otherwise keep it.
        raise

    transferred_content = []
    for content in source_contents:
        transferred_content.append({
            "source_content_id": content["id"],
            "title": content.get("title", ""),
            "content_type": content.get("content_type", ""),
            "body": content.get("body", ""),
            "summary": content.get("summary", ""),
            "language": content.get("language", ""),
            "source_workspace_id": workspace_id,
            "source_conversation_id": conversation_id,
        })
        provenance.append({
            "source_type": "content",
            "source_workspace_id": workspace_id,
            "source_conversation_id": conversation_id,
            "source_id": content["id"],
            "target_id": "",
            "title": content.get("title", ""),
            "transferred_at": _now(),
        })

    directory = _session_dir(session["id"])
    record = _read_session(directory)
    record["source_workspace_id"] = workspace_id
    record["source_conversation_id"] = conversation_id
    record["source_title"] = conversation.get("title", "")
    record["provenance"] = provenance
    record["transferred_content"] = transferred_content
    record["asset_map"] = asset_mapping
    record["updated_at"] = _now()
    _write_session(directory, record)
    record["message_count"] = 0
    return record


def import_studio_asset(
    session_id: str, source_path: str, title: str, *,
    asset_type: str, description: str = "", tags: list[str] | None = None,
    allowed_root: str | None = None,
) -> dict[str, Any]:
    from engine.asset_records import import_asset

    if not isinstance(source_path, str) or not source_path.strip():
        raise WorkspaceError("Path file sumber wajib diisi")
    source = Path(source_path)
    if allowed_root:
        root = Path(allowed_root).resolve()
        try:
            resolved = source.resolve(strict=True)
        except OSError as exc:
            raise WorkspaceError("File sumber tidak ditemukan") from exc
        if root not in resolved.parents:
            raise WorkspaceError("File sumber berada di luar direktori impor yang diizinkan")
    def run(ws_id: str, pr_id: str, _session: dict[str, Any]) -> dict[str, Any]:
        return import_asset(
            ws_id, pr_id, str(source), title, asset_type=asset_type,
            description=description, tags=tags,
        )
    return _with_backing(session_id, run)


def list_studio_assets(session_id: str, *, asset_type: str | None = None) -> list[dict[str, Any]]:
    from engine.asset_records import list_assets
    return _with_backing(session_id, lambda ws, pr, _s: list_assets(ws, pr, asset_type=asset_type))


def get_studio_asset(session_id: str, asset_id: str, *, verify_file: bool = False) -> dict[str, Any]:
    from engine.asset_records import get_asset
    return _with_backing(session_id, lambda ws, pr, _s: get_asset(ws, pr, asset_id, verify_file=verify_file))


def open_studio_asset_stream(session_id: str, asset_id: str):
    from engine.asset_records import open_asset_stream
    result: dict[str, Any] = {}

    def run(ws: str, pr: str, _s: dict[str, Any]):
        stream, asset = open_asset_stream(ws, pr, asset_id)
        result["asset"] = asset
        return stream

    stream = _with_backing(session_id, run)
    return stream, result["asset"]


# ── Composition (multi-layer timeline) operations ────────────────────────────


def create_studio_composition(session_id: str, title: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    from engine.editing import create_edit_project
    return _with_backing(
        session_id,
        lambda ws, pr, _s: create_edit_project(ws, pr, title, data if data is not None else {}),
    )


def list_studio_compositions(session_id: str) -> list[dict[str, Any]]:
    from engine.editing import list_edit_projects
    return _with_backing(session_id, lambda ws, pr, _s: list_edit_projects(ws, pr))


def get_studio_composition(session_id: str, composition_id: str) -> dict[str, Any]:
    from engine.editing import get_edit_project
    return _with_backing(
        session_id, lambda ws, pr, _s: get_edit_project(ws, pr, composition_id)
    )


def update_studio_composition(
    session_id: str, composition_id: str, *, title: str | None = None,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from engine.editing import update_edit_project
    return _with_backing(
        session_id,
        lambda ws, pr, _s: update_edit_project(ws, pr, composition_id, title=title, data=data),
    )


def archive_studio_composition(session_id: str, composition_id: str) -> dict[str, Any]:
    from engine.editing import archive_edit_project
    return _with_backing(
        session_id, lambda ws, pr, _s: archive_edit_project(ws, pr, composition_id)
    )


def _edit_call(session_id: str, callback: Callable[[str, str], Any]) -> Any:
    return _with_backing(session_id, lambda ws, pr, _s: callback(ws, pr))


def add_studio_clip(session_id: str, composition_id: str, track_id: str, **kwargs: Any) -> dict[str, Any]:
    from engine.editing import add_edit_clip
    return _edit_call(session_id, lambda ws, pr: add_edit_clip(ws, pr, composition_id, track_id, **kwargs))


def update_studio_clip(session_id: str, composition_id: str, track_id: str, clip_id: str, **kwargs: Any) -> dict[str, Any]:
    from engine.editing import update_edit_clip
    return _edit_call(
        session_id,
        lambda ws, pr: update_edit_clip(ws, pr, composition_id, track_id, clip_id, **kwargs),
    )


def split_studio_clip(session_id: str, composition_id: str, track_id: str, clip_id: str, at_ms: Any) -> dict[str, Any]:
    from engine.editing import split_edit_clip
    return _edit_call(
        session_id, lambda ws, pr: split_edit_clip(ws, pr, composition_id, track_id, clip_id, at_ms),
    )


def trim_studio_clip(session_id: str, composition_id: str, track_id: str, clip_id: str, **kwargs: Any) -> dict[str, Any]:
    from engine.editing import trim_edit_clip
    return _edit_call(
        session_id,
        lambda ws, pr: trim_edit_clip(ws, pr, composition_id, track_id, clip_id, **kwargs),
    )


def move_studio_clip(session_id: str, composition_id: str, track_id: str, clip_id: str, **kwargs: Any) -> dict[str, Any]:
    from engine.editing import move_edit_clip
    return _edit_call(
        session_id,
        lambda ws, pr: move_edit_clip(ws, pr, composition_id, track_id, clip_id, **kwargs),
    )


def remove_studio_clip(session_id: str, composition_id: str, track_id: str, clip_id: str, *, ripple: bool = True) -> dict[str, Any]:
    from engine.editing import remove_edit_clip
    return _edit_call(
        session_id,
        lambda ws, pr: remove_edit_clip(ws, pr, composition_id, track_id, clip_id, ripple=ripple),
    )


def add_studio_track(session_id: str, composition_id: str, name: str, *, track_type: str = "video", order: Any = None) -> dict[str, Any]:
    from engine.editing import add_edit_track
    return _edit_call(
        session_id,
        lambda ws, pr: add_edit_track(ws, pr, composition_id, name=name, track_type=track_type, order=order),
    )


def update_studio_track(session_id: str, composition_id: str, track_id: str, **kwargs: Any) -> dict[str, Any]:
    from engine.editing import update_edit_track
    return _edit_call(
        session_id,
        lambda ws, pr: update_edit_track(ws, pr, composition_id, track_id, **kwargs),
    )


def list_studio_composition_revisions(session_id: str, composition_id: str) -> list[dict[str, Any]]:
    from engine.editing import list_edit_revisions
    return _edit_call(session_id, lambda ws, pr: list_edit_revisions(ws, pr, composition_id))


def restore_studio_composition_revision(session_id: str, composition_id: str, revision: Any) -> dict[str, Any]:
    from engine.editing import restore_edit_revision
    return _edit_call(session_id, lambda ws, pr: restore_edit_revision(ws, pr, composition_id, revision))


def render_studio_composition(
    session_id: str, composition_id: str, *,
    width: Any = None, height: Any = None, preview: bool = False,
    preview_duration_ms: Any = None, still_time_ms: Any = None,
) -> dict[str, Any]:
    from engine.render import render_edit_project
    return _edit_call(
        session_id,
        lambda ws, pr: render_edit_project(
            ws, pr, composition_id, width=width, height=height,
            preview=preview, preview_duration_ms=preview_duration_ms, still_time_ms=still_time_ms,
        ),
    )


def verify_studio_render(session_id: str, render_id: str) -> dict[str, Any]:
    from engine.render import verify_timeline_render
    return _edit_call(session_id, lambda ws, pr: verify_timeline_render(ws, pr, render_id))


def render_studio_media(session_id: str, asset_id: str, *, operation: str, options: Any = None) -> dict[str, Any]:
    from engine.render import render_media
    return _edit_call(
        session_id, lambda ws, pr: render_media(ws, pr, asset_id, operation=operation, options=options)
    )


def generate_studio_captions(session_id: str, composition_id: str, **kwargs: Any) -> dict[str, Any]:
    from engine.captions import generate_captions
    return _edit_call(
        session_id,
        lambda ws, pr: generate_captions(
            ws, pr, composition_id, allow_timeline_text_source=True, **kwargs,
        ),
    )


def list_studio_captions(session_id: str, composition_id: str) -> dict[str, Any]:
    from engine.captions import list_edit_captions
    return _edit_call(session_id, lambda ws, pr: list_edit_captions(ws, pr, composition_id))


def export_studio_srt(session_id: str, composition_id: str) -> dict[str, Any]:
    from engine.captions import export_edit_srt
    return _edit_call(session_id, lambda ws, pr: export_edit_srt(ws, pr, composition_id))
