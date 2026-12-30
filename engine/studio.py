"""Standalone Studio editing/post-production storage for CS-NEXT-GEN.

Studio is independent from Workspace: it has its own data root, its own editing
Chat, and can start without a Workspace production sequence. Selected Workspace
or Conversation outputs may be explicitly transferred into Studio with their
source identity and provenance preserved.

Studio reuses the CS-owned editing, asset and render modules by keeping its own
private backing workspace/project inside the Studio data root. That mapping is
an implementation detail and is never exposed as a user Workspace.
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


def _read_json(path: Path, label: str) -> dict[str, Any]:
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
    return _read_json(directory / "session.json", "Sesi Studio")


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
        "Kamu adalah AI editing agent di Studio CS-NEXT-GEN, ruang post-production mandiri. "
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
        "Jawab ringkas dalam bahasa pengguna."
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
