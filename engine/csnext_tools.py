"""Allowlisted Workspace/Conversation domain tools for the CS-NEXT-GEN agent.

No shell, arbitrary path, network fetch, or external publishing is exposed here.
Each operation calls a typed domain module with Workspace/Conversation isolation.
"""
from __future__ import annotations

import json
import os
from typing import Any


MAX_RESULT_CHARS = 16_000

KNOWN_OPERATIONS = frozenset({
    "list_workspaces",
    "create_workspace",
    "get_workspace",
    "list_conversations",
    "create_conversation",
    "get_conversation",
    "update_conversation",
    "list_conversation_messages",
    "append_conversation_message",
    "list_conversation_outputs",
    "list_assets",
    "bind_studio_session_to_conversation",
    "list_studio_sessions",
    "create_studio_session",
    "get_studio_session",
    "update_studio_session",
    "list_studio_messages",
    "append_studio_message",
    "studio_chat_turn",
    "transfer_to_studio",
    "list_studio_assets",
    "get_studio_asset",
    "list_studio_compositions",
    "create_studio_composition",
    "get_studio_composition",
    "update_studio_composition",
    "studio_composition_action",
    "studio_captions",
    "studio_render_timeline",
    "studio_verify_render",
    "studio_render_media",
    "discover_sources",
    "discover_media",
    "capture_reference",
    "list_workspace_references",
    "create_workspace_reference",
    "list_workspace_knowledge",
    "create_workspace_knowledge",
    "get_agent_context",
    "start_agent_run",
    "list_agent_runs",
    "get_agent_run",
    "resume_agent_run",
    "approve_agent_run",
    "cancel_agent_run",
    "list_references",
    "create_reference",
    "analyze_reference",
    "update_reference",
    "list_research",
    "create_research",
    "update_research",
    "create_plan",
    "save_plan",
    "get_plan",
    "validate_plan",
    "build_edit_from_plan",
    "list_edits",
    "get_edit",
    "quality_check",
    "submit_render",
    "list_render_jobs",
    "get_render",
    "cancel_render",
    "retry_render",
    "create_content",
    "list_content",
    "get_content",
    "update_content",
    "create_manual_publication_package",
    "list_exports",
    "create_archive_export",
    "update_workspace_dna",
    "patch_workspace_dna",
})

LEGACY_OPERATION_ALIASES = {
    "list_projects": "list_conversations",
    "create_project": "create_conversation",
    "get_project": "get_conversation",
    "update_project": "update_conversation",
    "migrate_legacy_projects": "list_conversations",
}


def _required_text(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} wajib berupa teks")
    return value.strip()


def _resolve_workspace_id(args: dict[str, Any], active_workspace: str = "") -> str:
    from engine.workspaces import WorkspaceError, get_workspace, list_workspaces

    explicit = str(args.get("workspace_id") or "").strip()
    if explicit:
        get_workspace(explicit)
        return explicit

    active = str(active_workspace or "").strip()
    if active:
        try:
            get_workspace(active)
            return active
        except WorkspaceError:
            pass
    name = str(args.get("workspace_name") or active or "").strip()
    if name:
        matches = [
            row for row in list_workspaces()
            if str(row.get("name") or "").casefold() == name.casefold()
        ]
        if len(matches) == 1:
            return str(matches[0]["id"])
        if len(matches) > 1:
            raise ValueError("Nama Workspace ambigu; kirim workspace_id.")
    raise ValueError(
        "Workspace CS-NEXT-GEN belum dipilih. Panggil list_workspaces atau create_workspace "
        "terlebih dahulu; gunakan ID Workspace yang dikembalikan."
    )


def _resolve_project_id(workspace_id: str, args: dict[str, Any]) -> str:
    from engine.conversations import get_conversation, list_conversations

    explicit = str(args.get("conversation_id") or args.get("project_id") or "").strip()
    if explicit:
        list_conversations(workspace_id)
        get_conversation(workspace_id, explicit)
        return explicit
    title = str(args.get("conversation_title") or args.get("project_title") or "").strip()
    if title:
        matches = [row for row in list_conversations(workspace_id) if str(row.get("title") or "").casefold() == title.casefold()]
        if len(matches) == 1:
            return str(matches[0]["id"])
        if len(matches) > 1:
            raise ValueError("Judul Conversation ambigu; kirim conversation_id.")
    raise ValueError("conversation_id wajib. Panggil list_conversations untuk memperoleh ID.")


def _agent_run_summary(run: dict[str, Any]) -> dict[str, Any]:
    fields = (
        "run_id", "workspace_id", "status", "prompt",
        "created_at", "updated_at", "step", "pending_approval",
        "result", "error", "provider", "model",
    )
    summary = {key: run.get(key) for key in fields}
    summary["conversation_id"] = run.get("project_id")
    return summary


def _scoped_agent_run(args: dict[str, Any], active_workspace: str) -> dict[str, Any]:
    workspace_id = _resolve_workspace_id(args, active_workspace)
    run_id = _required_text(args, "run_id")
    from engine.agent_service import get_agent_run

    run = get_agent_run(run_id)
    if str(run.get("workspace_id") or "") != workspace_id:
        raise PermissionError("Agent run tidak berada di Workspace aktif.")
    conversation_id = str(args.get("conversation_id") or args.get("project_id") or "").strip()
    if conversation_id and str(run.get("project_id") or "") != conversation_id:
        raise PermissionError("Agent run tidak berada di Conversation aktif.")
    return run


def _safe_result(value: Any, *, max_chars: int = MAX_RESULT_CHARS) -> str:
    from engine.conversation_compat import publicize_conversation_scope
    value = publicize_conversation_scope(value)
    root = os.environ.get("CONTENTSTUDIO_ROOT", "")
    text = json.dumps(value, ensure_ascii=False, default=str)
    if root:
        text = text.replace(root, "[app-private]")
    if len(text) > max_chars:
        raise ValueError(
            f"Hasil tool melebihi batas aman ({len(text)} > {max_chars} karakter); "
            "persempit konteks atau ambil bagian yang relevan."
        )
    return text


def execute_csnext_tool(args: dict[str, Any], active_workspace: str = "") -> str:
    """Execute one explicit domain operation and return a bounded JSON result."""
    if not isinstance(args, dict):
        raise ValueError("Argumen domain tool harus berupa objek JSON")
    # The Android bridge supplies the selected CS-next scope out-of-band so a
    # model cannot accidentally fall back to a legacy Workspace or another ID.
    scoped_args = dict(args)
    active_workspace_id = os.environ.get("CSNEXT_ACTIVE_WORKSPACE_ID", "").strip()
    active_conversation_id = (
        os.environ.get("CSNEXT_ACTIVE_CONVERSATION_ID", "").strip()
        or os.environ.get("CSNEXT_ACTIVE_PROJECT_ID", "").strip()
    )
    if active_workspace_id:
        requested_workspace_id = str(scoped_args.get("workspace_id") or "").strip()
        if requested_workspace_id and requested_workspace_id != active_workspace_id:
            raise PermissionError("Tool ditolak: Workspace ID berbeda dari scope CS-next yang sedang dipilih.")
        scoped_args["workspace_id"] = active_workspace_id
    legacy_id = str(scoped_args.get("project_id") or "").strip()
    canonical_id = str(scoped_args.get("conversation_id") or "").strip()
    if legacy_id and canonical_id and legacy_id != canonical_id:
        raise PermissionError("Tool ditolak: alias Project berbeda dari Conversation aktif.")
    if legacy_id and not canonical_id:
        scoped_args["conversation_id"] = legacy_id
    if "project_title" in scoped_args and "conversation_title" not in scoped_args:
        scoped_args["conversation_title"] = scoped_args["project_title"]
    if "project_status" in scoped_args and "conversation_status" not in scoped_args:
        scoped_args["conversation_status"] = scoped_args["project_status"]
    if active_conversation_id:
        requested_conversation_id = str(scoped_args.get("conversation_id") or "").strip()
        if requested_conversation_id and requested_conversation_id != active_conversation_id:
            raise PermissionError("Tool ditolak: Conversation ID berbeda dari scope CS-next yang sedang dipilih.")
        scoped_args["conversation_id"] = active_conversation_id
    if scoped_args.get("conversation_id"):
        scoped_args["project_id"] = scoped_args["conversation_id"]
    args = scoped_args
    operation = _required_text(args, "operation")
    operation = LEGACY_OPERATION_ALIASES.get(operation, operation)
    args["operation"] = operation
    if operation not in KNOWN_OPERATIONS:
        raise ValueError(f"Operasi CS-next tidak dikenal: {operation}")

    if operation == "list_workspaces":
        from engine.workspaces import list_workspaces
        return _safe_result({"workspaces": list_workspaces()})

    if operation == "start_agent_run":
        from engine.agent_service import start_agent_run

        workspace_id = _resolve_workspace_id(args, active_workspace)
        conversation_id = _resolve_project_id(workspace_id, args)
        run = start_agent_run(
            workspace_id,
            _required_text(args, "prompt"),
            conversation_id,
            provider=str(args.get("provider") or ""),
            model=str(args.get("model") or ""),
        )
        return _safe_result({"run": _agent_run_summary(run)})

    if operation == "list_agent_runs":
        from engine.agent_service import list_agent_runs

        workspace_id = _resolve_workspace_id(args, active_workspace)
        try:
            limit = int(args.get("limit") or 50)
        except (TypeError, ValueError):
            raise ValueError("limit harus berupa integer")
        if not 1 <= limit <= 100:
            raise ValueError("limit harus berada pada rentang 1-100")
        return _safe_result({"runs": [_agent_run_summary(run) for run in list_agent_runs(workspace_id, limit=limit)]})

    if operation == "get_agent_run":
        return _safe_result({"run": _agent_run_summary(_scoped_agent_run(args, active_workspace))})

    if operation == "resume_agent_run":
        from engine.agent_service import resume_agent_run

        _scoped_agent_run(args, active_workspace)
        return _safe_result({"run": _agent_run_summary(resume_agent_run(_required_text(args, "run_id")))})

    if operation == "approve_agent_run":
        from engine.agent_service import approve_agent_run

        _scoped_agent_run(args, active_workspace)
        approved = args.get("approved")
        if not isinstance(approved, bool):
            raise ValueError("approved harus berupa boolean")
        return _safe_result({"run": _agent_run_summary(approve_agent_run(_required_text(args, "run_id"), approved))})

    if operation == "cancel_agent_run":
        from engine.agent_service import cancel_agent_run

        _scoped_agent_run(args, active_workspace)
        return _safe_result({"run": _agent_run_summary(cancel_agent_run(_required_text(args, "run_id")))})

    if operation == "create_workspace":
        from engine.workspaces import create_workspace
        description = args.get("description", "")
        dna = args.get("dna", {})
        if not isinstance(description, str):
            raise ValueError("description harus berupa teks")
        if dna is None:
            dna = {}
        if not isinstance(dna, dict):
            raise ValueError("dna harus berupa objek JSON")
        from engine.conversations import ensure_default_conversation
        result = create_workspace(
            _required_text(args, "name"),
            description,
            dna,
        )
        result["conversation"] = ensure_default_conversation(result["id"])
        return _safe_result(result)

    if operation == "bind_studio_session_to_conversation":
        from engine.studio import bind_studio_session_to_conversation
        workspace_id = _resolve_workspace_id(args, active_workspace)
        conversation_id = _required_text(args, "conversation_id")
        return _safe_result(bind_studio_session_to_conversation(workspace_id, conversation_id))

    if operation == "list_studio_sessions":
        from engine.studio import list_studio_sessions
        return _safe_result({"sessions": list_studio_sessions()})

    if operation == "create_studio_session":
        from engine.studio import create_studio_session
        return _safe_result(create_studio_session(
            _required_text(args, "title"), str(args.get("description") or ""),
        ))

    if operation == "get_studio_session":
        from engine.studio import get_studio_session
        return _safe_result(get_studio_session(_required_text(args, "studio_id")))

    if operation == "update_studio_session":
        from engine.studio import update_studio_session
        status = args.get("studio_status")
        return _safe_result(update_studio_session(
            _required_text(args, "studio_id"), title=args.get("title"),
            description=args.get("description"), status=status,
        ))

    if operation == "studio_chat_turn":
        from engine.studio import studio_chat_turn
        return _safe_result(studio_chat_turn(
            _required_text(args, "studio_id"), _required_text(args, "content"),
            provider=str(args.get("provider") or ""), model=str(args.get("model") or ""),
        ))
    if operation == "list_studio_messages":
        from engine.studio import list_studio_messages
        return _safe_result(list_studio_messages(
            _required_text(args, "studio_id"),
            limit=int(args.get("limit") or 100),
            since_seq=int(args.get("since_seq") or 0),
        ))

    if operation == "append_studio_message":
        from engine.studio import append_studio_message
        metadata = args.get("metadata")
        if metadata is not None and not isinstance(metadata, dict):
            raise ValueError("metadata harus berupa objek JSON")
        return _safe_result(append_studio_message(
            _required_text(args, "studio_id"),
            _required_text(args, "role"), _required_text(args, "content"), metadata=metadata,
        ))

    if operation == "list_studio_assets":
        from engine.studio import list_studio_assets
        return _safe_result({"assets": list_studio_assets(
            _required_text(args, "studio_id"), asset_type=args.get("asset_type"),
        )})

    if operation == "get_studio_asset":
        from engine.studio import get_studio_asset
        return _safe_result(get_studio_asset(
            _required_text(args, "studio_id"),
            _required_text(args, "asset_id"),
            verify_file=bool(args.get("verify_file") is True),
        ))

    if operation == "list_studio_compositions":
        from engine.studio import list_studio_compositions
        return _safe_result({"compositions": list_studio_compositions(_required_text(args, "studio_id"))})

    if operation == "create_studio_composition":
        from engine.studio import create_studio_composition
        data = args.get("data")
        if data is not None and not isinstance(data, dict):
            raise ValueError("data harus berupa objek JSON")
        return _safe_result(create_studio_composition(
            _required_text(args, "studio_id"), _required_text(args, "title"), data,
        ))

    if operation == "get_studio_composition":
        from engine.studio import get_studio_composition
        return _safe_result(get_studio_composition(
            _required_text(args, "studio_id"), _required_text(args, "composition_id"),
        ))

    if operation == "update_studio_composition":
        from engine.studio import update_studio_composition
        data = args.get("data")
        if data is not None and not isinstance(data, dict):
            raise ValueError("data harus berupa objek JSON")
        return _safe_result(update_studio_composition(
            _required_text(args, "studio_id"), _required_text(args, "composition_id"),
            title=args.get("title"), data=data,
        ))

    if operation == "studio_composition_action":
        from engine import studio as studio_domain
        studio_id = _required_text(args, "studio_id")
        composition_id = _required_text(args, "composition_id")
        action = _required_text(args, "studio_action")
        if action == "clip.add":
            return _safe_result(studio_domain.add_studio_clip(
                studio_id, composition_id, _required_text(args, "track_id"),
                clip_type=args.get("clip_type"), asset_id=args.get("asset_id"),
                title=str(args.get("title") or ""), start_ms=args.get("start_ms", 0),
                duration_ms=args.get("duration_ms"), source_in_ms=args.get("source_in_ms", 0),
                source_out_ms=args.get("source_out_ms"), properties=args.get("properties"),
                notes=str(args.get("notes") or ""), keyframes=args.get("keyframes"),
                transition_in=args.get("transition_in"), transition_out=args.get("transition_out"),
            ))
        if action == "clip.update":
            return _safe_result(studio_domain.update_studio_clip(
                studio_id, composition_id, _required_text(args, "track_id"),
                _required_text(args, "clip_id"),
                title=args.get("title"), notes=args.get("notes"),
                gain_db=args.get("gain_db"), fade_in_ms=args.get("fade_in_ms"),
                fade_out_ms=args.get("fade_out_ms"), properties=args.get("properties"),
                keyframes=args.get("keyframes"),
                **{key: args[key] for key in ("transition_in", "transition_out") if key in args},
            ))
        if action == "clip.split":
            return _safe_result(studio_domain.split_studio_clip(
                studio_id, composition_id, _required_text(args, "track_id"),
                _required_text(args, "clip_id"), args.get("at_ms"),
            ))
        if action == "clip.trim":
            return _safe_result(studio_domain.trim_studio_clip(
                studio_id, composition_id, _required_text(args, "track_id"),
                _required_text(args, "clip_id"), duration_ms=args.get("duration_ms"),
                source_in_ms=args.get("source_in_ms"), ripple=args.get("ripple", False) if isinstance(args.get("ripple", False), bool) else False,
            ))
        if action == "clip.move":
            return _safe_result(studio_domain.move_studio_clip(
                studio_id, composition_id, _required_text(args, "track_id"),
                _required_text(args, "clip_id"), target_track_id=args.get("target_track_id"),
                position=args.get("position"),
            ))
        if action == "clip.remove":
            return _safe_result(studio_domain.remove_studio_clip(
                studio_id, composition_id, _required_text(args, "track_id"),
                _required_text(args, "clip_id"), ripple=args.get("ripple", True) is True,
            ))
        if action == "track.add":
            return _safe_result(studio_domain.add_studio_track(
                studio_id, composition_id, _required_text(args, "name"),
                track_type=str(args.get("track_type") or "video"), order=args.get("order"),
            ))
        if action == "track.update":
            return _safe_result(studio_domain.update_studio_track(
                studio_id, composition_id, _required_text(args, "track_id"),
                name=args.get("name"), enabled=args.get("enabled"),
                muted=args.get("muted"), locked=args.get("locked"),
            ))
        raise ValueError(
            "Aksi komposisi Studio harus clip.add/update/split/trim/move/remove atau track.add/update"
        )

    if operation == "studio_captions":
        from engine import studio as studio_domain
        studio_id = _required_text(args, "studio_id")
        composition_id = _required_text(args, "composition_id")
        caption_action = _required_text(args, "caption_action")
        if caption_action == "list":
            return _safe_result(studio_domain.list_studio_captions(studio_id, composition_id))
        if caption_action == "export_srt":
            return _safe_result(studio_domain.export_studio_srt(studio_id, composition_id))
        if caption_action == "generate":
            return _safe_result(studio_domain.generate_studio_captions(
                studio_id, composition_id,
                chars_per_second=float(args.get("chars_per_second") or 14.0),
                min_duration_ms=int(args.get("min_duration_ms") or 1200),
                max_chars=int(args.get("max_chars") or 42),
                start_ms=int(args.get("start_ms") or 0),
                replace_existing=args.get("replace_existing", True) is not False,
            ))
        raise ValueError("caption_action harus list, generate, atau export_srt")

    if operation == "studio_render_timeline":
        from engine import studio as studio_domain
        return _safe_result(studio_domain.render_studio_composition(
            _required_text(args, "studio_id"), _required_text(args, "composition_id"),
            width=args.get("width"), height=args.get("height"),
            preview=args.get("preview", False) is True,
            preview_duration_ms=args.get("preview_duration_ms"),
            still_time_ms=args.get("still_time_ms"),
        ))

    if operation == "studio_verify_render":
        from engine import studio as studio_domain
        return _safe_result(studio_domain.verify_studio_render(
            _required_text(args, "studio_id"), _required_text(args, "render_id"),
        ))

    if operation == "studio_render_media":
        from engine import studio as studio_domain
        return _safe_result(studio_domain.render_studio_media(
            _required_text(args, "studio_id"), _required_text(args, "asset_id"),
            operation=_required_text(args, "render_operation"), options=args.get("options"),
        ))

    workspace_id = _resolve_workspace_id(args, active_workspace)

    if operation == "transfer_to_studio":
        from engine.studio import transfer_from_workspace
        conversation_id = _resolve_project_id(workspace_id, args)
        asset_ids = args.get("asset_ids", [])
        edit_ids = args.get("edit_ids", [])
        content_ids = args.get("content_ids", [])
        for value, label in ((asset_ids, "asset_ids"), (edit_ids, "edit_ids"), (content_ids, "content_ids")):
            if not isinstance(value, list):
                raise ValueError(f"{label} harus berupa daftar")
        return _safe_result(transfer_from_workspace(
            workspace_id, conversation_id, title=args.get("title"),
            asset_ids=asset_ids, edit_ids=edit_ids, content_ids=content_ids,
        ))

    if operation == "list_conversations":
        from engine.conversations import list_conversations
        return _safe_result({"conversations": list_conversations(workspace_id)})

    if operation == "create_conversation":
        from engine.conversations import create_conversation
        brief = args.get("brief", "")
        if not isinstance(brief, str):
            raise ValueError("brief harus berupa teks")
        overrides = args.get("creative_overrides")
        if overrides is not None and not isinstance(overrides, dict):
            raise ValueError("creative_overrides harus berupa objek JSON")
        return _safe_result(create_conversation(
            workspace_id, _required_text(args, "title"), brief, creative_overrides=overrides,
        ))

    if operation == "get_conversation":
        from engine.conversations import get_conversation
        conversation_id = _required_text(args, "conversation_id")
        return _safe_result(get_conversation(workspace_id, conversation_id))

    if operation == "update_conversation":
        from engine.conversations import update_conversation
        conversation_id = _required_text(args, "conversation_id")
        context = args.get("conversation_context")
        if context is not None and not isinstance(context, dict):
            raise ValueError("conversation_context harus berupa objek JSON")
        return _safe_result(update_conversation(
            workspace_id, conversation_id,
            title=args.get("title"), brief=args.get("brief"),
            status=args.get("conversation_status"), context=context,
        ))

    if operation == "list_conversation_messages":
        from engine.conversations import list_conversation_messages
        conversation_id = _required_text(args, "conversation_id")
        return _safe_result(list_conversation_messages(
            workspace_id, conversation_id,
            limit=int(args.get("limit") or 100),
            since_seq=int(args.get("since_seq") or 0),
            tail=args.get("tail") is True,
        ))

    if operation == "append_conversation_message":
        from engine.conversations import append_conversation_message
        conversation_id = _required_text(args, "conversation_id")
        metadata = args.get("metadata")
        if metadata is not None and not isinstance(metadata, dict):
            raise ValueError("metadata harus berupa objek JSON")
        return _safe_result(append_conversation_message(
            workspace_id, conversation_id,
            _required_text(args, "role"), _required_text(args, "content"),
            metadata=metadata,
        ))

    if operation == "migrate_legacy_projects":
        from engine.conversations import migrate_legacy_projects
        return _safe_result(migrate_legacy_projects(workspace_id))

    if operation == "discover_sources":
        from engine.research_discovery import search_public_sources
        return _safe_result(search_public_sources(
            _required_text(args, "query"),
            provider=str(args.get("search_provider") or "wikipedia"),
            limit=int(args.get("limit") or 10),
            offset=int(args.get("offset") or 0),
            timeout=float(args.get("timeout") or 8.0),
        ))

    if operation == "discover_media":
        from engine.research_discovery import search_media_sources
        return _safe_result(search_media_sources(
            _required_text(args, "query"),
            media_type=str(args.get("media_type") or "image"),
            limit=int(args.get("limit") or 10),
            timeout=float(args.get("timeout") or 8.0),
        ))

    if operation == "get_workspace":
        from engine.workspaces import get_workspace
        return _safe_result(get_workspace(workspace_id))

    if operation in {"update_workspace_dna", "patch_workspace_dna"}:
        raise PermissionError(
            "AI tidak boleh menulis atau mengubah DNA Workspace secara langsung. "
            "AI dapat menyusun usulan; penyimpanan DNA harus dilakukan melalui aksi UI Workspace oleh pengguna."
        )

    if operation == "list_workspace_references":
        from engine.workspace_library import list_workspace_references
        return _safe_result({"references": list_workspace_references(workspace_id)})

    if operation == "create_workspace_reference":
        from engine.workspace_library import create_workspace_reference
        return _safe_result(create_workspace_reference(
            workspace_id,
            _required_text(args, "title"),
            source_url=str(args.get("source_url") or ""),
            source_type=str(args.get("source_type") or "website"),
            creator=str(args.get("creator") or ""),
            notes=str(args.get("notes") or ""),
            tags=args.get("tags") if isinstance(args.get("tags"), list) else [],
        ))

    if operation == "list_workspace_knowledge":
        from engine.workspace_knowledge import list_workspace_knowledge
        return _safe_result({"knowledge": list_workspace_knowledge(workspace_id)})

    if operation == "create_workspace_knowledge":
        from engine.workspace_knowledge import create_workspace_knowledge
        source_ids = args.get("source_reference_ids")
        if not isinstance(source_ids, list):
            raise ValueError("source_reference_ids harus berupa daftar ID Referensi")
        return _safe_result(create_workspace_knowledge(
            workspace_id,
            _required_text(args, "title"),
            _required_text(args, "statement"),
            source_reference_ids=source_ids,
            category=str(args.get("category") or "general"),
            status=str(args.get("knowledge_status") or "candidate"),
            notes=str(args.get("notes") or ""),
            tags=args.get("tags") if isinstance(args.get("tags"), list) else [],
        ))

    if operation == "list_conversation_outputs":
        from engine.asset_records import list_assets
        from engine.content import list_contents
        from engine.editing import list_edit_projects
        conversation_id = _resolve_project_id(workspace_id, args)
        return _safe_result({
            "conversation_id": conversation_id,
            "assets": list_assets(workspace_id, conversation_id),
            "compositions": list_edit_projects(workspace_id, conversation_id),
            "content": list_contents(workspace_id, conversation_id),
        }, max_chars=64_000)

    if operation == "list_assets":
        from engine.asset_records import list_assets
        conversation_id = _resolve_project_id(workspace_id, args)
        asset_type = args.get("asset_type")
        return _safe_result({"assets": list_assets(workspace_id, conversation_id, asset_type=asset_type)})

    if operation == "get_agent_context":
        from engine.agent_context import build_agent_context
        project_id = _resolve_project_id(workspace_id, args)
        context = build_agent_context(
            workspace_id,
            project_id,
            current_instruction=_required_text(args, "current_instruction"),
        )
        # The system_prompt already contains the bounded JSON context. Do not
        # duplicate the full context object in the tool result.
        context.pop("context", None)
        return _safe_result(context, max_chars=64_000)

    if operation == "update_conversation":
        from engine.conversations import update_conversation
        conversation_id = _resolve_project_id(workspace_id, args)
        context = args.get("context")
        return _safe_result(update_conversation(
            workspace_id,
            conversation_id,
            title=args.get("title"),
            brief=args.get("brief"),
            status=args.get("conversation_status"),
            context=context if isinstance(context, dict) else None,
        ))

    project_id = _resolve_project_id(workspace_id, args)

    if operation == "list_references":
        from engine.references import list_references
        return _safe_result({"references": list_references(workspace_id, project_id)})

    if operation == "create_reference":
        from engine.references import create_reference
        return _safe_result(create_reference(
            workspace_id, project_id, _required_text(args, "title"),
            source_url=str(args.get("source_url") or ""),
            source_type=str(args.get("source_type") or "website"),
            creator=str(args.get("creator") or ""),
            notes=str(args.get("notes") or ""),
            tags=args.get("tags") if isinstance(args.get("tags"), list) else [],
        ))

    if operation == "capture_reference":
        from engine.references import create_reference, update_reference
        from engine.source_capture import capture_source
        source_url = _required_text(args, "source_url")
        captured = capture_source(source_url)
        title = str(args.get("title") or captured.get("title") or source_url)
        record = create_reference(
            workspace_id, project_id, title,
            source_url=source_url,
            source_type=str(args.get("source_type") or "website"),
            creator=str(args.get("creator") or ""),
            notes=str(args.get("notes") or ""),
            tags=args.get("tags") if isinstance(args.get("tags"), list) else [],
        )
        analysis = {
            "capture_status": captured.get("capture_state", "captured"),
            "captured_at": captured.get("captured_at", ""),
            "content_type": captured.get("content_type", ""),
            "http_status": captured.get("http_status", 0),
            "body_bytes": captured.get("body_bytes", 0),
            "verification_state": captured.get("verification_state", "not_verified"),
            "final_url": captured.get("final_url", source_url),
            "sha256": captured.get("text_sha256", ""),
            "text_excerpt": str(captured.get("text") or "")[:12_000],
        }
        updated = update_reference(
            workspace_id, project_id, record["id"], analysis=analysis
        )
        return _safe_result({
            "reference": updated,
            "capture": {
                "title": captured.get("title", ""),
                "content_type": captured.get("content_type", ""),
                "captured_at": captured.get("captured_at", ""),
                "sha256": captured.get("text_sha256", ""),
                "text_excerpt": str(captured.get("text") or "")[:12_000],
            },
            "notice": "Source capture is provenance, not independent fact verification.",
        })

    if operation == "analyze_reference":
        from engine.references import get_reference
        from engine.reference_intelligence import (
            analyze_reference_text, build_reference_analysis_prompt,
        )
        reference_id = _required_text(args, "reference_id")
        reference = get_reference(workspace_id, project_id, reference_id)
        captured = reference.get("analysis") if isinstance(reference.get("analysis"), dict) else {}
        source_text = str(captured.get("text_excerpt") or "").strip()
        if not source_text:
            raise ValueError(
                "Referensi belum memiliki teks hasil capture. Capture sumber atau lampirkan transkrip terlebih dahulu."
            )
        lexical = analyze_reference_text(
            source_text,
            title=str(reference.get("title") or ""),
            source_url=str(reference.get("source_url") or ""),
            source_type=str(reference.get("source_type") or "unknown"),
        )
        analysis_prompt = build_reference_analysis_prompt(
            title=str(reference.get("title") or ""),
            source_url=str(reference.get("source_url") or ""),
            source_type=str(reference.get("source_type") or "unknown"),
            captured_text=source_text,
            lexical_analysis=lexical,
        )
        return _safe_result({
            "reference_id": reference_id,
            "lexical_analysis": lexical,
            "analysis_prompt": analysis_prompt,
            "notice": "Ini analisis sinyal teks. Analisis semantik harus memisahkan observasi, interpretasi, dan hal yang tidak diketahui; jangan mengklaim melihat visual/audio yang tidak tersedia.",
        }, max_chars=64_000)

    if operation == "update_reference":
        from engine.references import update_reference
        analysis = args.get("analysis")
        if analysis is not None and not isinstance(analysis, dict):
            raise ValueError("analysis harus berupa objek JSON")
        tags = args.get("tags")
        if tags is not None and not isinstance(tags, list):
            raise ValueError("tags harus berupa daftar")
        return _safe_result(update_reference(
            workspace_id, project_id, _required_text(args, "reference_id"),
            title=args.get("title"), source_url=args.get("source_url"),
            source_type=args.get("source_type"), creator=args.get("creator"),
            notes=args.get("notes"), tags=tags, status=args.get("reference_status"),
            analysis=analysis,
        ))

    if operation == "list_research":
        from engine.research import list_research_items
        return _safe_result({"research": list_research_items(workspace_id, project_id)})

    if operation == "create_research":
        from engine.research import create_research_item
        reference_ids = args.get("reference_ids")
        if not isinstance(reference_ids, list):
            raise ValueError("reference_ids harus berupa daftar ID Referensi")
        return _safe_result(create_research_item(
            workspace_id, project_id, _required_text(args, "claim"),
            assessment=str(args.get("assessment") or ""),
            reference_ids=reference_ids,
            verdict=str(args.get("verdict") or "unverified"),
            limitations=str(args.get("limitations") or ""),
        ))

    if operation == "update_research":
        from engine.research import update_research_item
        research_id = _required_text(args, "research_id")
        return _safe_result(update_research_item(
            workspace_id, project_id, research_id,
            claim=args.get("claim"),
            assessment=args.get("assessment"),
            reference_ids=args.get("reference_ids"),
            verdict=args.get("verdict"),
            limitations=args.get("limitations"),
        ))

    if operation in {"create_plan", "save_plan"}:
        from engine.planning import create_plan, save_plan
        concept = args.get("concept")
        if not isinstance(concept, dict):
            raise ValueError("concept harus berupa objek JSON")
        script = args.get("script") if isinstance(args.get("script"), list) else []
        scenes = args.get("scenes") if isinstance(args.get("scenes"), list) else []
        fn = create_plan if operation == "create_plan" else save_plan
        return _safe_result(fn(
            workspace_id, project_id, concept=concept, script=script, scenes=scenes
        ))

    if operation == "get_plan":
        from engine.planning import get_plan
        return _safe_result(get_plan(workspace_id, project_id))

    if operation == "validate_plan":
        from engine.planning import validate_plan
        return _safe_result(validate_plan(workspace_id, project_id))

    if operation == "build_edit_from_plan":
        from engine.editing import build_edit_project_from_plan
        return _safe_result(build_edit_project_from_plan(
            workspace_id, project_id,
            title=args.get("title"),
            settings=args.get("settings") if isinstance(args.get("settings"), dict) else None,
            scene_plan_revision=args.get("scene_plan_revision"),
        ))

    if operation == "list_edits":
        from engine.editing import list_edit_projects
        return _safe_result({"edit_projects": list_edit_projects(workspace_id, project_id)})

    if operation == "get_edit":
        from engine.editing import get_edit_project
        return _safe_result(get_edit_project(
            workspace_id, project_id, _required_text(args, "edit_id")
        ))

    if operation == "quality_check":
        from engine.quality_control import build_project_qc_report
        return _safe_result(build_project_qc_report(
            workspace_id, project_id,
            edit_project_id=args.get("edit_id"),
            render_id=args.get("render_id"),
        ))

    if operation == "submit_render":
        from engine.render_queue import submit_render_job
        render_kind = str(args.get("render_kind") or "timeline")
        render_data = args.get("render_data")
        if not isinstance(render_data, dict):
            raise ValueError("render_data harus berupa objek")
        return _safe_result(submit_render_job(
            workspace_id, project_id, render_kind, render_data
        ))

    if operation == "list_render_jobs":
        from engine.render_queue import list_render_jobs
        return _safe_result(list_render_jobs(
            workspace_id, project_id,
            edit_project_id=args.get("edit_id"),
            limit=int(args.get("limit") or 20),
        ))

    if operation == "get_render":
        from engine.render_queue import get_render_job
        return _safe_result(get_render_job(
            workspace_id, project_id, _required_text(args, "render_id")
        ))

    if operation == "cancel_render":
        from engine.render_queue import cancel_render_job
        return _safe_result(cancel_render_job(
            workspace_id, project_id, _required_text(args, "render_id")
        ))

    if operation == "retry_render":
        from engine.render_queue import retry_render_job
        return _safe_result(retry_render_job(
            workspace_id, project_id, _required_text(args, "render_id")
        ))

    if operation == "create_content":
        from engine.content import create_content
        return _safe_result(create_content(
            workspace_id, project_id, _required_text(args, "title"),
            content_type=_required_text(args, "content_type"),
            body=str(args.get("body") or ""),
            summary=str(args.get("summary") or ""),
            status="draft",
            language=str(args.get("language") or "id"),
            tags=args.get("tags") if isinstance(args.get("tags"), list) else [],
            media_asset_ids=args.get("media_asset_ids") if isinstance(args.get("media_asset_ids"), list) else [],
            platform_variants=args.get("platform_variants") if isinstance(args.get("platform_variants"), list) else [],
        ))

    if operation == "list_content":
        from engine.content import list_contents
        return _safe_result({"content": list_contents(workspace_id, project_id)})

    if operation == "get_content":
        from engine.content import get_content
        return _safe_result(get_content(
            workspace_id, project_id, _required_text(args, "content_id")
        ))

    if operation == "update_content":
        from engine.content import update_content
        status = args.get("content_status")
        if status not in (None, "idea", "draft", "in_review", "approved", "archived"):
            raise ValueError("Status content tidak diizinkan; publikasi eksternal tetap manual.")
        if status == "approved":
            raise PermissionError("AI tidak dapat menyetujui content. Approval hanya boleh dilakukan melalui aksi UI pengguna.")
        return _safe_result(update_content(
            workspace_id, project_id, _required_text(args, "content_id"),
            title=args.get("title"),
            content_type=args.get("content_type"),
            body=args.get("body"),
            summary=args.get("summary"),
            status=status,
            language=args.get("language"),
            tags=args.get("tags"),
            media_asset_ids=args.get("media_asset_ids"),
            platform_variants=args.get("platform_variants"),
        ))

    if operation == "create_manual_publication_package":
        from engine.publication_package import prepare_manual_publication
        return _safe_result(prepare_manual_publication(
            workspace_id, project_id, _required_text(args, "content_id"),
            platform=_required_text(args, "platform"),
            account_id=str(args.get("account_id") or "") or None,
            format=str(args.get("format") or ""),
        ))

    if operation == "list_exports":
        from engine.export_package import list_exports
        return _safe_result(list_exports(workspace_id, project_id))

    if operation == "create_archive_export":
        from engine.export_package import create_archive_export
        return _safe_result(create_archive_export(
            workspace_id, project_id, _required_text(args, "content_id")
        ))

    raise ValueError(f"Operasi CS-NEXT-GEN tidak dikenal atau tidak diizinkan: {operation}")
