# CS Integration Selection Audit — 2026-12-29

## Purpose and scope

This is a source-level first-pass selection audit for integrating selected systems from `vinzhy80/CS-next` into `vinzhy80/CS`. It explicitly does not use an old APK binary as the source of truth. The destination is `CS-NEXT-GEN/main`; current CS and CS-next are source repositories only.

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
| Android native shell, Compose components, current theme and palette | CS `AppShell.kt`, `ChatScreen.kt`, `StudioPalette.kt`, `ChatController.kt` | KEEP + REFACTOR | Preserve CS visual language and useful native components. Change navigation hierarchy so Chat is the default primary control surface, not a peer tab. |
| Current CS Chat and session handling | CS `ChatScreen.kt`, `ChatController.kt`; commit history includes workspace metadata retention fixes | KEEP + REFACTOR | Reuse as the primary interface. Audit persistence, provider errors, action cards, streaming, cancellation and workspace/project context before acceptance. |
| Existing CS provider routing | CS `engine/llm_hub.py`, `task_router.py`, `provider_config.py`, `usage_tracker.py` | KEEP SELECTIVELY + REPAIR | Valuable provider-agnostic routing and explicit-free routing exist. Do not assume every catalog entry, model ID, quota, fallback or CLI path is currently valid. Reconcile catalog, task capabilities, billing state and usage ledger before production use. |
| Workspace / Project / DNA domain model | CS-next `engine/workspaces.py`, `projects.py`, `agent_context.py` and related tests | TAKE / ADAPT | Provides a structured Workspace-owned context and Project-scoped operations. Map data and migration carefully to CS; preserve existing user data and workspace isolation. |
| Research claims, evidence, source capture and review | CS-next `engine/research.py`, `references.py`, `evidence.py`, discovery modules and tests | TAKE / ADAPT | Strong domain foundation: explicit verdicts, source links, evidence snapshots and human review. Keep it as backend capability invoked by Chat; do not expose a standalone Research destination as the main product navigation. |
| Reference craft analysis | CS-next `engine/reference_intelligence.py`, creative intelligence modules | TAKE / REFACTOR | Reuse text-signal extraction and prompt preparation. Semantic analysis is not complete merely because a prompt is prepared; connect it to the new agent run and persist source-linked, typed results. |
| Format-aware concept / script / scene planning and validation | CS-next `engine/planning.py`, `creative_intelligence.py`, validation and tests | TAKE / ADAPT | Useful flexible content planning and structural checks. Preserve multiple deliverable types; do not force every task into a video scene model. |
| Media library, provenance and rights review | CS-next `engine/assets.py`, `workspace_assets.py`, `workspace_library.py` and tests | TAKE / ADAPT | Useful workspace/project linking, provenance and rights state. Unknown rights must remain unknown; no automatic clearance. |
| Non-destructive timeline editing and revision history | CS-next `engine/editing.py` and tests | TAKE / ADAPT | Real timeline data model and revision operations are useful. Rendering is a separate operation; do not present timeline persistence as a completed render. |
| Render queue, job leases and recovery | CS-next `engine/render_queue.py`, `jobs.py` and tests | TAKE / REFACTOR | Reuse persistent job concepts, leases and expired-job recovery after checking process lifecycle and actual worker execution on Android. |
| Consolidated quality-control report | CS-next `engine/quality_control.py` and tests | TAKE / ADAPT | Valuable deterministic checks across plan, evidence, rights, captions and render metadata. Keep explicit human review gates; QC must not claim factual or creative certainty. |
| Export manifests, checksums and manual publication handoff | CS-next `engine/export_package.py`, `publication_package.py` and tests | TAKE / ADAPT | Useful auditable handoff and integrity verification. External posting remains manual unless a platform confirms publication. |
| Account performance snapshots and comparison | CS-next `engine/account_performance.py`, workspace account modules | TAKE / ADAPT | Useful feedback loop for future content decisions; keep account count unrestricted and make provider/API integration optional. |
| Cybara binary, gateway and Cybara-specific API integration | CS-next `spikes/cybara/`, Agent gateway adapter and runtime scripts | REPLACE / DO NOT PORT | User explicitly requires Cybara replacement. Do not carry its large ARM64 sidecar, gateway-specific client or Cybara-specific configuration into the target. Preserve only CS-owned domain tool contracts and user-facing behavior. |
| CS-next Project UI with separate Research/Planning/Agent work areas | CS-next Android Project screens | DO NOT PORT AS-IS | The target interaction model is Chat-first. Research, reference analysis, planning, production and QC are backend capabilities orchestrated through Chat; Editor and Gallery remain focused visual areas. |
| CS-next Android runtime/PRoot provisioning | CS-next Android runtime and scripts | REVIEW BEFORE ANY PORT | Runtime implementation has not been accepted on the target phone. Compare with CS runtime, APK size, startup, storage, process lifecycle, security and ARM64 compatibility; do not copy bootstrap blindly. |

## Agent runtime replacement direction

The first candidate is a **CS-NEXT-GEN-owned Agent Orchestrator**, using the existing CS provider/model hub as its model transport and adapting CS-next's scoped MCP/domain-tool contract. It should own durable run state, per-Workspace/Project session context, allowlisted tool execution, approvals, cancellation, retries, structured result persistence and recovery. It must not expose arbitrary shell access or let the model write product data outside CS domain operations.

This is preferred over importing another large general-purpose sidecar because it reuses CS's existing provider routing and avoids adding another required runtime binary or paid service. It is an architectural selection, not an implementation-complete claim.

Alternatives checked against current official documentation:
- Goose supports ACP providers and MCP extensions, but its current ACP provider documentation records session-resume/fork limitations. It also introduces another runtime/CLI dependency. This makes it a weaker default for persistent, phone-local Project sessions.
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
4. Redesign CS navigation and layout around Chat-first interaction while preserving its visual identity; route visual editing to Editor and media browsing to Gallery.
5. Run focused regressions during implementation, then the final acceptance checks and APK build from the resulting current source.
