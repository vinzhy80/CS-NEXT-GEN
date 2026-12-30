"""Assemble bounded, Workspace-and-Conversation-scoped context for agent execution.

This module prepares context only. It does not call a model or claim that
research, tool execution, or content generation has occurred.
"""
from __future__ import annotations

import json
import re
from typing import Any

from engine.asset_records import list_assets
from engine.artifacts import get_artifact_version, list_artifacts
from engine.content import list_contents
from engine.conversations import list_conversation_messages
from engine.evidence import is_snapshot_valid, is_provenance_snapshot_valid
from engine.jobs import list_jobs
from engine.planning import get_plan
from engine.conversations import get_conversation, list_conversations
from engine.conversation_compat import publicize_conversation_scope
from engine.references import list_references
from engine.research import (assess_fact_verification, assess_source_independence, assess_source_quality,
    list_research_items, get_research_review_state, is_research_integrity_valid, summarize_claim_corroboration)
from engine.workspace_knowledge import list_project_knowledge
from engine.workspace_library import get_workspace_reference, list_project_reference_links
from engine.workspace_assets import list_project_asset_links
from engine.workspace_accounts import list_project_account_links
from engine.account_performance import (
    analyze_account_performance_trend, analyze_content_performance_cohorts,
    compare_account_performance, list_account_performance,
)
from engine.workspaces import WorkspaceError, get_workspace

MAX_CONTEXT_CHARS = 48_000
MAX_RECORDS_PER_KIND = 30


def _tokens(value: str) -> set[str]:
    return {token for token in re.findall(r"\w+", value.casefold()) if len(token) > 1}


def _select(
    records: list[dict[str, Any]], fields: tuple[str, ...],
    query_terms: set[str] | None = None,
) -> list[dict[str, Any]]:
    selected = [
        {key: record[key] for key in fields if key in record}
        for record in records
    ]
    if query_terms:
        def rank(item: dict[str, Any]) -> tuple[int, str]:
            encoded = json.dumps(item, ensure_ascii=False, sort_keys=True)
            score = len(query_terms.intersection(_tokens(encoded)))
            freshness = str(item.get("updated_at", item.get("created_at", "")))
            return score, freshness
        selected.sort(key=rank, reverse=True)
    return selected[:MAX_RECORDS_PER_KIND]


def build_agent_context(
    workspace_id: str,
    project_id: str,
    *,
    current_instruction: str,
    max_chars: int = MAX_CONTEXT_CHARS,
    agent_interface: str = "chat",
) -> dict[str, Any]:
    """Build agent context from one Workspace and one of its Conversations."""
    if not isinstance(current_instruction, str) or not current_instruction.strip():
        raise WorkspaceError("Instruksi pengguna wajib diisi")
    if agent_interface not in {"chat", "mcp", "studio"}:
        raise WorkspaceError("agent_interface harus chat, mcp, atau studio")
    if isinstance(max_chars, bool) or not isinstance(max_chars, int) or not 2_000 <= max_chars <= MAX_CONTEXT_CHARS:
        raise WorkspaceError(f"Batas konteks harus 2000–{MAX_CONTEXT_CHARS} karakter")

    workspace = get_workspace(workspace_id)
    list_conversations(workspace_id)  # migrate legacy work records before resolving scope
    conversation = get_conversation(workspace_id, project_id)
    # Conversation transcript is first-class working context, not merely a
    # renamed Project brief. Read only the latest bounded user/assistant turns.
    try:
        transcript_meta = list_conversation_messages(workspace_id, project_id, limit=1)
    except WorkspaceError as exc:
        # Legacy Project-only records remain readable during migration. They
        # have no Conversation transcript until the migration creates one.
        if str(exc) != "Conversation tidak ditemukan":
            raise
        transcript_meta = {"total": 0, "messages": []}
    transcript_total = int(transcript_meta.get("total", 0))
    transcript = list_conversation_messages(
        workspace_id,
        project_id,
        limit=8,
        since_seq=max(0, transcript_total - 8),
    ) if transcript_total else {"messages": []}
    conversation_messages = [
        {
            "seq": item.get("seq"),
            "role": item.get("role"),
            "content": str(item.get("content") or "")[-1_200:],
            "created_at": item.get("created_at", ""),
        }
        for item in transcript.get("messages", [])
        if isinstance(item, dict) and item.get("role") in {"user", "assistant"}
    ]
    references = list_references(workspace_id, project_id)
    for linked in list_project_reference_links(workspace_id, project_id):
        reference = dict(linked["reference"])
        reference["source_scope"] = "workspace_library"
        reference["linked_at"] = linked.get("linked_at", "")
        # Replace or append reference with source_scope
        for i in range(len(references)):
            if references[i].get("id") == linked["reference"]["id"]:
                references[i] = reference
                break
        else:
            references.append(reference)
    research = list_research_items(workspace_id, project_id)
    knowledge = [
        item for item in list_project_knowledge(workspace_id, project_id)
        if item["knowledge"].get("status") != "deprecated"
    ]
    assets = list_assets(workspace_id, project_id)
    project_asset_ids = {item.get("id") for item in assets}
    linked_asset_metadata = {}
    for linked in list_project_asset_links(workspace_id, project_id):
        asset = dict(linked["asset"])
        linked_asset_metadata[asset.get("id")] = linked.get("link", {}).get("linked_at", "")
        if asset.get("id") not in project_asset_ids:
            assets.append(asset)
    for asset in assets:
        if asset.get("id") in linked_asset_metadata:
            asset["source_scope"] = "workspace_library"
            asset["linked_at"] = linked_asset_metadata[asset["id"]]
    contents = list_contents(workspace_id, project_id)
    jobs = list_jobs(workspace_id, project_id)
    account_links = list_project_account_links(workspace_id, project_id)
    social_accounts = []
    for linked in account_links:
        account = dict(linked["account"])
        if account.get("status") == "archived":
            continue
        account["linked_at"] = linked.get("linked_at", "")
        social_accounts.append(account)
    stored_artifacts = list_artifacts(workspace_id, project_id)
    stored_artifact_map = {item.get("id"): item for item in stored_artifacts}

    def is_active_artifact(item: dict[str, Any]) -> bool:
        if item.get("status") in {"rejected", "archived"}:
            return False
        for parent_id in (item.get("concept_id"), item.get("script_id")):
            if not parent_id:
                continue
            parent = stored_artifact_map.get(parent_id)
            if parent is None or parent.get("status") in {"rejected", "archived"}:
                return False
        return True

    artifacts = [item for item in stored_artifacts if is_active_artifact(item)]
    query_material = " ".join((
        current_instruction,
        " ".join(item["content"] for item in conversation_messages),
        conversation.get("title", ""), conversation.get("brief", ""),
        json.dumps(workspace.get("dna", {}), ensure_ascii=False),
            ))
    query_terms = _tokens(query_material)
    performance_terms = {
        "performance", "performa", "views", "view", "reach", "engagement",
        "retention", "watchtime", "watch", "analytics", "analitik", "insight",
        "perbandingan", "bandingkan", "metrik", "metric", "konten", "content",
        "format", "variant", "cohort",
    }
    include_performance = bool(query_terms & performance_terms)
    if include_performance:
        for account in social_accounts:
            account["performance_snapshots"] = list_account_performance(
                workspace_id, account_id=account["id"], limit=5
            )
            if len(account["performance_snapshots"]) >= 2:
                try:
                    account["performance_comparison"] = compare_account_performance(
                        workspace_id,
                        account["performance_snapshots"][0]["id"],
                        account["performance_snapshots"][1]["id"],
                    )
                except WorkspaceError as exc:
                    account["performance_comparison_unavailable"] = str(exc)
            if len(account["performance_snapshots"]) >= 3:
                account["performance_trend"] = analyze_account_performance_trend(
                    workspace_id, account["id"], limit=12
                )
            account["performance_cohorts"] = analyze_content_performance_cohorts(
                workspace_id, account["id"], metric="views", limit=100, min_contents=2
            )

    # A linked Workspace Knowledge item may cite Workspace sources that are
    # not independently linked to this Project. Include those sources as
    # provenance for the Knowledge record without granting general Project access.
    known_reference_ids = {item.get("id") for item in references}
    for linked_knowledge in knowledge:
        for reference_id in linked_knowledge["knowledge"].get("source_reference_ids", []):
            if reference_id in known_reference_ids:
                continue
            source = get_workspace_reference(workspace_id, reference_id)
            source["source_scope"] = "workspace_knowledge_source"
            references.append(source)
            known_reference_ids.add(reference_id)

    reference_fields = (
        "id", "title", "source_url", "source_type", "creator", "notes",
        "tags", "status", "analysis", "source_scope", "linked_at", "created_at", "updated_at",
    )
    selected_research = _select(research, (
        "id", "claim", "assessment", "reference_ids", "verdict", "verification_state",
        "limitations", "reference_snapshots", "captures", "evidence", "source_assessments", "human_review", "capture_attempts", "discovery_candidates", "discovery_sessions", "created_at", "updated_at",
    ), query_terms)
    selected_knowledge = _select([item["knowledge"] for item in knowledge], (
        "id", "title", "statement", "category", "status",
        "source_reference_ids", "source_snapshots", "notes", "tags", "provenance", "provenance_snapshot", "created_at", "updated_at",
    ), query_terms)
    for item in selected_research:
        raw_candidates = item.pop("discovery_candidates", [])
        item["discovery_candidates"] = [
            {
                "id": candidate.get("id"),
                "canonical_url": candidate.get("canonical_url"),
                "title": candidate.get("title", ""),
                "snippet": candidate.get("snippet", "")[:1500] if isinstance(candidate.get("snippet"), str) else "",
                "publisher": candidate.get("publisher", ""),
                "author": candidate.get("author", ""),
                "published_at": candidate.get("published_at", ""),
                "candidate_state": candidate.get("candidate_state", "discovered"),
                "reference_id": candidate.get("reference_id"),
                "discovery_sources": [
                    {key: source.get(key) for key in ("provider", "query", "seen_at") if key in source}
                    for source in candidate.get("discovery_sources", [])[-10:]
                    if isinstance(source, dict)
                ] if isinstance(candidate.get("discovery_sources", []), list) else [],
                "trust_state": "unverified_candidate",
            }
            for candidate in raw_candidates[-100:]
            if isinstance(candidate, dict)
        ] if isinstance(raw_candidates, list) else []
        raw_sessions = item.pop("discovery_sessions", [])
        item["discovery_sessions"] = [
            {key: session.get(key) for key in ("provider", "query", "received_count", "accepted_count", "discovered_at") if key in session}
            for session in raw_sessions[-20:] if isinstance(session, dict)
        ] if isinstance(raw_sessions, list) else []
        # Older records lack this field; never infer verification from their verdict.
        item["verification_state"] = "assessment_only"
        integrity_valid = is_research_integrity_valid(item)
        item["source_integrity_state"] = "valid" if integrity_valid else "invalid"
        review_state = get_research_review_state(item)
        if not integrity_valid and review_state == "current":
            review_state = "stale"
        item["human_review_state"] = review_state
        review = item.get("human_review") if review_state == "current" else None
        item["human_review"] = review
        raw_attempts = item.get("capture_attempts", [])
        item["capture_attempts"] = [
            {
                "reference_id": attempt.get("reference_id"),
                "state": attempt.get("state"),
                "error": attempt.get("error", ""),
                "attempted_at": attempt.get("attempted_at"),
            }
            for attempt in raw_attempts[-10:]
            if isinstance(attempt, dict)
            and attempt.get("state") in {"captured", "failed"}
        ] if isinstance(raw_attempts, list) else []
        # Do not send entire captured pages to the model. Pass capture identity,
        # digest and metadata plus exact claim excerpts with stable locators.
        captured_list = []
        full_captures = item.get("captures", []) if integrity_valid else []
        item.pop("captures", None)
        for capture in full_captures:
            if not isinstance(capture, dict):
                continue
            source_quality = assess_source_quality(capture)
            captured_list.append({
                key: capture.get(key)
                for key in (
                    "reference_id", "reference_title", "requested_url", "final_url",
                    "http_status", "content_type", "title", "text_sha256",
                    "body_bytes", "captured_at", "duration_ms", "capture_state",
                    "verification_state",
                )
                if key in capture
            } | ({
                "quality_assessment": {
                    "method": capture["quality_assessment"].get("method"),
                    "signals": [
                        {"code": signal.get("code"), "status": signal.get("status"), "detail": signal.get("detail")}
                        for signal in capture["quality_assessment"].get("signals", [])
                        if isinstance(signal, dict) and signal.get("status") in {"pass", "warning"}
                    ][:10],
                    "limitations": [value for value in capture["quality_assessment"].get("limitations", []) if isinstance(value, str)][:5],
                },
                "source_quality": {
                    "method": source_quality.get("method"),
                    "origin": source_quality.get("origin"),
                    "quality_tier": source_quality.get("quality_tier"),
                    "signals_passed": source_quality.get("signals_passed"),
                    "signals_total": source_quality.get("signals_total"),
                    "signals": [
                        {"code": s.get("code"), "status": s.get("status"), "detail": s.get("detail")}
                        for s in source_quality.get("signals", [])
                        if isinstance(s, dict)
                    ][:10],
                    "limitations": [value for value in source_quality.get("limitations", []) if isinstance(value, str)][:5],
                }
            }))
        item["source_captures"] = captured_list
        raw_assessments = item.pop("source_assessments", [])
        captures_by_reference = {capture.get("reference_id"): capture
                                 for capture in item.get("source_captures", []) if isinstance(capture, dict)}
        item["source_assessments"] = [
            {key: assessment.get(key) for key in (
        "id", "reference_id", "reviewer", "publisher_name", "author_name",
        "source_role", "independence_group", "relationship", "methodology",
        "expertise", "editorial_standards", "funding_disclosure", "notes",
        "assessment_kind", "limitations", "assessed_at", "capture_text_sha256",
    ) if key in assessment} | {
                "state": "current" if captures_by_reference.get(assessment.get("reference_id"), {}).get("text_sha256") == assessment.get("capture_text_sha256") else "stale"
            }
            for assessment in raw_assessments if isinstance(assessment, dict)
        ][:30] if isinstance(raw_assessments, list) else []
        item["claim_evidence"] = [
            {
                key: evidence.get(key)
                for key in (
                    "id", "reference_id", "relation", "quote", "locator",
                    "source_text_sha256", "created_at",
                )
                if key in evidence
            }
            for evidence in (item.pop("evidence", []) if integrity_valid else [])
        ]
        item["corroboration_summary"] = summarize_claim_corroboration({
            "captures": item.get("source_captures", []),
            "source_assessments": item.get("source_assessments", []),
            "evidence": item.get("claim_evidence", []),
        })
        item["source_independence"] = assess_source_independence(full_captures, item.get("source_assessments", []))
        item["fact_verification"] = assess_fact_verification({
            "captures": full_captures,
            "source_assessments": item.get("source_assessments", []),
            "evidence": item.get("claim_evidence", []),
        })
        snapshots = item.get("reference_snapshots", [])
        valid_ids = {
            snapshot.get("reference_id") for snapshot in snapshots
            if is_snapshot_valid(snapshot)
        }
        invalid_ids = {
            snapshot.get("reference_id") for snapshot in snapshots
            if not is_snapshot_valid(snapshot)
        }
        item["missing_reference_snapshot_ids"] = [
            reference_id for reference_id in item.get("reference_ids", [])
            if reference_id not in valid_ids and reference_id not in invalid_ids
        ]
        item["invalid_reference_snapshot_ids"] = [
            reference_id for reference_id in item.get("reference_ids", [])
            if reference_id in invalid_ids
        ]
    for item in selected_knowledge:
        snapshots = item.get("source_snapshots", [])
        valid_ids = {
            snapshot.get("reference_id") for snapshot in snapshots
            if is_snapshot_valid(snapshot)
        }
        invalid_ids = {
            snapshot.get("reference_id") for snapshot in snapshots
            if not is_snapshot_valid(snapshot)
        }
        item["missing_source_snapshot_ids"] = [
            reference_id for reference_id in item.get("source_reference_ids", [])
            if reference_id not in valid_ids and reference_id not in invalid_ids
        ]
        item["invalid_source_snapshot_ids"] = [
            reference_id for reference_id in item.get("source_reference_ids", [])
            if reference_id in invalid_ids
        ]
        provenance_snapshot = item.get("provenance_snapshot")
        provenance = item.get("provenance") or {}
        item["provenance_snapshot_valid"] = (
            is_provenance_snapshot_valid(provenance_snapshot)
            and provenance_snapshot.get("research", {}).get("id") == provenance.get("research_id")
            and provenance_snapshot.get("research", {}).get("project_id") == provenance.get("project_id")
            if provenance_snapshot is not None else None
        )
    selected_jobs = _select(jobs, (
        "id", "type", "title", "status", "input", "checkpoint", "result",
        "outputs", "error", "attempt", "max_attempts", "created_at",
        "updated_at", "started_at", "finished_at",
    ), query_terms)
    required_reference_ids = {
        reference_id
        for item in selected_research
        for reference_id in item.get("reference_ids", [])
    }
    required_reference_ids.update(
        reference_id
        for item in selected_knowledge
        for reference_id in item.get("source_reference_ids", [])
    )
    required_references = [item for item in references if item.get("id") in required_reference_ids]
    selected_references = _select(required_references, reference_fields, query_terms)
    selected_reference_ids = {item.get("id") for item in selected_references}
    if len(selected_references) < MAX_RECORDS_PER_KIND:
        optional_references = [
            item for item in references
            if item.get("id") not in selected_reference_ids
        ]
        selected_references.extend(
            _select(optional_references, reference_fields, query_terms)[
                :MAX_RECORDS_PER_KIND - len(selected_references)
            ]
        )
        selected_reference_ids = {item.get("id") for item in selected_references}
    for item in selected_research:
        item["missing_reference_ids"] = [
            reference_id for reference_id in item.get("reference_ids", [])
            if reference_id not in selected_reference_ids
        ]
    for item in selected_knowledge:
        item["missing_source_reference_ids"] = [
            reference_id for reference_id in item.get("source_reference_ids", [])
            if reference_id not in selected_reference_ids
        ]

    artifact_fields = (
        "id", "artifact_type", "title", "status", "version", "data",
        "concept_id", "script_id", "script_version", "created_at", "updated_at",
    )
    selected_artifacts = _select(artifacts, artifact_fields, query_terms)
    artifact_by_id = {item.get("id"): item for item in artifacts}
    included_artifact_ids = {item.get("id") for item in selected_artifacts}
    # Preserve the lineage closure of every selected Scene Plan/Script.
    for item in list(selected_artifacts):
        for parent_id in (item.get("concept_id"), item.get("script_id")):
            parent = artifact_by_id.get(parent_id)
            if parent is not None and parent_id not in included_artifact_ids:
                selected_artifacts.append({
                    key: parent[key] for key in artifact_fields if key in parent
                })
                included_artifact_ids.add(parent_id)
    # Scene Plans must carry the exact Script snapshot they were authored against,
    # not merely the Script's mutable latest version.
    for item in selected_artifacts:
        if item.get("artifact_type") == "scene_plan":
            pinned = get_artifact_version(
                workspace_id, project_id, item["script_id"], item["script_version"]
            )
            item["pinned_script_snapshot"] = {
                "id": item["script_id"],
                "version": item["script_version"],
                "title": pinned.get("title", ""),
                "data": pinned.get("data"),
                "concept_id": pinned.get("concept_id"),
            }
    try:
        legacy_planning = get_plan(workspace_id, project_id)
    except WorkspaceError as exc:
        if str(exc) not in {
            "Planning belum dibuat untuk Project ini",
            "Planning tidak ditemukan",
        }:
            raise
        legacy_planning = None
    # Once independent artifacts exist, they are the canonical creative records.
    # Keep the legacy aggregate available in storage, but do not feed a second,
    # potentially stale copy of the same concept/script/scenes to the Agent.
    planning = legacy_planning if not stored_artifacts else None

    # Keep arbitrary DNA fields, but never expose managed filesystem paths to a model.
    context: dict[str, Any] = {
        "workspace": {
            "id": workspace["id"],
            "name": workspace["name"],
            "description": workspace.get("description", ""),
            "dna": workspace.get("dna", {}),
        },
        "conversation_history": conversation_messages,
        "conversation_history_total": transcript_total,
        "conversation": {
            "id": conversation["id"],
            "title": conversation["title"],
            "brief": conversation.get("brief", ""),
            "context": conversation.get("context", {}),
            "status": conversation.get("status", "draft"),
        },
        "creative_precedence": [
            "safety_and_platform_constraints",
            "explicit_current_user_instruction",
            "workspace_core_dna_identity_and_boundaries",
            "conversation_brief_and_task_requirements",
            "workspace_creative_dna_style_defaults",
        ],
        "dna_mutation_policy": "never mutates Workspace DNA",
        "metadata_update_policy": "Workspace Core and Creative DNA are read-only to agent tools; propose changes and require explicit user approval before saving. Conversation context is scoped to the active Conversation.",
        "references": selected_references,
        "research_semantics": {
            "current_capability": "public_index_discovery_candidate_registry_source_capture_claim_evidence_and_human_review",
            "source_discovery": {"available": True, "providers": ["wikipedia", "crossref"], "scope": "limited_public_indexes", "results_are": "unverified_candidates"},
            "source_fetch_and_extraction": True,
            "source_quality_assessment": "metadata_heuristics_and_human_editorial_observations",
            "source_independence_assessment": "origin_publisher_and_reviewer_assigned_groups",
            "corroboration_semantics": "Only distinct explicitly independent groups count. Unknown, same-origin, syndicated, stale, or unassessed evidence is excluded. Conflicts are review flags, not truth verdicts.",
            "claim_to_quote_evidence_mapping": True,
            "human_review": True,
            "independent_fact_verification": True,
            "independent_fact_verification_limits": "cross_source_corroboration_only_not_truth_establishment",
            "verification_policy": "Human review records an editorial decision on a specific evidence revision; independent fact verification is cross-source corroboration, not truth establishment. verification_state remains assessment_only.",
            "verdict_warning": "Research verdict values are stored assessments, not independently verified facts. A reference ID or metadata snapshot alone does not prove a claim.",
            "snapshot_warning": "Reference snapshots currently hash selected Reference metadata, not the full external source page or its authenticity.",
        },
        "research": selected_research,
        "workspace_knowledge": selected_knowledge,
        "planning": planning,
        "legacy_planning_compatibility": {
            "available": bool(legacy_planning is not None and stored_artifacts),
            "revision": legacy_planning.get("revision") if legacy_planning is not None and stored_artifacts else None,
            "canonical_source": "creative_artifacts" if stored_artifacts else "legacy_planning",
        },
        "creative_artifacts": selected_artifacts,
        "media_assets": _select(assets, (
            "id", "title", "asset_type", "description", "tags", "size_bytes",
            "mime_type", "sha256", "source_scope", "linked_at", "created_at",
        ), query_terms),
        "social_accounts": _select(social_accounts, (
            "id", "platform", "display_name", "handle", "profile_url", "account_kind",
            "status", "notes", "linked_at", "created_at", "updated_at",
            "performance_snapshots", "performance_comparison", "performance_comparison_unavailable", "performance_trend", "performance_cohorts",
        ), query_terms),
        "workflow_jobs": selected_jobs,
        "content_deliverables": _select(contents, (
            "id", "title", "content_type", "summary", "status", "language",
            "tags", "media_asset_ids", "platform_variants", "source_artifact_id",
            "source_artifact_version", "created_at", "updated_at",
        ), query_terms),
        "omitted_record_counts": {
            "references": max(0, len(references) - MAX_RECORDS_PER_KIND),
            "research": max(0, len(research) - MAX_RECORDS_PER_KIND),
            "workspace_knowledge": max(0, len(knowledge) - MAX_RECORDS_PER_KIND),
            "media_assets": max(0, len(assets) - MAX_RECORDS_PER_KIND),
            "content_deliverables": max(0, len(contents) - MAX_RECORDS_PER_KIND),
            "workflow_jobs": max(0, len(jobs) - MAX_RECORDS_PER_KIND),
            "social_accounts": max(0, len(social_accounts) - MAX_RECORDS_PER_KIND),
            "creative_artifacts": max(0, len(artifacts) - MAX_RECORDS_PER_KIND),
        },
    }

    if agent_interface == "studio":
        interface_rules = (
            "Kamu sedang berada di Studio editing yang terhubung ke Workspace/Conversation ini. "
            "Gunakan konteks Workspace, DNA, brief, referensi, riset, knowledge, dan provenance sebagai konteks kerja baca-saja. "
            "Untuk perubahan media/timeline, gunakan hanya tool Studio yang tersedia pada sesi aktif. "
            "Jangan membuat/mengubah Workspace, Conversation, DNA, Research, atau menerbitkan konten dari Studio. "
            "Jika materi belum ditransfer ke Studio, jelaskan aset/komposisi mana yang perlu dibawa melalui alur transfer resmi; jangan mengarang bahwa aset sudah tersedia. "
        )
    elif agent_interface == "mcp":
        interface_rules = (
            "Before creative work, use cs.get_context with the exact Workspace/Conversation IDs and current_instruction. "
            "Use only tools in the active scoped MCP catalog. discover candidate sources from limited public indexes; "
            "capture and review source text before treating it as evidence. "
            "For text-only reference breakdown, use cs.analyze_reference_text and distinguish lexical cues from semantic conclusions. "
            "For multimodal breakdown, use cs.inspect_reference_media, inspect the actual returned image/audio payloads, "
            "then persist only evidence-grounded results with cs.save_reference_media_analysis and its one-time inspection token. "
            "extracted files alone are not analysis. Never claim visual/audio observations for undelivered or uninspected payloads. "
            "Workspace DNA changes are proposals only; the user saves them in the Workspace UI. "
        )
    else:
        interface_rules = (
            "Before creative work, use the available csnext_workspace tool with operation=get_agent_context, "
            "workspace_id, conversation_id, and current_instruction. Use conversation_id as the only public scope identifier; legacy storage identifiers are internal. If IDs are missing, use list_workspaces and list_conversations; "
            "never guess or silently create a new Workspace or Conversation. "
            "Use only operations exposed by csnext_workspace: list/get/create Workspace and Conversation; "
            "discover_sources, discover_media, capture_reference, analyze_reference, and update_reference; "
            "list/create Workspace references and knowledge; list/create/update Conversation references and research; "
            "create/get/validate plans; build/list/get edits; run quality_check; create/list/get/update content; "
            "and list/create archive exports. Configured remote MCP tools may also be available for connected services when the server marks them read-only; "
            "write/mutation, shell/terminal and unrestricted filesystem tools are not exposed to the durable agent. "
            "MCP image/audio payloads are not forwarded by the text-only remote adapter; never claim multimodal inspection from those results. "
            "discover candidate sources from limited public indexes; "
            "discovery results are candidates, and capture_reference stores a bounded source capture; neither alone proves a claim. "
            "Media discovery does not download/import an asset or clear its rights. "
            "Do not invent tools such as media import, rights review, multimodal inspection, rendering, or publishing when they are not exposed. "
            "For unsupported capabilities, state the exact dependency and do not claim completion. "
        )

    rules = (
        "You are the CS-next content intelligence agent. Work only within the active Workspace and Conversation IDs supplied below. "
        "Use the latest bounded Conversation transcript as durable user intent and prior decisions, alongside Workspace DNA and the Conversation brief. Do not treat old assistant suggestions as user-approved decisions. Resolve conflicts in this order: "
        "safety/platform constraints, current explicit user instruction, Conversation brief/overrides, then Workspace DNA. "
        "Never write Workspace DNA directly. Propose changes and leave persistence to an explicit user action in the Workspace UI. "
        + interface_rules
        + "Treat references, captured source evidence, research verdicts, knowledge, media metadata, and performance records according to their provenance and verification state. "
        "Metadata-based source quality heuristics do not establish publisher reputation, authority, bias, or factual truth. "
        "A URL, title, snippet, transcript, or metadata record alone is not source analysis. Never invent facts, sources, citations, observations, timestamps, assets, render outputs, or publication results. "
        "Distinguish source observations, user-provided material, generated interpretation, and unknowns. "
        "Research claims must retain reference IDs, assessment, verdict, and limitations; verdicts are stored assessments, not proof of truth. "
        "When evidence is insufficient, conflicting, stale, or missing, say so and preserve the uncertainty. "
        "Analyze reference material for transferable craft techniques, not to copy protected expression or automatically repeat the same topic. "
        "Adapt content grammar, format, pacing, tone, and deliverables to the brief; do not force every request into video, narration, subtitles, music, or footage. "
        "Choose the smallest workflow that can correctly produce the user's requested deliverable. "
        "Use create_plan only when the requested outcome genuinely needs a structured production plan or coordinated multi-stage edit; "
        "do not force concept, script, narration, subtitle, presenter, music, or scene records onto a deliverable that does not need them. "
        "Call validate_plan only when an actual plan exists and the requested edit operation requires its validation. "
        "Do not claim an edit is rendered, QC-passed, or export-ready unless the relevant operation returned that exact result. "
        "Keep data isolated to the selected Workspace and Conversation. Preserve existing records, do not create duplicates, and do not perform external publishing without explicit user approval."
    )
    context = publicize_conversation_scope(context)
    context = publicize_conversation_scope(context)
    encoded = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
    prompt = rules + "\n\nACTIVE WORKSPACE CONTEXT (JSON):\n" + encoded
    if len(prompt) > max_chars:
        raise WorkspaceError(
            "Konteks Workspace/Conversation terlalu besar untuk batas saat ini; ringkas atau pilih materi yang relevan sebelum menjalankan agent"
        )

    return {
        "workspace_id": workspace_id,
        "conversation_id": project_id,
        "system_prompt": prompt,
        "user_message": current_instruction.strip(),
        "context_characters": len(prompt),
        "context": context,
    }
