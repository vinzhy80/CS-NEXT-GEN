# CS-NEXT-GEN Product Acceptance Gate

status: BLOCKED

This gate is authoritative for APK packaging. A successful source compile or APK packaging job is not product acceptance.

The gate may change to `status: ACCEPTED` only after every required criterion below has exact-commit evidence recorded in this file and in the completion plan. Do not change it merely to obtain an APK.

## Required before final APK packaging

- [ ] Fresh mobile UI is implemented against PRODUCT_CONSTITUTION.md; Home, Workspace/Conversation, contextual Studio and Gallery are coherent, usable and not legacy restorations.
- [ ] Workspace/Conversation data isolation, persistence, attachment handling, import/migration, deletion safeguards and restart recovery pass integrated tests.
- [ ] Agent orchestration is connected to the actual Android Conversation path; provider routing, tool execution, cancellation, retry and failure handling pass end-to-end tests.
- [ ] Multimodal reference analysis forwards and evaluates image/video/audio evidence in the active Android agent path; no transcript-only or text-placeholder acceptance.
- [ ] Research and Content Learning remain backend capabilities and produce traceable evidence/transferable creative techniques in the relevant Conversation.
- [ ] Media acquisition/import, provenance/rights, asset lifecycle and content-production orchestration pass end-to-end tests.
- [ ] Studio provides the approved professional editing capabilities required by the product, with real backend parity; composition preview is not misrepresented as a live editor canvas. See [STUDIO_UI_GAP_REVIEW.md](STUDIO_UI_GAP_REVIEW.md) for current editor deficiencies and replacement gates.
- [ ] Actual render, QC and export validate produced files, survive failure/restart and preserve provenance.
- [ ] PRoot Android ARM64 executable and all non-platform dependencies build reproducibly, pass ELF checks, have a matching source/licence bundle, and do not depend on the Termux app or Termux prefix.
- [ ] Debian rootfs download, checksum verification, traversal-safe extraction, app-private staging, PRoot launch, required bind mounts, DNS/TLS and process cleanup pass.
- [ ] Runtime migration is transactional, preserves Workspace/Conversation/assets/Bridge credentials, and can roll back to the existing runtime without data loss.
- [ ] Runtime matches the approved app-managed Debian Trixie ARM64 userspace under bundled Android PRoot requirement, or the product owner explicitly changes that requirement.
- [ ] Python, JavaScript, Kotlin/JVM and packaging checks pass on the exact candidate commit.
- [ ] Security review confirms loopback-only authenticated bridge, private credential storage, safe tool allowlists, bounded payloads and approval boundaries.

## Post-build device acceptance (required before declaring delivery complete)

- [ ] Install the exact candidate APK on the target Android device and verify first launch, runtime setup, Conversation/Workspace continuity, Studio media flow, render/QC/export and recovery. Fix and retest every failure; do not transfer debugging work to the owner.

## Evidence record

No criterion is accepted based on documentation, source-file presence, mocked tests, CI compilation, or APK upload alone. For each checked item record:
- exact commit SHA;
- exact command/workflow/device and test case;
- PASS result and relevant run/artifact identifiers;
- remaining limitations, if any.

Current state: **BLOCKED**.

## Latest evidence snapshot — 2026-12-31 (Asia/Jakarta)

### Verified PASS
- **Python:** [run #52863660984](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52863660984) passed on engine/test commit `808d38efdaff9b5d83900aa9634602bcf549f45a`: 699 tests passed. This is Python unit/contract evidence only.
- **Android source/JVM:** [run #52866755886](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52866755886) passed on exact runtime-builder commit `6364de711d9e888fe4b5cb9a4d7a007b7ea7e479`. Kotlin compile and JVM tests passed; no APK was assembled.
- **Latest Android source changes:** [#52869200003](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52869200003) found an unescaped shell `$tmp` interpolation in a Kotlin test string. It was corrected; exact-code rerun [#52869695884](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52869695884) **PASSED** on commit `ae8130bb9f9ec056ffa7bdc23ebcba8ad3d3943f`.

- **Mika native sandbox:** [run #52863070388](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52863070388) passed on `2b658a5ea33e9a1c94190909ed41ca531410e4e1`. Artifact ID `18287228323`; AArch64 ELF, 16 KB LOAD alignment, Android platform-only dependency and checksum/source-compliance checks passed. Device execution is not verified.
- **Debian Trixie ARM64 rootfs v3 candidate:** [run #52866756104](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52866756104) passed on `6364de711d9e888fe4b5cb9a4d7a007b7ea7e479`. Artifact ID `18289870000`; rootfs archive 286,378,474 bytes, expanded 807,836,514 bytes, SHA-256 `b56d9329e26e55d03c0f771a0d82d78f634d5e45fb895d37a79d5a2bfa27a6c6`; ZIP SHA-256 `08dc0ab4c4a721da6891c373c021e6e95a47c28c60618ab75c9063d5b581027f`. CI reported 346 binary packages / 241 source-package versions. Python/pip, Git, Node, FFmpeg/ffprobe, yt-dlp 2026.12.12, authenticated Node Bridge and Python Agent Hub smoke checks passed.
- **Concat upstream evidence:** exact upstream commit `09ec953ff2f3f3659065399c3db1dceb04acd150` passed [run #52724326290](https://github.com/jub0t/Concat/actions/runs/52724326290): Android ARM64/x86_64 builds, 16 KB alignment and API 30/API 35 emulator launch/export smoke. This proves upstream Concat only, not CS integration or target-phone performance.

- **CS Concat native spike:** [run #52868580801](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52868580801) **PASS** for Android ARM64, 16 KB alignment, Android platform-only dynamic dependencies, UniFFI bindings and checksums. The uncompressed native payload is ~100 MB (95.6 MB Concat + 9.2 MB libc++); lightweight acceptance is therefore NOT PASSED. No CS app integration or device execution.

- **HomeScreen regression:** [#52870563741](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52870563741) failed because commit `8c9f1ce5671d288bcdf7b5538fc6ee78cbe02e32` removed required state/functions but left their call sites. Restored the prior compiling HomeScreen source in `7c7ce2f994b397c39a2f8dfcdc0202c4aaf41b9a`. A direct clip-drag slice and timeline-width correction were then added in `b57687c49ca62db7424cbe28a0cf36ea013f2945` and `c715f5dc01f071b1122f563501629ab3a66b3a66`; these do not make the legacy Studio UI final. Exact-code Android validation [#52871761019](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52871761019) **PASSED**.

- **Media3 compatibility:** Android validation [#52872483814](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872483814) failed at AAR metadata: Media3 1.11.2 requires compileSdk 36, while CS remains on compileSdk 34 / AGP 8.5.1. Do not upgrade the app toolchain just for experimental CompositionPlayer; narrow the spike to Media3 1.4.1 CompositionPlayer/Transformer, preserving backend-rendered fallback. Media3 1.4.1 AAR metadata resolved with compileSdk 34. Run [#52873630520](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52873630520) failed later because the Compose compiler extension was incorrectly set to nonexistent 1.4.14; restored the known-good 1.5.14 in `7251a2461cfa54994b8c9b8da7d3cdd19cd05ebd`. Exact-code rerun is queued.

### Implemented but NOT VERIFIED end-to-end
- MikaSandboxLauncher, DebianBridgeRuntime and Debian-first setup selection are present in Android source. The new-app path skips Termux bootstrap when the bundled Mika runtime and a valid Debian rootfs are present. Kotlin/JVM validation passed, but no physical Android 13 device has executed the launcher, PRoot guest, Bridge, mounts, DNS/TLS or process recovery.
- The Debian installer source now pins the **v3 candidate** URL/hash/size and is wired into the Debian-first setup path. The corresponding GitHub Release tag is not published; package/source/notice and codec/patent review remain open. Fresh-install setup therefore remains blocked.
- The current CS-NEXT-GEN HomeScreen/Studio presentation is not accepted as final UI. A coherent fresh Beranda/Studio redesign based on selected CS v2 native components and design tokens remains incomplete. The exact CS v2 source tag has no attached APK asset and all five exact-tag Actions workflows failed; it is a source baseline, not a successful APK acceptance result.
- Concat is selected for a bounded native-engine spike only. CS's pinned ARM64 engine build [run #52866868324](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52866868324) is pending; no Concat code is integrated into CS.
- Debian rootfs v3's full package/copyright/source-offer inventory, FFmpeg/codec/patent review and redistribution route remain open. Do not publish or redistribute the rootfs until cleared.

### Explicit non-claims
- No APK has been assembled from the current candidate source.
- No physical-device installation, first-run setup, native PRoot execution, full Conversation→Studio→render/QC/export flow or process-recovery acceptance has passed.
- No claim of product readiness, final UI acceptance, live provider quota availability, or Concat production integration is made.

The gate remains **BLOCKED**. Historical workflow records remain in the completion plan; this snapshot supersedes older evidence statements above the current source checkpoint.

### Runtime integration correction — 2026-12-31

The earlier historical note that fresh-install setup does not invoke `DebianRootfsInstaller` is superseded. Current `LinuxRuntimeManager.startSetup()` contains a Mika-native first-run path that downloads/verifies/installs the pinned rootfs when absent, extracts Studio core, launches the authenticated Node Bridge under Mika/PRoot, health-checks it and finalizes or rolls back rootfs activation. **This is source integration, not acceptance.** The pinned Debian v3 release asset is still not published because redistribution/source-offer and FFmpeg codec/patent review remain open; target-device download, install, launch, DNS/TLS, Bridge and recovery remain NOT VERIFIED. Do not publish the rootfs or mark these criteria complete until legal review and device evidence are available.

### New source-level evidence — 2026-12-31

- **Multimodal reference path:** acquisition prepares bounded frame/audio assets; `cs.inspect_reference_media` sends real image/audio blocks through MCP; `HubModelAdapter` converts those blocks to provider image/audio payloads and rejects unverified modality capability; `cs.save_reference_media_analysis` persists only against a short-lived inspection token and matching source fingerprint. Latest Python validation [#52872427565](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872427565) passed 704 tests (1 skipped), including new tests for bounded frame payloads, actual probed media type, provider payload forwarding and fail-closed modality checks. **Not yet accepted:** no live-provider semantic quality/coverage run and no target-device end-to-end Conversation test.
- **Timeline interaction:** backend absolute-position move contract and bridge are covered by Python tests; Android direct drag/proportional timeline source compiled and JVM tests passed in [#52871761019](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52871761019). **Not yet accepted:** physical touch accuracy, overlap UX, playhead/seek, zoom/scroll, rich track rendering, live composition preview and final export parity.
- **Media3 adapter:** bounded preview/export source and duration fix are present, but Studio integration and device export are NOT VERIFIED. Android validation is pending in [#52872483814](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872483814).

These are source/test milestones only. The overall product acceptance gate remains **BLOCKED**; no APK build is authorized by these results.

Python evidence was subsequently hardened and rerun: [run #52872578037](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872578037) on commit `7ac2893eb875da9a2cd21268395dc51e62c171a2` passed 704 tests (1 skipped), with multimodal image/audio payload assertions locating blocks by type rather than assuming array order. This supersedes the earlier #52872427565 test snapshot. The live-provider and physical-device acceptance requirements above remain open.

Media3 dependency gate correction: both 1.11.2 and 1.5.1 failed AAR metadata checks because they require compileSdk 36 and 35 respectively. The adapter is now pinned to 1.4.1 for the current compileSdk 34 baseline, and timeline gaps fall back to the CS backend renderer because the 1.4.1 sequence API has no gap builder. The exact Android validation is pending in [run #52873630520](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52873630520). This remains a source spike, not product acceptance.
