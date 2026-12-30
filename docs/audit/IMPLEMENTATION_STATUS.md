# CS-NEXT-GEN implementation status

**Repository:** `vinzhy80/CS-NEXT-GEN`  
**Branch:** `main`  
**Status:** integration in progress; no release or device-acceptance claim.

## Added to the destination

- Native Android Gradle application module and Kotlin/Compose application entry.
- Historical implementation included a Chat-first launch route and Chat navigation tab; this was rejected and is not an approved product requirement.
- Workspace, Gallery, settings, project board, media, voiceover and production UI components ported from the current CS application.
- Private ARM64 Linux runtime manager, foreground lifecycle, authenticated local API client, bootstrap installer and bridge assets.
- Reproducible engine packaging script, pinned Termux bootstrap downloader, local ARM64 APK build script and GitHub Actions APK artifact workflow.
- Persistent CS-next render worker is started by the Android Node bridge; short-lived API/Chat subprocesses persist queue records and do not launch daemon render threads. The worker scans durable queues and observes cross-process cancellation flags.
- Current CS provider registry, provider settings, model catalogue, task router, LLM hub, CLI, media acquisition, asset workers and usage tracker.
- CS-next Workspace/Project, reference, research/evidence, planning, content, asset library, edit timeline, render queue, QC, knowledge, account metadata and export domain modules.
- Namespace collision between the legacy `engine/assets/` worker package and CS-next project asset registry resolved by moving the CS-next registry to `engine/asset_records.py`.
- Home attachments are uploaded into the private bridge before being passed to Chat; raw `content://` URIs are no longer sent as engine paths.
- The CS-next Chat capability sheet no longer exposes legacy Project Memory/Global Preferences or claims static engine components are all active; it describes actual CS-next capabilities and tool-capable provider requirements.
- `csnext_workspace` is registered as an allowlisted tool in the Chat LLM hub. It exposes Workspace/Project, source discovery/capture, text reference breakdown and persistence, research ledger, planning, render queue, QC, content and manual export operations; it also exposes bounded evidence-backed Project context. DNA writes are blocked from model tools and proposed changes must be saved in the Workspace UI. No arbitrary shell or third-party publishing.
- Auto Router now hard-requires verified function-calling capability for tool-dependent direct/no-auth/local model routes; CLI adapters retain their own execution contract.
- The scoped MCP server has a distinct context profile with multimodal reference-inspection tools; internal Chat is instructed only about tools it actually exposes. MCP DNA changes are proposal-only.
- Android Workspace navigation now surfaces CS-next Workspace records only; legacy Workspace records remain stored but are not mixed into the CS-next Workspace list or Home research selector. Details show/edit DNA, list Projects, allow Project creation, and bind the selected Workspace and Project IDs to Chat sessions.
- Chat sessions persist Workspace and Project scope in bridge session records. History is filtered by the active Workspace; legacy Workspace sessions are excluded from CS-next Chat; switching Workspace clears active messages, drafts, pending attachments and errors. Reopening a saved session restores its Project scope, and the bridge rejects attempts to rebind it to another Workspace or Project.
- Home attachments are copied into the app-private bridge store before the Chat request. The Chat top bar opens the active CS-next Workspace rather than exposing the disabled legacy Project selector/Board shortcut.
- Android JVM unit tests and instrumented device-acceptance tests from the source app are present. The ARM64 build script runs JVM unit tests before assembling the APK; it does not run instrumented tests on a physical device.
- Paid Gemini/OpenRouter models are exposed for manual selection when verified model/pricing catalogue data is available. Auto Router remains restricted to explicitly verified free models.
- Root `AGENTS.md` and product constitution now describe the destination architecture and operating rules.

## Important data boundaries

- CS-next Workspace records persist under `CONTENTSTUDIO_ROOT/csnext-data/workspaces` inside app-private storage.
- Legacy CS Workspace records remain in the legacy runtime data area. The two schemas are not merged or silently converted.
- Provider keys remain in the private runtime provider config with atomic writes and restrictive `0600` permissions. This is not Android Keystore encryption.
- Paid model selection is manual. Provider-side spending limits must be configured by the owner; the app-side usage ledger is advisory.

## Not yet verified

- Python CI for commit `d0c0a2c05696d6bfd30ba596d2a5579e4c1d2fcc`: **597 tests passed, 1 skipped** (live multimodal provider verification requires external provider credentials). FFmpeg/FFprobe are installed in CI, so real render integration tests ran.
- Android ARM64 debug APK build for the same commit succeeded. `:app:testDebugUnitTest` and `:app:assembleDebug` passed; APK signature, ZIP integrity, Termux bootstrap, studio-core and runtime assets were validated. Artifact run `52556915009`, artifact `18159633983`, SHA-256 `c5aea431998e99bed826ef5f08964da6fffe2f526e9f2722d63f7849052db77d`.
- The runtime currently uses a pinned Termux bootstrap, not an actual Debian root filesystem. If the product requirement is a Debian rootfs rather than a generic private Linux userspace, this remains an architectural acceptance gap.
- Installation, runtime bootstrap, bridge health, and app launch on a physical ARM64 Android device.
- Chat end-to-end calls to the new `csnext_workspace` tool against a live configured provider.
- Real provider connectivity and paid billing behavior.
- Media acquisition, FFmpeg render, timeline preview, QC, export and restart recovery on device.
- Workspace list and Home no longer surface legacy Workspace records. Legacy data is preserved in its separate runtime area. References, research ledger, planning, timeline editing, QC and export are available through the Chat domain tool; dedicated visual surfaces for those CS-next records remain incomplete.
- Existing visual editing screens are the ported CS production screens; CS-next timeline/render domain logic is imported but has not yet been fully wired into the visible editor UI.
- Android Conversation requests are hosted by `llm_hub.py`/`studio_cli.py`; CS-next tool tasks invoke the durable `AgentOrchestrator` through `agent_service.start_agent_run`, while ordinary chat remains direct-streaming and unsupported provider/attachment paths use bounded fallback. The imported CS-next worker is a CS-owned allowlisted job executor; Cybara gateway/adapter code is not included.
- **Architecture PARTIAL:** Studio is reachable only from a selected Workspace Conversation. The new authenticated Android route binds an editing session to the existing Conversation backing project; it does not copy assets or create a separate Workspace. Integrated editor mode hides its separate assistant pane. Full timeline/editor interaction, render/QC lifecycle, migration of legacy standalone records and physical-device acceptance remain unverified.

## 2026-12-29 historical implementation checkpoint (Conversation, legacy standalone Studio, durable agent runs)

The standalone Studio/session architecture described in this historical checkpoint is rejected and is not the target product model.

- Workspace owns Conversations: `engine/conversations.py` provides durable Workspace-scoped Conversations with messages, a dedicated default Conversation, and lossless migration of legacy Projects (`migrated_from=legacy_project`). Legacy `project_id` domain APIs keep working via aliases; legacy Project listing hides Conversation-owned records.
- Standalone Studio: separate `CSNEXT_STUDIO_DIR` data root with sessions, editing Chat message history, Workspace-to-Studio transfer preserving provenance and remapping assets, asset listing/import, composition CRUD/revisions, clip/track operations, captions, timeline verify and real FFmpeg media render with authenticated download.
- Durable agent runs: `engine/agent_service.py` uses `AgentOrchestrator` with a non-streaming `HubModelAdapter`, explicit provider/model or Auto Router free-first selection, scoped allowlisted `csnext_workspace` tool, cancellation, approval and persistence without credentials.
- Android UI: Conversation screens call `/conversations`; Studio tab/screen calls `/csnext/studio/*`; Conversation transfer dialog loads `/outputs` and posts selected assets/compositions/content to `/transfer`.
- Test evidence: full Python suite, `compileall` and `node --check studio-bridge.js` pass (see completion plan checkpoint log). Android Kotlin compile and ARM64 debug APK build PASS in GitHub Actions run 52597658029 on commit ea32f3c (artifact `CS-NEXT-GEN-arm64-debug-apk`). Device installation/runtime is NOT VERIFIED. Debian rootfs is still not implemented (pinned Termux bootstrap remains). Live provider and paid billing are NOT VERIFIED. Studio editing Chat currently persists messages but has no AI editing turn yet.

## Acceptance rule

A source file, workflow submission, or generated artifact is not end-to-end acceptance. Mark a capability PASS only after the exact build/test/device flow succeeds. Use the current GitHub Actions run for Python and Android build status, and record device evidence separately.
