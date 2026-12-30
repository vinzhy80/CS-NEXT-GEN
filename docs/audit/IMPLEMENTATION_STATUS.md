# CS-NEXT-GEN — Implementation status

**Repository:** `vinzhy80/CS-NEXT-GEN`  
**Branch:** `main`  
**Canonical execution tracker:** [`docs/CS_NEXT_GEN_COMPLETION_PLAN.md`](../CS_NEXT_GEN_COMPLETION_PLAN.md)  
**Product constitution:** [`docs/architecture/PRODUCT_CONSTITUTION.md`](../architecture/PRODUCT_CONSTITUTION.md)  
**APK acceptance gate:** [`docs/audit/PRODUCT_ACCEPTANCE_GATE.md`](PRODUCT_ACCEPTANCE_GATE.md)

## Current state

**NOT READY** · **APK GATE BLOCKED**

- Latest inspected repository commit: `268d51be42abd4f1428846f468e52699d5b82cd6` (native source-bundle checksum fix; native build validation pending).
- Latest documentation checkpoint: `af613937dddd2d928fa0f6480e47ff87a835f8e3`.
- Python validation: [run #52817660683](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52817660683), **PASS** on exact engine commit `edd032a74f04755cc2ae472e0cc1c7583048bc26`: 693 tests, 1 skipped. No Python engine changes have been made after that commit.
- Android source/JVM validation: [run #52827897721](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52827897721), **PASS** on exact code commit `a238e242fc` (`BUILD SUCCESSFUL`; Kotlin compile and JVM tests). It validates the pinned HTTPS downloader, cancellation-aware process handling and integrated Beranda chat surface; no APK was assembled. The corrected copyright-complete rootfs checksum/size pin passed validation [run #52828429846](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52828429846) on exact commit `262d8c43e2fc15e52b4eb2c6da9d79b1b529d428`.
- Legacy Termux-package PRoot build [#52832215185](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52832215185) passed its ELF/RUNPATH checks, but it is **NOT THE SELECTED TARGET** and must not be shipped. The approved target is Mika's PRoot 5.4.0 + `libproot_loader.so` + `libmikarun.so`, rebuilt from pinned source and four Android patches; native workflow [#52861515524](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52861515524) is queued on commit `268d51be42abd4f1428846f468e52699d5b82cd6`. No CS build PASS yet.
- Debian Trixie ARM64 rootfs: latest Node-enabled build [run #52833706559](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52833706559), **PASS** on exact commit `f7f68f91c978805f472967178057d3ee4d81ff4f`. Archive 283,435,999 bytes; expanded rootfs 804,753,935 bytes; SHA-256 `f94971a71feb4d9e3def7823005a26eebb24f228d06817029602969bb22f770a`. Native ARM64 smoke checks passed for Python, pip, Git, Node built-ins, authenticated Node Bridge and Python Agent Hub CLI; package/copyright inventories were uploaded. Redistribution remains **NOT CLEARED** pending package-level licence/source-offer and codec/patent review.
- Android source/JVM validation: [run #52860891138](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52860891138) is queued on exact commit `6e76d4af5ddef77c4bbd3939439ea4dbb121a0e1` after malformed test imports were corrected. Runs #52834121318 and #52834848104 failed at `compileDebugUnitTestKotlin` because a literal `\\n` had been committed between imports; that source defect is corrected, but the rerun has not passed yet. Earlier successful Android validation remains #52827897721 on `a238e242fc`.
- **No APK build has been dispatched.** APK packaging remains blocked until the product acceptance gate is evidenced on one exact candidate commit.

## Implemented in source / verified evidence

- Kotlin/Jetpack Compose Android app with a single authenticated loopback Bridge and a pre-main SetupScreen gate.
- Workspace list and Workspace-owned Conversation flows, Conversation context binding, DNA editing and persisted context.
- Beranda-first navigation with a collapsible Material 3 drawer; Studio is contextual to the active Workspace/Conversation.
- Pengaturan is included in the drawer and selected-state routing; the duplicate Settings shortcut in the Beranda header was removed. Android source validation passed after the legacy route cleanup.
- Public MCP tool names and Conversation scope now align with validation and backend dispatch. Python CI confirms the MCP regression fix and the 693-test suite.
- Old Project/Board/Voice route types and their AppShell branches have been removed. Old screen source files remain in the repository but are no longer reachable from AppShell; persisted legacy records are retained.
- Debian Trixie ARM64 rootfs builder and native chroot smoke test are present; exact-commit CI produced a rootfs artifact.
- The selected Mika-based sandbox build is now defined in `android/runtime-native/tools/sandbox/build-native.sh`, with PRoot 5.4.0, talloc 2.4.3, four pinned Android patches, NDK 28.2.13676358 and an Apache-2.0 `mikarun` launcher. CI verifies AArch64 ELF, 16 KB LOAD alignment, platform-only dependencies and the source-compliance bundle. Build is pending; do not treat the legacy Termux PRoot binary as target.

## Incomplete / NOT VERIFIED

### P0 — runtime, architecture and reliability
- `BootstrapInstaller.kt` and `LinuxRuntimeManager.kt` still retain the legacy Termux bootstrap for the not-yet-migrated setup path. The active Bridge start function now selects `DebianBridgeRuntime` through the Mika `mikarun`/PRoot launcher when a verified Debian rootfs and all three native libraries are present. The rootfs release/install path is not yet wired into setup, so this backend is not reachable on a fresh install.
- The old Termux PRoot artifact is retained only as a build/reference record and is not the approved runtime. Mika-based `mikarun`/PRoot process supervision, network seccomp behavior, and target-device self-test still require CS CI and Android 13 device acceptance.
- The Rust helper implements streaming SHA-256 verification, compressed/unpacked/per-file/entry limits, explicit archive path and link-target validation, rejection of device/FIFO/socket entries, app-private staging, Debian rootfs validation, activation, crash-gap recovery, rollback and explicit finalize after health checks. Twelve host unit/security tests, Android ARM64 target checks and NDK-linked release build passed on exact commit `c4611e15ae91f8635024944fd3ccac9d50f1cb0c` in [run #52827500382](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52827500382). Artifact `cs-runtime-helper-android-arm64` (ID `18272272239`, ZIP SHA-256 `f10d504fe26dd6d19177ef72eb6f80efa401456b1532cedb5e055e13da9d341e`) includes the 604,392-byte ARM64 executable and locked dependency graph. Kotlin adapter validation passed on [run #52826513607](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52826513607). Downloader uses private staging, free-space preflight and cancellation checks, but no durable release asset exists and setup does not call it. PRoot launcher source now implements scoped bind arguments, Android DNS propagation, process launch and guest environment isolation, but is not wired into setup or authenticated Bridge. Process supervision, persistent service recovery and full data-preserving migration remain NOT VERIFIED.
- The Rust installer helper is separate from the future Rust agent worker; `rig-core = 0.47.2` + Tokio provider adapter remains unimplemented. The Android APK workflow has a step to build and stage the helper asset, but no APK build has been dispatched.
- OpenRouter/NVIDIA live authentication, billing/quota state, tool-call reliability and provider-side usage accounting remain NOT VERIFIED.
- The full Android Conversation-to-agent-to-tool path, cancellation, timeout, retry, interruption recovery and semantic output validation remain NOT VERIFIED end-to-end.

### P1 — content intelligence and production
- Research and Content Learning remain backend capabilities, not frontend destinations. Broad source acquisition, frame/audio multimodal quality, provenance/rights, evidence verification and reusable learning transfer into production remain PARTIAL/NOT VERIFIED.
- Concept, scene planning, source acquisition, generated/sourced asset preparation and production orchestration are not yet proven as a complete durable user-directed workflow.
- Multimodal provider support is gated by provider capability, but live image/audio/video inference quality is NOT VERIFIED.

### P1 — Studio, media and finishing
- Full professional editor is incomplete: multi-track editing parity, compositing, masks, keyframes, advanced effects, color/image controls and a responsive composition monitor are not accepted as complete.
- Existing editing sequence models and composition preview must not be represented as a full live editor.
- Real-file render, QC and export need end-to-end validation for codec/stream integrity, dimensions, duration, frame rate, audio, captions, sync, provenance and restart recovery.
- Concat v0.2.15 remains selected only for an isolated native Android editing-engine spike. It is not integrated into CS. Licence conditions, third-party notices, codec patents, API mapping, binary/resource delta and target-device performance remain open. See [source replacement evaluation](SOURCE_REPLACEMENT_EVALUATION.md).

### P2/P3 — UX, performance and release
- Beranda now embeds the active Workspace Conversation directly in its Home surface using the shared ChatScreen; Home composer/recent selection bind the same context, and the embedded chat has an explicit return-to-Beranda control. Exact Android source/JVM validation passed on commit `a238e242fcff14ff948c64cbffe3d3d96d1e86da` in [run #52827897721](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52827897721). The broader Beranda visual redesign, useful asset/content previews, and visible Back controls across every child route still require implementation and validation.
- Old Project/Board/Voice routes are removed from AppShell, but the orphaned screen source files have not yet been deleted or independently checked for any non-route references.
- Physical installation, first launch, permissions, storage, RAM/thermal behavior, media editing, provider calls and recovery on the target Android device remain NOT VERIFIED.
- Debian/PRoot acceptance, native engine parity and all product-level E2E checks must pass before APK packaging.

## Source replacement decisions

- **PRoot + Debian:** approved target is Mika PRoot 5.4.0 + `mikarun`, with the CS-built Debian Trixie ARM64 rootfs. Latest rootfs smoke build [#52833706559](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52833706559) passed Python, Git, Node built-ins, authenticated Node Bridge and Python Agent Hub checks; archive SHA-256 `f94971a71feb4d9e3def7823005a26eebb24f228d06817029602969bb22f770a`. The legacy Termux PRoot artifact [#52832215185](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52832215185) is not the selected target. Mika native source build [#52861515524](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52861515524) is queued; Android device execution, rootfs redistribution review, runtime setup integration, Bridge parity and recovery remain pending.
- **Concat:** selected for an isolated native editing-engine spike only; no code copied or integrated. Do not import its app shell or fake engine.
- **Rig:** minimal `rig-core` only for provider abstraction; CS retains run state, orchestration, permissions, approvals, cancellation and recovery.
- **AutoAgents:** not selected because its multi-agent runtime overlaps CS-owned orchestration.
- **FilmCraft Android:** backup reference only; beta and its README says builds are tested on Windows 11.
- **OpenCode:** coding-agent/interaction reference, not a model provider or content-production backend.
- **Crayotter:** architecture reference only; its repository uses a PolyForm Noncommercial licence and is not being reused.
- OpenRouter and NVIDIA are provider integrations, not complete agent runtimes.

## Evidence boundaries

Source presence, mocks, catalogue discovery, documentation, upstream CI, source compilation or artifact upload do not prove live service or device acceptance. Every PASS must identify the exact commit, workflow/device, test case and result. Use PASS, FAIL, NOT VERIFIED and SKIPPED accurately.

**Overall product status: NOT READY. APK acceptance: BLOCKED.** The canonical completion tracker remains the single source for chronological workstream checkpoints and exact next actions.

---

## 2026-12-31 evidence update

- Studio Conversation-bound route: Android source validation passed (workflow `52820844112`).
- Provider tool-call probe and expiry logic: Python validation passed (workflow `52821994424`, 699 passed, 1 skipped).
- Debian ARM64 rootfs artifact: build passed (workflow `52816085575`); not installed in app.
- Termux PRoot ARM64 artifact: build passed (workflow `52819051861`); fallback only, not integrated.
- Selected replacement for Android sandbox target: Mika PRoot 5.4.0 approach. Its reference CI passed (run `50009888110`), but its device tests are compiled rather than executed. CS implementation/device validation remain NOT DONE.
- Rust agent runtime: architecture decision documented; implementation NOT DONE.
- Final APK: NOT BUILT; acceptance gate remains blocked.
