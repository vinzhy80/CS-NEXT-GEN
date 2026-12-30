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
- CS-next Workspace/Conversation, reference, research/evidence, planning, content, asset library, edit timeline, render queue, QC, knowledge, account metadata and export domain modules. Legacy project identifiers remain internal compatibility aliases.
- Namespace collision between the legacy `engine/assets/` worker package and CS-next project asset registry resolved by moving the CS-next registry to `engine/asset_records.py`.
- Home attachments are uploaded into the private bridge before being passed to Chat; raw `content://` URIs are no longer sent as engine paths.
- The CS-next Chat capability sheet no longer exposes legacy Project Memory/Global Preferences or claims static engine components are all active; it describes actual CS-next capabilities and tool-capable provider requirements.
- `csnext_workspace` is registered as an allowlisted tool in the Chat LLM hub. It exposes Workspace/Project, source discovery/capture, text reference breakdown and persistence, research ledger, planning, render queue, QC, content and manual export operations; it also exposes bounded evidence-backed Project context. DNA writes are blocked from model tools and proposed changes must be saved in the Workspace UI. No arbitrary shell or third-party publishing.
- Auto Router now hard-requires verified function-calling capability for tool-dependent direct/no-auth/local model routes; CLI adapters retain their own execution contract.
- The scoped MCP server has a distinct context profile with multimodal reference-inspection tools; internal Chat is instructed only about tools it actually exposes. MCP DNA changes are proposal-only.
- Android Workspace navigation surfaces CS-next Workspace records only; legacy Workspace records remain stored but are not mixed into the CS-next Workspace list or Home selector. Details show/edit DNA, list and create Conversations, and bind the selected Workspace and Conversation IDs to Chat sessions.
- Chat sessions persist Workspace and Conversation scope in bridge session records. History is filtered by the active Workspace; legacy Workspace sessions are excluded from CS-next Chat; switching Workspace clears active messages, drafts, pending attachments and errors. Reopening a saved session restores its Conversation scope, and the bridge rejects attempts to rebind it to another Workspace or Conversation.
- Home attachments are copied into the app-private bridge store before the Chat request. The Chat top bar opens the active CS-next Workspace rather than exposing the disabled legacy Project selector/Board shortcut.
- Android JVM unit tests and instrumented device-acceptance tests from the source app are present. The ARM64 build script runs JVM unit tests before assembling the APK; it does not run instrumented tests on a physical device.
- Paid Gemini/OpenRouter models are exposed for manual selection when verified model/pricing catalogue data is available. Auto Router remains restricted to explicitly verified free models.
- Root `AGENTS.md` and product constitution now describe the destination architecture and operating rules.

## Important data boundaries

- CS-next Workspace records persist under `CONTENTSTUDIO_ROOT/csnext-data/workspaces` inside app-private storage.
- Legacy CS Workspace records remain in the legacy runtime data area. The two schemas are not merged or silently converted.
- Provider keys remain in the private runtime provider config with atomic writes and restrictive `0600` permissions. This is not Android Keystore encryption.
- Paid model selection is manual. Provider-side spending limits must be configured by the owner; the app-side usage ledger is advisory.

## Current implementation evidence (2026-12-30)

- User-facing model: Workspace owns durable Conversations; Project identifiers remain internal compatibility aliases. The active Home/Workspace Conversation route keeps its originating bottom-navigation tab selected and visible. There is no standalone Chat destination.
- Navigation order is Beranda → Workspace → Studio → Galeri. Studio is a contextual tab and Conversation-level action; it cannot create a separate workspace or editing session.
- Studio's authenticated bind route is idempotent and stores editing-session metadata against the existing Workspace/Conversation. The Studio Conversation tab embeds the standard ChatScreen with the same ChatController, thread history and active Workspace/Conversation IDs; the active UI does not call the separate studio_chat_turn/listStudioMessages path. AppShell keeps the originating WorkspaceConversation route beneath Studio. The shared csnext_workspace tool schema exposes idempotent Studio binding plus asset, composition, clip/track, captions, render and verification operations; it does not expose a second Studio chat/session-creation operation.
- Studio media import is connected end-to-end: Android document picker → authenticated local upload route → private import staging → Conversation-bound Studio asset import. Image, video and audio are supported (25 MB upload limit). Authenticated GET download/thumbnail routes now carry the installation token only for those exact media paths; video thumbnails use the media-thumbnail endpoint. The canvas derives aspect ratio from composition settings; per-clip visual position/scale/opacity, audio gain/fades, transitions and text clips are editable. Native audio/video preview has playback controls and explicit error/loading states.
- Auto Router's no-free-tool-route error now identifies the real requirement: a configured provider/API key with a verified free tier and tool calling. Paid models are not selected automatically. The Chat error mapping now surfaces actionable setup guidance.
- Agent execution: CS-next tool tasks in Android Chat invoke the durable AgentOrchestrator through agent_service; ordinary chat remains direct streaming and unsupported provider/attachment cases use the bounded fallback. The durable agent and legacy operator discover configured remote HTTP MCP tools but expose only audited read-only operations, require readOnlyHint plus mutating-verb filtering, and exclude shell/terminal/unrestricted filesystem and multimodal reference tools. MCP tool-level errors are surfaced; image/audio blocks are explicitly not forwarded by the text-only adapter.
- APK builds are manual-only. A separate Android source-validation workflow compiles Kotlin and runs JVM unit tests without assembling an APK. Python validation no longer cancels in-progress runs on every new commit.
- Python validation run 52769752796 on commit 933c67d010d39f24678783639069fcf89758076a: **682 tests passed, 1 skipped**; all 5 Node media-auth policy tests passed, along with Python compile and Node bridge syntax validation. Coverage includes Conversation-bound Studio tool schema, Studio transition persistence, authenticated media routes, durable-agent/legacy-operator MCP read-only verb allowlists and catalog bounds, recursive MCP argument validation, provider-safe MCP tool names, bounded remote responses, MCP error propagation, and untrusted tool-output boundaries.
- Android source validation run 52766543610 on commit d72d7c5924b15d59dfe87c343d39f517c684d8c7: **Kotlin compilation and JVM unit tests passed** (`:app:compileDebugKotlin` + `:app:testDebugUnitTest`, BUILD SUCCESSFUL). This includes the integrated Home composer/transcript, shared Conversation ChatScreen embedded in Studio, Studio editing tool surface, clip settings/transitions/text clips, aspect-ratio canvas, authenticated media preview and controllable audio/video playback. A final UI cleanup commit `45707bea` removes the Research capability row; Android validation run 52767770710 also **PASS** (Kotlin compilation + JVM unit tests). No APK was assembled.
- Android source validation run 52768764179 on commit a3c2831a90046def633dff7949845135e3344314: **PASS** (Kotlin compilation + JVM unit tests). Studio's preview labels now distinguish selected/rendered media previews from a live composition canvas; no APK was assembled.
- Android source validation run 52770669794 on commit 89c7ba31f2c98232c0fe1b24612632d1716c7832: **PASS** (Kotlin compilation + JVM unit tests). Includes bounded Android bridge payload handling (256 KiB requests/8 MiB responses), UTF-8 boundary tests, removal of the orphaned duplicate Home screen and unreachable Inbox/Explore routes, and removal of the obsolete Research-mode frontend preference/sheet. No APK was assembled.
- **Still NOT VERIFIED:** latest-main APK packaging; physical-device install/runtime; actual live-provider tool calls and billing; real on-device media acquisition/render/QC/export/restart recovery.
- **Remaining architecture blocker:** current private runtime is still a pinned Termux bootstrap, not the required Debian ARM64 root filesystem under PRoot. Do not claim Debian acceptance.
- **Remaining product gaps:** Studio still lacks complete professional compositing, masks, keyframes, advanced effects, color and image-editing controls; its canvas displays generated media previews but is not yet a full interactive multi-format composition monitor. The scoped MCP server can prepare image/audio blocks, but the active Android agent path does not yet forward them to the model; multimodal reference inspection/Content Learning therefore remains NOT VERIFIED in-app. Research/Content Learning remain backend capabilities, not standalone pages or manual modes; live device validation is still required.

## 2026-12-29 historical implementation checkpoint (Conversation, legacy standalone Studio, durable agent runs)

The standalone Studio/session architecture described in this historical checkpoint is rejected and is not the target product model.

- Workspace owns Conversations: `engine/conversations.py` provides durable Workspace-scoped Conversations with messages, a dedicated default Conversation, and lossless migration of legacy Projects (`migrated_from=legacy_project`). Legacy `project_id` domain APIs keep working via aliases; legacy Project listing hides Conversation-owned records.
- Standalone Studio: separate `CSNEXT_STUDIO_DIR` data root with sessions, editing Chat message history, Workspace-to-Studio transfer preserving provenance and remapping assets, asset listing/import, composition CRUD/revisions, clip/track operations, captions, timeline verify and real FFmpeg media render with authenticated download.
- Durable agent runs: `engine/agent_service.py` uses `AgentOrchestrator` with a non-streaming `HubModelAdapter`, explicit provider/model or Auto Router free-first selection, scoped allowlisted `csnext_workspace` tool, cancellation, approval and persistence without credentials.
- Android UI: Conversation screens call `/conversations`; Studio tab/screen calls `/csnext/studio/*`; Conversation transfer dialog loads `/outputs` and posts selected assets/compositions/content to `/transfer`.
- Test evidence: full Python suite, `compileall` and `node --check studio-bridge.js` pass (see completion plan checkpoint log). Android Kotlin compile and ARM64 debug APK build PASS in GitHub Actions run 52597658029 on commit ea32f3c (artifact `CS-NEXT-GEN-arm64-debug-apk`). Device installation/runtime is NOT VERIFIED. Debian rootfs is still not implemented (pinned Termux bootstrap remains). Live provider and paid billing are NOT VERIFIED. Studio editing Chat currently persists messages but has no AI editing turn yet.

## Acceptance rule

A source file, workflow submission, or generated artifact is not end-to-end acceptance. Mark a capability PASS only after the exact build/test/device flow succeeds. Use the current GitHub Actions run for Python and Android build status, and record device evidence separately.
