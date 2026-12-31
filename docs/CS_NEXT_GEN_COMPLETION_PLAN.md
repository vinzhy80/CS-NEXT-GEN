# CS-NEXT-GEN Completion Plan

**Purpose:** Single live execution map for completing CS-NEXT-GEN.  
**Source of product truth:** `docs/architecture/PRODUCT_CONSTITUTION.md`  
**Execution branch:** `main` only.  
**Last map refresh:** 2026-12-31 (Asia/Jakarta).  
**Overall status:** IN PROGRESS — product acceptance remains BLOCKED; no APK build.

## Live status board

| ID | Work area | Priority | Status | Next checkpoint |
|---|---|---:|---|---|
| T0 | Repository baseline, architecture and product consistency | P0 | PARTIAL | Close remaining architecture/doc conflicts; keep this map synchronized with code evidence. |
| T1 | Workspace + Conversation foundation | P0 | SOURCE/CI VERIFIED; DEVICE OPEN | Verify persistence, migration, restart recovery and full Android route on device. |
| T2 | Runtime + agent orchestration | P0 | PARTIAL | Validate live provider/tool path, cancellation/retry/recovery and Debian/PRoot runtime on device. |
| T3 | Research + multimodal Content Learning | P1 | PYTHON CI PASS; END-TO-END OPEN | Run live provider semantic-quality checks and Conversation-triggered media inspection. |
| T4 | Studio + professional editing | P1 | PARTIAL; ANDROID CI FAIL | Fix the exact Kotlin errors below, then validate the current source snapshot. |
| T5 | Content planning, production, media and asset lifecycle | P1/P2 | PARTIAL | Prove a real brief-to-export workflow with provenance, retries and durable assets. |
| T6 | Render, QC, export, UX and release readiness | P1/P2/P3 | BLOCKED | Integrate real render/QC/export; complete legal/runtime/device checks; acceptance gate must pass before APK. |

**Status meanings:** `PASS` = acceptance criteria met with exact evidence; `PARTIAL` = some implementation/tests exist but acceptance is incomplete; `IN PROGRESS` = currently being worked; `BLOCKED` = a dependency or unresolved failure prevents progress; `NOT VERIFIED` = no adequate evidence yet. A source file or compile alone never means product PASS.

## Current active queue (ordered by dependency)

| Task | Status | Evidence / scope | Immediate next action |
|---|---|---|---|
| T4.1 — Studio timeline zoom/scroll + Media3 1.4.1 compatibility | FAIL — fix required | Android run [#52874008963](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52874008963), tested commit `7251a2461cfa54994b8c9b8da7d3cdd19cd05ebd`: Kotlin errors in `StudioScreen.kt` lines 666 and 694 (`Unresolved reference: width`) and line 695 (`Unresolved reference: it`). | Inspect the exact `StudioScreen.kt` scopes/imports; fix only the actual compile errors; run Android source/JVM validation on the resulting exact commit. |
| T4.2 — Media3 bounded adapter | PARTIAL | Media3 pinned to 1.4.1 for compileSdk 34; timeline gaps fall back to backend renderer. Run [#52873630520](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52873630520) failed; adapter is not yet connected to persisted Studio assets. | Resolve T4.1 first; then read the Media3 run's exact compiler output and fix only verified issues. |
| T4.3 — Concat size reduction | IN PROGRESS / RESULT PENDING | Native ARM64 build exists; unstripped payload measured about 100 MiB. Strip experiment [#52872367691](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872367691) was still running at last check. | Inspect current run result and artifact size; decide with measured evidence whether a reduced Concat composition meets the lightweight budget. |
| T3.1 — Multimodal reference payload contract | PYTHON CI PASS | [#52872578037](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872578037), commit `7ac2893eb875da9a2cd21268395dc51e62c171a2`: 704 tests passed, 1 skipped. | Keep this source/test milestone; next prove provider semantic quality and Android Conversation end-to-end behavior. |

## Completed map-maintenance task

| Task | Status | Evidence | Result |
|---|---|---|---|
| M0 — Reorganize execution map and preserve historical checkpoints | DONE | History archive commit `fcbd84b036ac6c63fe6af48914788bd070442537`; live-map restructure `af750125ba60a9b4bb704fc8d1d40e58c54f1692`; hierarchy correction `4f4620bf85264eb3d671d175d8d825c77b3bb6a4`. | One compact live board and ordered active queue; full chronological log preserved in `docs/audit/EXECUTION_HISTORY.md`. No task history deleted. |
## Immediate-update protocol

1. Use this document as the only live task/status map. The historical log is archived in [docs/audit/EXECUTION_HISTORY.md](audit/EXECUTION_HISTORY.md); do not maintain a second task board.
2. Every small implementation, correction, test, or validation unit gets a map update immediately in the same work sequence — before starting the next unit.
3. Each task keeps its ID until completion. Update the same row; do not create duplicate tasks when the scope is unchanged.
4. Every update records: task ID, status, exact commit, changed paths, exact CI/test/device evidence, remaining risk, and the next action. A pending workflow is not PASS. A failed workflow remains FAIL until fixed and revalidated on a later exact commit.
5. Separate code completion, CI validation, integration validation and physical-device acceptance. Never collapse them into one status.
6. Work only on `main`, with serialized writes and small reversible commits. No branch-per-task and no force-push.
7. Continue independent work when a dependency is blocked, but do not bypass a failed prerequisite or silently downgrade product requirements.
8. Do not build an APK until `docs/audit/PRODUCT_ACCEPTANCE_GATE.md` is explicitly ACCEPTED with exact evidence.

## Execution rules
1. This is one continuous assignment, not seven separately approved projects. Audit and implement; do not stop after producing plans or reports.
2. Work on `main` with one serialized writer. Do not create a branch per task/agent or run concurrent conflicting edits. Use small reversible commits; never force-push.
3. Update this file at every meaningful checkpoint with commit SHA, completed work, test evidence, blockers and the exact next action.
4. If interrupted, resume from the latest `main` commit and this file. Inspect actual code and revalidate the last checkpoint before continuing. Do not restart completed work.
5. Prioritize dependencies and risk. Continue independent work when one item is blocked.
6. A feature is complete only when integrated behavior and relevant tests/evidence pass. A screen, module, mock, compile or uploaded APK alone is insufficient.
7. Never claim a test, provider, APK, device flow or feature passed unless it was actually run against the exact commit/runtime. Record PASS, FAIL, NOT VERIFIED or SKIPPED accurately.
8. Do not ask the owner to repeat approved product decisions. Ask only for a genuinely missing product decision or required external authorization.
9. After every small implementation, correction, test, or validation unit, immediately update this same map in the same work sequence with the exact commit/paths, evidence and result, status, remaining risk, and next action. Do not batch completed tasks before recording them or create a duplicate tracker. For work without a repository change, record it only when it materially changes execution status or a decision.

## Priority definitions
- **P0 — Critical foundation/blockers:** product architecture conflicts, data integrity, security, runtime viability, broken core paths.
- **P1 — Core product:** Workspace/Conversation with integrated Studio/editing surfaces, research/learning, production and professional editing capabilities integrated end-to-end.
- **P2 — Completeness and leverage:** reusable knowledge, prompt library, account/performance feedback, advanced QC and workflow optimizations.
- **P3 — Release readiness:** UX refinement, performance, APK packaging, installation/runtime/device acceptance and operational documentation.

Priority does not impose a rigid phase gate. Execute in dependency order; parallelize only independent tasks that do not create conflicting writes.

## Seven workstreams

### WS1 — Repository audit and architecture correction
**Priority:** P0  
**Scope:** Inspect the full repository, implementation, tests, build workflows and docs. Identify real/partial/missing capabilities, duplicate/obsolete components, broken integrations, security/data risks and dependency conflicts. Reconcile all docs with the Product Constitution.  
**Acceptance:** A code-backed gap inventory exists; no contradictory active product instruction remains; data migration risks are identified; implementation work proceeds without waiting for a report-only phase.  
**Status:** PARTIAL — repository baseline, architecture constraints, acceptance gate and regression coverage exist. Provider/agent integration fixes are ongoing. Remaining: reconcile all historical documentation, Debian ARM64/PRoot runtime, complete product audit and device acceptance.

### WS2 — Workspace and Conversation
**Priority:** P0/P1  
**Scope:** Each Workspace owns DNA and a dedicated durable Conversation for research, reference learning, concept, script, scene planning, production, review and approval. Remove the duplicate user-facing Project layer. Adapt/migrate legacy Project-scoped persistence and APIs internally without data loss.  
**Acceptance:** Workspace isolation, Conversation persistence/history/context, attachments/assets, restart recovery and user-facing navigation work end-to-end; no duplicate Project destination or selector remains; existing user data is preserved.  
**Status:** IMPLEMENTED + CI VERIFIED (backend/unit tests and Android source/JVM validation on recorded commits); DEVICE NOT VERIFIED — Workspace-scoped Conversation persistence, default Conversation, legacy Project compatibility/migration, API/tool/bridge and integrated Android routes exist. Physical-device navigation, data continuity, deletion and restart recovery remain unverified.

### WS3 — Backend runtime and agent orchestration
**Priority:** P0/P1  
**Scope:** Integrate the Android Chat/runtime path with bounded agent execution, allowlisted tools, durable jobs, progress, cancellation, retry, recovery, provider routing and approval gates. Preserve loopback authentication and render worker lifecycle.  
**Acceptance:** Real end-to-end tool execution from Android; safe scope enforcement; interruption/restart recovery; no arbitrary shell/path access; no silent paid routing.  
**Status:** PARTIAL — Android CS-next tool requests invoke durable AgentOrchestrator; ordinary chat remains direct streaming. Read-only MCP multimodal inspection is now forwarded through the agent path with MIME/size/base64 validation, provider capability gating and MCP-error rejection. Python CI verifies adapter behavior; live provider tool calls, actual MCP servers, Android cancellation/retry/restart recovery and device behavior remain NOT VERIFIED.

### WS4 — Integrated Studio and professional editing
**Priority:** P1  
**Scope:** Studio is the creative/editing capability within the active Workspace workflow, connected to its Conversation. Do not create a separate Studio Chat, standalone Studio workflow or mandatory transfer between Workspace and Studio. Reuse suitable editing backend operations while removing duplicate user-facing session/pipeline concepts. Expose contextual editing controls and connect them to real backend operations: image, multi-track video/timeline, audio, graphics, compositing, masks, keyframes, effects, color, subtitles, revisions and export. Capabilities are independently invocable, not a forced linear pipeline.  
**Acceptance:** A user can invoke relevant editing capabilities from the active Workspace/Conversation, see and control actual media, preserve revisions and provenance, render and export without leaving the Workspace context or creating a separate Studio conversation. Do not mark imported legacy screens as complete without integration evidence.  
**Status:** PARTIAL — Studio remains contextual to Workspace/Conversation. Authenticated media import, Conversation binding, shared Chat history, editing tool operations, per-clip settings, aspect ratio and backend preview/render controls exist. Timeline now supports absolute clip dragging, proportional shared time scale, horizontal zoom and synchronized scrolling; backend/Bridge passed Python tests and the earlier drag UI passed Android Kotlin/JVM CI. Latest Media3 1.4.1 + zoom/scroll source validation failed on commit `7251a2461cfa54994b8c9b8da7d3cdd19cd05ebd` (run #52874008963): unresolved `width` at StudioScreen.kt:666 and :694, plus unresolved `it` at :695. Fix and rerun exact-code Android validation. A bounded Media3 preview/export adapter is only a candidate, not yet connected to persisted Studio assets; Concat's ARM64 spike builds but its full native payload is about 100 MiB and remains unapproved for the lightweight base. Full multi-track compositing, masks, keyframes, advanced effects, color/image controls, live composition monitor, complete render/QC/export and physical-device verification remain NOT VERIFIED or incomplete.

### WS5 — Research, scraping, reference analysis and Content Learning
**Priority:** P1  
**Scope:** Broad lawful source discovery/collection; source provenance and rights; evidence ledger; fact verification; reference deconstruction; transferable learning of visual materials, story, audio, editing grammar, overlays/compositing, motion and platform conventions. Apply research throughout ideation and production.  
**Acceptance:** Actual sources can be discovered/collected within access rules; evidence distinguishes fact/claim/opinion/inference; reference breakdown produces reusable techniques and an original adapted recipe rather than a superficial summary or copied expression.  
**Status:** BACKEND PARTIAL — research/evidence ledger, source discovery and reference-analysis modules exist; Research and Content Learning remain backend capabilities, not separate frontend pages. The MCP reference path captures bounded video frames/audio, exposes actual image/audio blocks to the agent, forwards them to compatible provider payloads, and fails closed when modality support is unverified. Python CI passes 704 tests (1 skipped), including payload-size, actual-media-type and multimodal forwarding checks. Live-provider semantic accuracy, source-rights review, reusable learning output quality and end-to-end Android Conversation/device workflow remain NOT VERIFIED.

### WS6 — Concept, production, media and asset lifecycle
**Priority:** P1/P2  
**Scope:** Brief interpretation, anti-cliché concepts, scripts, scene plans, sourced/uploaded/generated/stock/archive assets, media preparation, metadata, provenance, asset library, production orchestration and reusable prompt/knowledge resources.  
**Acceptance:** A complete content task can move from brief/research through planning and production with durable assets and traceable source context; failures and retries are observable and recoverable.  
**Status:** PARTIAL — planning, content, asset, acquisition and production modules are present and connected through Workspace/Conversation compatibility IDs. Complete real-world brief-to-published/exportable production, source rights/provenance, retry/recovery and on-device asset lifecycle remain NOT VERIFIED.

### WS7 — QC, export, UX, performance and release
**Priority:** P1/P2/P3  
**Scope:** Validate actual media outputs, audio/video streams, captions, sync, dimensions, duration, codec and integrity; configurable rendering/export; Workspace account metadata and performance feedback; mobile UX; resource optimization; APK packaging, installation and device validation.  
**Acceptance:** QC inspects actual files; export artifacts are verified; mobile flows are usable; build, runtime, installation and device acceptance are reported separately with evidence.  
**Status:** PARTIAL — Python CI passes 704 tests (1 skipped); Android Kotlin/JVM CI passed for the conversation-first Home and direct timeline-drag source. The latest Android validation failed on commit `7251a2461cfa54994b8c9b8da7d3cdd19cd05ebd` (run #52874008963): unresolved `width` at StudioScreen.kt:666 and :694, plus unresolved `it` at :695. Concat strip experiment #52872367691 was pending at last poll. Concat's first native ARM64 build/ELF check passed; the stripped-size experiment is still running. Real-file render/QC/export and recovery, APK packaging, physical install/runtime/performance and Debian ARM64/PRoot acceptance remain NOT VERIFIED. APK packaging stays BLOCKED by `docs/audit/PRODUCT_ACCEPTANCE_GATE.md`.

## Dependency guidance
- WS1 establishes the actual baseline and architecture constraints; implementation must begin immediately after each finding is confirmed.
- WS2 and WS3 form the durable product/runtime foundation and can progress in coordinated slices.
- WS5 and WS6 feed Workspace production and can be developed alongside WS2/WS3 where interfaces are clear.
- WS4 must be implemented as contextual editing surfaces within Workspace/Conversation. Do not preserve the legacy standalone Studio boundary or require Workspace-to-Studio transfer.
- WS7 validates each vertical slice continuously and performs broad final acceptance after integration.
- Do not wait for all seven workstreams to finish before running tests or building a test APK.

## Required checkpoint format
At each checkpoint append/update:
- Timestamp (UTC or explicit timezone):
- Commit SHA:
- Workstream/task:
- Changed paths:
- Evidence: exact commands/workflows/device and results:
- Status: PASS / FAIL / NOT VERIFIED / SKIPPED:
- Remaining risks/blockers:
- Exact next action:

## Final completion report
The assignment is complete only when the acceptance criteria for all required workstreams are met or any unavoidable exception is explicitly evidenced and disclosed. Report:
- Final commit SHA and changed areas.
- P0/P1/P2/P3 status with evidence.
- Test results and exact commit tested.
- APK artifact location, SHA-256 and packaging checks if built.
- Device installation/runtime acceptance separately from CI build.
- Remaining NOT VERIFIED/SKIPPED items and why.
## Current execution checkpoint

- Timestamp: 2026-12-31 Asia/Jakarta
- Repository head when refreshed: `abfa55a5677e52a53528205019f9265e6ff49334`
- Work: reorganized the active execution map; moved the long chronological checkpoint log to the execution-history archive without deleting it.
- Changed paths: `docs/CS_NEXT_GEN_COMPLETION_PLAN.md`, `docs/audit/EXECUTION_HISTORY.md`.
- Evidence: branch `main` points to the recorded head; Python run #52872578037 passed 704 tests (1 skipped); Android run #52874008963 failed on the exact compiler errors listed above; Concat run #52872367691 was in progress at last inspection.
- Status: map restructure — source update; product remains IN PROGRESS / acceptance BLOCKED.
- Remaining risks: Android compile failure; Media3 adapter integration; Concat size; live provider/device/runtime/render/QC/export and legal review.
- Exact next action: fix the three StudioScreen compile errors, immediately update task T4.1, and run Android source/JVM validation on that exact code commit.