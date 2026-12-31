# Android sandbox runtime adoption

**Decision (2026-12-31): adopt selected runtime components and build techniques from [xiaoyc/mika](https://github.com/xiaoyc/mika), not the Mika application.** This replaces the Termux-package-based PRoot build as the target Android runtime. The existing Termux PRoot build remains a fallback/reference until the replacement passes CS integration gates.

## Scope

Reuse/adapt only the independently useful sandbox components:

- PRoot 5.4.0 from `proot-me/proot`, built for Android `arm64-v8a` with the pinned Android NDK and four Android-focused patches.
- `libproot.so`, `libproot_loader.so`, and the `libmikarun.so` process launcher. The launcher provides process-group cleanup, timeout, output/file/process limits, PTY support, and optional seccomp network isolation (network disabled by default).
- The Kotlin runtime patterns for a verified rootfs install, safe extraction, atomic replacement, constrained PRoot binds, environment allowlisting, and process supervision.
- The per-run abstract Unix-domain callback bridge: random socket name and token, peer-UID validation, bounded connections, request timeout, rate-limited progress, and cancellation when the run ends.
- The upstream device-test cases as a security/acceptance checklist.

Do **not** import Mika's app UI, local AI agent, Alpine rootfs, package-management policy, or unrelated product features. CS continues to use its own Android UI, Workspace/Conversation model, Python Content Engine, provider catalogue, MCP tools, and hosted model providers.

## CS-specific runtime design

1. Keep the Debian ARM64 rootfs produced by CS's own rootfs workflow. Do not substitute Mika's Alpine rootfs.
2. Download the rootfs as a separately versioned artifact; verify SHA-256 before installation; extract with entry/size/path/symlink limits into a fresh directory; atomically swap only after validation. Keep user workspace and Conversation data outside the replaceable rootfs.
3. Run the long-lived Python control bridge through PRoot using JSONL over process stdin/stdout. This removes the Node localhost HTTP server and avoids opening a listening TCP port. Preserve request IDs, streaming events, cancellation, and bounded output.
4. Use a per-run abstract Unix socket only for callbacks from the sandbox to Android (share/export/approved phone actions). It is not a replacement for the main JSONL control channel.
5. Keep the Rust agent/provider worker separate from the Python content-domain engine. Rust/Tokio/Rig remains a staged agent-runtime spike; it is not yet integrated. No local LLM is required.
6. Use network policy per process. The AI/provider process needs outbound network; render and local media-processing commands should run without network where possible. Never silently switch to a paid provider.

## Source pins and licensing

Reference source commit: `b524369f11a7f215c864af778e7ebbad8d71a4cd` (Mika main, 2026-12-17). Its CI run `50009888110` completed successfully.

- Mika application/runtime wrapper and `mikarun.c`: Apache-2.0. Preserve the upstream copyright/NOTICE when adapting.
- PRoot 5.4.0 and Android patches: GPL-2.0-or-later. Ship corresponding source and license text.
- talloc 2.4.3: LGPL-3.0-or-later. Ship corresponding source and license text.
- The reference build script contains an outdated MIT label for `libmikarun.so`; the source header and repository notice identify Apache-2.0. Use the source header/NOTICE, not that stale comment.
- Do not copy Mika's prebuilt binaries. Rebuild from pinned source and verify checksums in CS CI.

## Evidence and limitations

- Mika's latest CI passed, and its CI compiles the Android instrumentation/device-test source. Its workflow explicitly does **not** execute those device tests; the APK workflow is a build, not a device-test result. Treat Mika as a strong implementation reference, not proof of execution on the Poco F3.
- CS's previous Termux-based PRoot ARM64 artifact built successfully (workflow run `52832215185`), but it is not integrated into the app and is no longer the selected target.
- CS's latest Node-enabled Debian ARM64 rootfs artifact built successfully (workflow run `52833706559`), including authenticated Node Bridge and Python Agent Hub smoke checks, but it is not yet published as a durable release or installed by fresh setup.
- No CS device runtime acceptance has passed yet. Do not mark the runtime integrated or build the final APK until the CS runtime, bridge, provider, and product gates pass.

## CS implementation checkpoint (2026-12-31)

- CS rebuilt Mika's pinned native components from source in [run #52863070388](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52863070388): PRoot 5.4.0, loader and `mikarun`; AArch64, 16 KB LOAD alignment, platform-only dependencies and full source/artifact checksum verification passed. Artifact ID `18287228323`; source/licence inventory is in [MIKA_SANDBOX_LICENSE_REVIEW.md](../audit/MIKA_SANDBOX_LICENSE_REVIEW.md).
- CS now has `MikaSandboxLauncher`, a Debian Bridge adapter, a Debian-first setup path that downloads/verifies the pinned v3 rootfs candidate, and a process-manager selector that retains the existing authenticated Node Bridge during transition. The old Termux bootstrap remains only for APKs without the Mika native libraries.
- Android source/JVM validation [#52865260113](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52865260113) **PASSED** on exact commit `3c78a43514eec5943fd118c2adf390a138bf67a5`, including Mika launcher, secure rootfs/temp paths, Debian Bridge adapter, DNS filtering, first-run rootfs download/install and rollback/finalization.
- The fresh-install download/install path is wired and the installer constants now pin the v3 candidate, but the immutable v3 GitHub Release has not been published because package/source/notice and codec review remains open. The Node-to-JSONL bridge migration and Rust/Tokio agent worker remain future implementation steps.
- No Android device self-test, app-level PRoot execution, seccomp/network-isolation acceptance or final APK build has passed.

## Required acceptance gates

- Reproducible NDK build; verify ELF ABI, 16 KB page alignment, linker dependencies, and SHA-256 manifest.
- `libmikarun.so --self-test` passes on Android; seccomp unavailability must be explicit and must not silently claim network isolation.
- PRoot launches the Debian ARM64 rootfs and executes a smoke suite: shell, Python, FFmpeg, DNS/network policy, and cancellation.
- Rootfs installer rejects checksum mismatch, path traversal, unsafe links, excessive entries/size, and interrupted extraction; prior working rootfs remains intact after failure.
- Process runner enforces timeout, process/file/output bounds, kill-on-exit, explicit environment allowlist, and minimal `/dev` binds. Never bind all of shared storage.
- Callback bridge validates peer UID and one-time token, rejects oversized/malformed requests, rate-limits progress, and closes/cancels work at run end.
- Device tests cover process cleanup, network isolation, workspace confinement, symlink escape, host-socket access, and Android 13/API 33 ARM64 behavior.
- Main Chat/Conversation and Studio continue to work through the new bridge before Node is removed.


## Concat source review (2026-12-31)

The candidate was inspected directly at upstream commit `09ec953ff2f3f3659065399c3db1dceb04acd150` (workspace version 0.2.15). The Android Kotlin/Compose shell calls a Rust `concat-mobile` cdylib through UniFFI; the crate itself explicitly describes this mobile path as a spike. Its debug build can fall back to `FakeEngineBridge`, whose preview/export are not real editing. CS must require the native bridge and prove `isFake == false` before accepting any result. The Free Licence 1.0 has a defined under-US$100,000 revenue condition, mandatory Powered By Concat attribution, no standalone engine/toolkit/API offering, and third-party obligations; the AGPL/commercial paths and FFmpeg/MPL/GPL/model/codec obligations remain distinct. A detailed source, licence, integration and device-test review is recorded in [CONCAT_ENGINE_ADOPTION_REVIEW.md](../audit/CONCAT_ENGINE_ADOPTION_REVIEW.md). Recommendation: bounded ARM64 technical spike only; no wholesale app/UI adoption and no distribution approval.


## Debian rootfs v3 build checkpoint (2026-12-31)

- Candidate rootfs v3 build [#52866756104](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52866756104) **PASSED** on exact commit `6364de711d9e888fe4b5cb9a4d7a007b7ea7e479`. Artifact ID `18289870000`, ZIP SHA-256 `08dc0ab4c4a721da6891c373c021e6e95a47c28c60618ab75c9063d5b581027f`; rootfs archive 286,378,474 bytes, expanded 807,836,514 bytes, SHA-256 `b56d9329e26e55d03c0f771a0d82d78f634d5e45fb895d37a79d5a2bfa27a6c6`.
- The candidate includes yt-dlp `2026.12.12` plus its pinned source archive and checksum file. CI smoke checks passed for native ARM64 Python, pip, Git, Node, FFmpeg/ffprobe, yt-dlp, authenticated Node Bridge and Python Agent Hub. Package inventory: 346 binary packages / 241 Debian source-package versions.
- Android source/JVM validation [#52866755886](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52866755886) **PASSED** on the same exact commit. It did not assemble an APK or execute on a physical device.
- The Android installer source now pins the v3 archive size and SHA-256; the corresponding durable GitHub Release is not published. Do not package or distribute until the exact v3 package/source/notice inventory and codec/patent review are cleared. Redistribution remains NOT CLEARED; device runtime acceptance remains NOT VERIFIED.
- Detailed exact-artifact review is tracked in [DEBIAN_ROOTFS_LICENSE_REVIEW.md](../audit/DEBIAN_ROOTFS_LICENSE_REVIEW.md).
