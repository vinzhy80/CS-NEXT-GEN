# CS Integration Selection Audit — 2026-12-29

## Purpose and scope

This is the initial selection audit for integrating selected systems from `vinzhy80/CS` and `vinzhy80/CS-next` into the sole destination `vinzhy80/CS-NEXT-GEN/main`. GitHub source remains the implementation source of truth. The CS v2 Android source snapshot is the starting implementation foundation: tag `debug-apk-20261218`, commit `4da59187b9b73ba9abe92865107f99c6fda8e35e`. The matching GitHub release has no APK asset and its exact-commit build/acceptance workflows failed, so this is a source baseline—not proof of a retrievable, installable or device-accepted APK. The source comparison is recorded in `CS_V2_BASELINE_REVIEW.md`.

Audited repository revisions:
- CS: `83c2c7ffdeb38431767d21a1fb1f27e2c7ff7ae6` (latest commit returned for `CS/main`, 2026-12-19).
- CS-next: `ca230b612e4862a9741248d64e75a9f2d864e649` (latest commit returned for `CS-next/main`, 2026-12-29).

A source-level finding is not a build or device acceptance result. Neither repository's current APK build and physical Android ARM64 behavior is established by this audit.

## Selection rules

- KEEP: useful current CS implementation with a clear product role; retain only after checking callers, persistence, and security boundaries.
- TAKE / ADAPT: useful CS-next domain behavior with identifiable implementation and tests; port behind CS-owned contracts, not as a wholesale directory copy.
- REPAIR / REFACTOR: valuable behavior with documented gaps, uncertain integration, or known architecture mismatch.
- REPLACE: implementation explicitly excluded from the target architecture.
- NOT VERIFIED: source or tests exist, but current end-to-end/build/device evidence is absent.

## Initial decision matrix

| Area | Source evidence | Decision | Reason / integration condition |
|---|---|---|---|
| Android native shell, Compose components, current theme and palette | CS v2 `AppShell.kt`, `ChatScreen.kt`, `StudioPalette.kt`, `ChatController.kt` | KEEP SELECTIVELY + REFACTOR | Preserve proven native components, the shared palette/design tokens, Chat interactions and media handling. Build a fresh Beranda/Studio layout. Beranda is the primary launch surface with an integrated readable assistant; use the collapsible left navigation drawer, not bottom navigation or a separate Chat destination. |
| Current CS Chat and session handling | CS v2 `ChatScreen.kt`, `ChatController.kt`; CS-NEXT-GEN evolved Chat source | KEEP + REFACTOR | Preserve proven streaming, readable history, attachments, model controls, message actions and cancellation. Audit the exact source diff and bind all state to the active Workspace/Conversation; never restore a user-facing Project layer. |
| Existing CS provider routing | CS `engine/llm_hub.py`, `task_router.py`, `provider_config.py`, `usage_tracker.py` | KEEP SELECTIVELY + REPAIR | Valuable provider-agnostic routing and explicit-free routing exist. Do not assume every catalog entry, model ID, quota, fallback or CLI path is currently valid. Reconcile catalog, task capabilities, billing state and usage ledger before production use. |
| Workspace / Conversation / DNA domain model | CS-next `engine/workspaces.py`, legacy `projects.py`, `agent_context.py` and related tests | TAKE / ADAPT | Use Workspace-owned context and Conversation-scoped operations. Keep legacy `project_id` only as an internal migration/API identifier where required; the user-facing work unit is Conversation. Preserve user data, provenance and Workspace isolation. |
| Research claims, evidence, source capture and review | CS-next `engine/research.py`, `references.py`, `evidence.py`, discovery modules and tests | TAKE / ADAPT | Strong domain foundation: explicit verdicts, source links, evidence snapshots and human review. Keep it as backend capability invoked contextually through the active Conversation; do not expose a standalone Research destination or manual Research page. |
| Reference craft analysis | CS-next `engine/reference_intelligence.py`, creative intelligence modules | TAKE / REFACTOR | Reuse text-signal extraction and prompt preparation. Semantic analysis is not complete merely because a prompt is prepared; connect it to the new agent run and persist source-linked, typed results. |
| Format-aware concept / script / scene planning and validation | CS-next `engine/planning.py`, `creative_intelligence.py`, validation and tests | TAKE / ADAPT | Useful flexible content planning and structural checks. Preserve multiple deliverable types; do not force every task into a video scene model. |
| Media library, provenance and rights review | CS-next `engine/assets.py`, `workspace_assets.py`, `workspace_library.py` and tests | TAKE / ADAPT | Useful Workspace/Conversation linking, provenance and rights state. Unknown rights must remain unknown; no automatic clearance. |
| Non-destructive timeline editing and revision history | CS-next `engine/editing.py` and tests | TAKE / ADAPT | Real timeline data model and revision operations are useful. Rendering is a separate operation; do not present timeline persistence as a completed render. |
| Render queue, job leases and recovery | CS-next `engine/render_queue.py`, `jobs.py` and tests | TAKE / REFACTOR | Reuse persistent job concepts, leases and expired-job recovery after checking process lifecycle and actual worker execution on Android. |
| Consolidated quality-control report | CS-next `engine/quality_control.py` and tests | TAKE / ADAPT | Valuable deterministic checks across plan, evidence, rights, captions and render metadata. Keep explicit human review gates; QC must not claim factual or creative certainty. |
| Export manifests, checksums and manual publication handoff | CS-next `engine/export_package.py`, `publication_package.py` and tests | TAKE / ADAPT | Useful auditable handoff and integrity verification. External posting remains manual unless a platform confirms publication. |
| Account performance snapshots and comparison | CS-next `engine/account_performance.py`, workspace account modules | TAKE / ADAPT | Useful feedback loop for future content decisions; keep account count unrestricted and make provider/API integration optional. |
| Cybara binary, gateway and Cybara-specific API integration | CS-next `spikes/cybara/`, Agent gateway adapter and runtime scripts | REPLACE / DO NOT PORT | User explicitly requires Cybara replacement. Do not carry its large ARM64 sidecar, gateway-specific client or Cybara-specific configuration into the target. Preserve only CS-owned domain tool contracts and user-facing behavior. |
| CS-next Project UI with separate Research/Planning/Agent work areas | CS-next Android Project screens | DO NOT PORT AS-IS | The user-facing model is Workspace/Conversation. Beranda is the primary surface with an integrated assistant; Research, reference analysis, Content Learning, planning, production and QC remain backend capabilities. Studio and Gallery are focused visual work surfaces. |
| CS-next Android runtime/PRoot provisioning | CS-next Android runtime and scripts | REVIEW BEFORE ANY PORT | Runtime implementation has not been accepted on the target phone. Compare with CS runtime, APK size, startup, storage, process lifecycle, security and ARM64 compatibility; do not copy bootstrap blindly. |

## Agent runtime replacement direction

The first candidate is a **CS-NEXT-GEN-owned Agent Orchestrator**, using the existing CS provider/model hub as its model transport and adapting CS-next's scoped MCP/domain-tool contract. It should own durable run state, per-Workspace/Conversation session context, allowlisted tool execution, approvals, cancellation, retries, structured result persistence and recovery. It must not expose arbitrary shell access or let the model write product data outside CS domain operations.

This is preferred over importing another large general-purpose sidecar because it reuses CS's existing provider routing and avoids adding another required runtime binary or paid service. It is an architectural selection, not an implementation-complete claim.

Alternatives checked against current official documentation:
- Goose supports ACP providers and MCP extensions, but its current ACP provider documentation records session-resume/fork limitations. It also introduces another runtime/CLI dependency. This makes it a weaker default for persistent, phone-local Conversation sessions.
- Pydantic AI is a capable open-source Python agent SDK/framework with provider adapters, typed tools and structured outputs. It is not a hosted or ready-made persistent runtime: CS would still own session persistence, approvals, permissions, run recovery and UI integration. Its current installation docs require Python 3.11+, so the embedded runtime version and dependency/storage cost must be checked before adoption.
- A raw provider API wrapper is not an equivalent agent runtime unless CS implements the missing lifecycle, tool policy, persistence, cancellation and recovery itself.

Official references:
- Goose ACP provider behavior: https://goose-docs.ai/docs/guides/acp-providers/
- Goose architecture: https://goose-docs.ai/docs/goose-architecture/
- Pydantic AI overview: https://pydantic.dev/docs/ai/overview/
- Pydantic AI production model: https://pydantic.dev/docs/ai/production/
- Pydantic AI installation requirements: https://pydantic.dev/docs/ai/overview/install/

## Known blockers and non-claims

1. CS `PROJECT_STATE.md` says current APK build, physical Android ARM64 behavior and full user-flow acceptance are NOT VERIFIED.
2. CS's acceptance matrix is explicitly a historical 2026-12-13 snapshot; it cannot be used as proof for current main.
3. CS-next's remaining-work register marks multiple research, creator-analysis, planning, media, editing, render and agent flows PARTIAL, TODO or BLOCKED. Presence of code/tests is not proof of a complete user flow.
4. CS-next's own Agent runtime decision records that Cybara chat/build/device/provider behavior is not fully verified.
5. No connected Desktop Commander build device is currently available in this session. Gradle build and APK artifact verification therefore remain pending.

## Next implementation sequence

1. Inspect complete current CS source and test contracts around Chat, provider routing, Android runtime, Bridge and Python engine.
2. Port selected CS-next domain modules incrementally behind CS-owned Bridge contracts, with explicit schema/data migration.
3. Replace Cybara with the CS-owned Agent Orchestrator; keep the existing CS Chat as the primary control plane.
4. Use the CS v2 native implementation and selected proven components as the foundation; redesign Beranda and Studio as fresh mobile-first creative surfaces, with an integrated assistant on Beranda and one collapsible navigation drawer. Keep Research backend-only and bind Studio to the active Workspace/Conversation.
5. Run focused regressions during implementation, then the final acceptance checks and APK build from the resulting current source.


## 2026-12-31 correction — current binding decisions

This audit's initial language is superseded where it conflicts with the later product constitution and CS v2 baseline review. The destination remains `CS-NEXT-GEN/main`. CS v2 is the source foundation for proven native code and selected visual elements; its old screen hierarchy is not copied wholesale. The approved navigation is the collapsible left drawer, Beranda is the primary launch surface with integrated assistant, Workspace owns a Conversation, Studio is contextual, and Research/Content Learning are backend capabilities only. The current CS-NEXT-GEN HomeScreen/Studio presentation is not an accepted visual reference. See [PRODUCT_CONSTITUTION.md](../architecture/PRODUCT_CONSTITUTION.md), [CS_V2_BASELINE_REVIEW.md](CS_V2_BASELINE_REVIEW.md) and [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).
