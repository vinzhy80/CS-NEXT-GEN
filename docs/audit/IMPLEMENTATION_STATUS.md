# CS-NEXT-GEN Implementation Status

**As of:** 2026-12-31 (Asia/Jakarta)  
**Repository:** `vinzhy80/CS-NEXT-GEN`  
**Branch:** `main`  
**Product status:** <span>BLOCKED — not ready for APK packaging</span>

This file is the single current implementation snapshot. Older run-by-run history remains in [CS_NEXT_GEN_COMPLETION_PLAN.md](../CS_NEXT_GEN_COMPLETION_PLAN.md); historical bullets must not override the current state below.

## Current source checkpoint

- Latest Android source commit: `7251a2461cfa54994b8c9b8da7d3cdd19cd05ebd` (restored Compose compiler 1.5.14 after an invalid 1.4.14 dependency caused CI resolution failure).
- Exact-code Android source/JVM validation after the correction is queued. The last completed PASS remains [#52871761019](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52871761019) on `c715f5dc01f071b1122f563501629ab3a66b3a66`.
- Last completed Android source/JVM PASS: [#52866755886](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52866755886) on `6364de711d9e888fe4b5cb9a4d7a007b7ea7e479`. This pass predates the latest redirect/readiness changes.
- No APK has been assembled from the current candidate source. Do not build one before the [product acceptance gate](PRODUCT_ACCEPTANCE_GATE.md) is accepted.

## Verified PASS

| Area | Exact evidence | What it proves |
|---|---|---|
| Python engine | [#52872578037](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872578037), commit `7ac2893eb875da9a2cd21268395dc51e62c171a2` | 704 Python tests pass, including multimodal agent payload handling, media source capture, job recovery and media auth policy. Unit/contract coverage only. |
| Android source/JVM | [#52871761019](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52871761019), commit `c715f5dc01f071b1122f563501629ab3a66b3a66` | Kotlin compilation and JVM tests pass for the current Android source. No APK or device execution. |
| Mika native runtime | [#52863070388](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52863070388), commit `2b658a5ea33e9a1c94190909ed41ca531410e4e1` | PRoot 5.4.0, loader and `mikarun` built for Android ARM64; AArch64 ELF, 16 KB LOAD alignment, platform dependency and source/artifact checksum checks passed. Artifact ID `18287228323`. |
| Debian Trixie rootfs v3 candidate | [#52866756104](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52866756104), commit `6364de711d9e888fe4b5cb9a4d7a007b7ea7e479` | Rootfs archive 286,378,474 bytes, expanded 807,836,514 bytes, SHA-256 `b56d9329e26e55d03c0f771a0d82d78f634d5e45fb895d37a79d5a2bfa27a6c6`; artifact ID `18289870000`, ZIP SHA-256 `08dc0ab4c4a721da6891c373c021e6e95a47c28c60618ab75c9063d5b581027f`. 346 binary packages, 241 source-package/version entries and 338 retained copyright files. Python/pip, Git, Node, FFmpeg/ffprobe, yt-dlp 2026.12.12, authenticated Node Bridge (including unauthenticated rejection) and Python Agent Hub smoke checks passed. |
| Concat upstream | [#52724326290](https://github.com/jub0t/Concat/actions/runs/52724326290), upstream commit `09ec953ff2f3f3659065399c3db1dceb04acd150` | Upstream Android ARM64/x86_64 builds, 16 KB alignment and API 30/API 35 emulator launch/export smoke passed. This is upstream evidence, not CS integration or target-device acceptance. |

## Implemented in CS source — not yet accepted end-to-end

- **Mika/PRoot:** `MikaSandboxLauncher`, the Debian Bridge adapter, native libraries and runtime selection are present. The native binaries are CI-built; no physical Android execution has passed.
- **Debian first-run:** `LinuxRuntimeManager.startSetup` selects the Mika/Debian path when the APK has the three Mika native libraries. If the Debian rootfs is absent, it calls `DebianRootfsInstaller.downloadAndInstall`, extracts the Studio core, starts the authenticated Bridge, checks health and finalizes or rolls back. Older APKs without Mika libraries retain the Termux bootstrap path.
- **Installer trust checks:** the installer pins the v3 candidate URL, exact byte count and SHA-256. The current Android source also validates the final HTTPS redirect host, HTTP status, exact Content-Length, downloaded size and SHA-256. The exact-code tests are in [#52869200003](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52869200003), pending.
- **Runtime readiness:** `RuntimeInstallState` now checks the runtime selected by the APK. Mika-equipped APKs are not reported ready merely because an old Termux prefix exists; older APKs without Mika can still use the Termux fallback. SetupScreen uses this shared check rather than hard-coding Termux paths.
- **Rust installer helper:** streaming SHA-256, compressed/unpacked/per-file/entry limits, archive path/link validation, rejection of special files, app-private staging, activation, interrupted-activation recovery, rollback and finalize-after-health-check are implemented. The helper's earlier host security tests and ARM64 build passed; Android device execution is still unverified.
- **Workspace/Conversation:** the current app binds Studio to the active Workspace/Conversation and reuses the shared ChatScreen for the same Conversation. Legacy `project_id` may remain internal for migration/API compatibility; no separate user-facing Project concept is approved.
- **Provider catalogue:** OpenRouter and NVIDIA NIM entries exist in `engine/provider_registry.json`. Live credentials, current model availability, quota and tool/modality behavior are not verified without real provider accounts.
- **OpenCode / agent stack:** OpenCode is treated as a workflow/UI reference, not an embedded content-production runtime. The target remains a CS-owned orchestrator; Rig/Tokio is the approved Rust worker direction, not yet implemented. OpenRouter and NVIDIA NIM are provider entries, not runtime frameworks.
- **Research and Content Learning:** backend capabilities exist in the Python engine. They must remain contextual backend operations, not standalone Research pages or manual frontend wizards.

## Current candidate investigations

### Concat editing engine

- Full source, API, fake-engine, licensing and integration review: [CONCAT_ENGINE_ADOPTION_REVIEW.md](CONCAT_ENGINE_ADOPTION_REVIEW.md).
- Exact upstream commit `09ec953ff2f3f3659065399c3db1dceb04acd150` has passed upstream Android CI.
- CS native ARM64 spike [#52868580801](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52868580801) **PASS**. Artifact ID `18291120669`, ZIP SHA-256 `dcc1bd2b3a1e7ec404fddbbad9dabb353555e3daae2542aae81a10ef9333ca31`. AArch64, 16 KB LOAD alignment, Android platform-only dependencies, UniFFI generation and checksums passed. However, `libconcat_mobile.so` is 95,617,504 bytes and `libc++_shared.so` is 9,236,352 bytes (~100 MB uncompressed). This is not accepted as lightweight without feature pruning and device performance measurements. No Concat code is integrated into the CS app.
- Do not adopt the Concat app shell or expose its project model. If accepted, map its internal engine project folder privately to the CS Workspace/Conversation and require `isFake == false`.

### Lightweight Android media pipeline candidate

- Media3 1.4.1 is the preferred lightweight candidate for a bounded Android-native editing spike: Apache 2.0, API 23+, MediaCodec hardware encode/decode and OpenGL effects. Media3 1.11.2 was rejected for this app because its AARs require compileSdk 36 while CS is on compileSdk 34 / AGP 8.5.1. It supports multi-sequence compositions, image/audio/video inputs and asynchronous export.
- It is **not** a complete NLE replacement: CompositionPlayer remains Experimental and currently has limited multi-video preview; Composition export does not support crossfades and outputs at most one video plus one audio track.
- The detailed API/limitation matrix and acceptance gates are in [MEDIA3_ENGINE_ADOPTION_REVIEW.md](MEDIA3_ENGINE_ADOPTION_REVIEW.md). Pinned 1.4.1 dependencies, a typed CS timeline mapper and a main-thread CompositionPlayer/Transformer wrapper are in source; Media3 1.4.1 passed AAR metadata resolution on compileSdk 34; [#52873630520](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52873630520) then failed because the Compose compiler extension had been changed to nonexistent `1.4.14`. Restored the known-good `1.5.14` in `7251a2461cfa54994b8c9b8da7d3cdd19cd05ebd`; exact-code rerun is queued. The adapter is not yet wired into Studio or device-tested.
- Concat is technically built for ARM64, but its ~100 MB uncompressed native payload and AGPL/Free Licence conditions mean the untrimmed mobile crate is not accepted as the base runtime. See [CONCAT_ENGINE_ADOPTION_REVIEW.md](CONCAT_ENGINE_ADOPTION_REVIEW.md).

### CS v2 source foundation and UI

- Source baseline: CS tag `debug-apk-20261218`, commit `4da59187b9b73ba9abe92865107f99c6fda8e35e`. The GitHub release has no attached APK asset and all five Actions runs on that exact tag commit failed. This is a source-level foundation, not proof of a retrievable/device-accepted APK.
- The CS v2 `StudioPalette.kt` and `StudioDesignSystem.kt` blobs are byte-identical to the current target. ChatScreen and media components evolved and need behavioral parity review.
- Current CS-NEXT-GEN HomeScreen and Studio layout are **NOT ACCEPTED** as final. A partial HomeScreen refactor in commit `8c9f1ce5671d288bcdf7b5538fc6ee78cbe02e32` removed state/functions without replacing their call sites and failed Kotlin compilation; it was reverted in `7c7ce2f994b397c39a2f8dfcdc0202c4aaf41b9a` to restore a compiling baseline. This is temporary, not final UI acceptance. Do not cosmetically patch the current screens or restore the old CS v2 screen hierarchy. Build the approved fresh Beranda/Studio surfaces using selected CS v2 native components/tokens. The user-facing `proyek` wording in Settings and the `.csproject` import error label have been replaced with Workspace/Conversation or neutral content-package wording; the unrouted legacy `WorkspaceDetailsScreen` with its Project tab has been deleted in commit `65a2273fee993f14e5e898d53a9a71f8ada947da`. Exact Android validation [#52870205817](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52870205817) is in progress.
- Detailed decisions: [CS_V2_BASELINE_REVIEW.md](CS_V2_BASELINE_REVIEW.md).
- Studio's current long-scroll timeline remains a static proportional strip with basic direct clip dragging and text-button actions; Preview creates an 8-second rendered asset, not a live composite canvas. Playhead scrubbing, zoom, thumbnails/waveforms, transport and multi-track live preview remain absent. Replacement gates: [STUDIO_UI_GAP_REVIEW.md](STUDIO_UI_GAP_REVIEW.md).

## NOT DONE / BLOCKERS

1. **Rootfs redistribution:** the v3 GitHub Release tag `cs-debian-trixie-arm64-v3` is not published. The 241-entry Debian source manifest and 338 copyright files are inventoried, but the corresponding Debian source archives/source-offer or relinking strategy is not complete. FFmpeg codec/patent and package-level licence/exception review is not cleared. Do not publish or redistribute the rootfs.
2. **Physical Android acceptance:** no Android 13 / Snapdragon 870 device has passed first-run rootfs download, PRoot launch, required bind mounts, DNS/TLS, Bridge, media operations, process cleanup, restart recovery or rollback.
3. **Fresh UI:** Beranda, Workspace/Conversation, contextual Studio and Gallery are not yet accepted as a coherent professional mobile-first creative workspace. SetupScreen's progress/log presentation also needs the approved setup UX, not a log-first product screen.
4. **Studio engine:** current editor UX is insufficient. Concat native build rerun is pending; integration, live preview/playback, touch timeline editing, export and target-device performance are not implemented/verified.
5. **Agent runtime:** the Rust-first `rig-core = 0.47.2` + Tokio decision is approved, but the Rust worker has not been implemented. Python remains the active AgentOrchestrator/provider path. OpenRouter/NVIDIA live behavior and free/paid policy are not verified end-to-end.
6. **Multimodal production:** full image/video/audio reference deconstruction, source rights/provenance, Content Learning, flexible production orchestration, render/QC/export and recovery have not passed the integrated Android path.
7. **End-to-end acceptance:** Workspace/Conversation isolation, persistence, migration, attachments, Bridge credentials, provider/tool execution, cancellation, retry and restart recovery have not all passed together.

## Required order to completion

1. Complete the pending exact-code Android source/JVM validation and fix every failure.
2. Complete the Concat ARM64 native spike; inspect dynamic dependencies, binary size and generated bindings. If it passes, implement a bounded CS-owned adapter; otherwise choose another proven engine path.
3. Complete rootfs package/source/notice and codec review, publish the immutable v3 release only after clearance, and verify installer download against the release.
4. Run first-install, rollback, process-recovery and Bridge acceptance on the target Android device.
5. Replace the current Studio presentation with the accepted editing surface and complete the fresh Beranda/Workspace/Gallery UI.
6. Complete the Rust worker spike and Python/Rust contract/failure-injection parity without creating a second orchestrator.
7. Pass the full content-production, multimodal, provenance, render/QC/export and security acceptance gates.
8. Only after every item passes, assemble and install the final APK; then run the exact device acceptance suite.

**Current decision: do not build or distribute an APK.**
