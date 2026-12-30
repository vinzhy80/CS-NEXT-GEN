# Android PRoot runtime build and acceptance

Status: **Mika-based source build configured; CS CI result pending; target-device execution NOT VERIFIED.**

## Approved runtime

The selected Android sandbox is adapted from the pinned Mika source revision documented in [ANDROID_SANDBOX_ADOPTION.md](ANDROID_SANDBOX_ADOPTION.md). CS uses only the native sandbox components and process-supervision patterns, not Mika's app, UI, Alpine rootfs or product backend.

- PRoot 5.4.0 from `proot-me/proot`, GPL-2.0-or-later.
- talloc 2.4.3, LGPL-3.0-or-later.
- Four pinned Android PRoot patches: exit-kill, seccomp ENOSYS handling, ARM64 path syscalls, and link2symlink/fstat handling.
- `libmikarun.so`: CS-managed process launcher, Apache-2.0, built from the source SPDX header.
- `libproot_loader.so`: PRoot loader, used through `PROOT_LOADER` from Android's extracted native-library directory.
- Target: Android `arm64-v8a`, NDK `28.2.13676358`, API 30 baseline, 16 KB ELF LOAD alignment.

The older Termux-package-based PRoot 5.1.107.106 artifact passed its own ELF checks but is **not the selected target**. It remains a reference/fallback only and must not be staged into the production APK.

## Reproducible source build

Source inputs:
- `android/runtime-native/tools/sandbox/sources.lock`
- `android/runtime-native/tools/sandbox/patches/proot-*.patch`
- `android/runtime-native/app/src/main/cpp/mikarun/mikarun.c`

Builder: `android/runtime-native/tools/sandbox/build-native.sh`.

Workflow: `.github/workflows/mika-sandbox-native.yml`.

The workflow:
1. Installs the exact pinned Android NDK and host build tools.
2. Downloads PRoot 5.4.0 and talloc 2.4.3 over HTTPS and verifies locked SHA-256 values.
3. Applies all four Android patches in filename order.
4. Builds the static PRoot loader, Android PRoot executable and process launcher.
5. Verifies AArch64 ELF, 16 KB LOAD alignment and that runtime dependencies are limited to Android platform libraries.
6. Creates a source-compliance archive containing exact upstream archives, patches, launcher source, build script and licence notice.
7. Uploads the binaries, checksum manifest and corresponding source bundle as `cs-mika-sandbox-android-arm64`.

A successful cross-build is not proof that the binary executes on the target phone. The CI workflow cannot claim device self-test unless it actually runs on an Android device.

## Debian rootfs

CS continues to build its own Debian Trixie ARM64 rootfs; Mika's Alpine rootfs is not used. The latest yt-dlp-enabled rootfs v2 and source-inventory build is [run #52865027616](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52865027616), exact commit `a798fc17dfb4bfe64406c23e4d4d3182a9973814`. It installed yt-dlp `2025.04.30-1` and verified Python, pip, Git, Node built-ins, authenticated Node Bridge and Python Agent Hub CLI. Artifact ID `18286729717`; ZIP SHA-256 `6e317cd166851fbe91db60b505c1fe7c3c12c341a533af2e5943097875cc1740`; rootfs archive size 288,181,710 bytes; expanded tree 824,992,420 bytes; archive SHA-256 `86356e3ebbdcd2da77268acfaa35a11497ff68323573f90eff4fa6fc71e791d3`. Artifact includes 356 binary packages, 251 source package/version entries and 348 copyright-file paths. `media_fetcher.py` prefers the verified user cache and falls back to the runtime's system yt-dlp package.

This temporary GitHub Actions artifact is not a durable production download endpoint. Rootfs redistribution is **NOT CLEARED** pending package-level licence/source-offer and codec/patent review. Do not publish the Debian release or embed the rootfs before that review.

## CS integration sequence

1. Build and verify the Mika native components from the exact pinned source.
2. Add the components to the APK through `jniLibs/arm64-v8a`; execute `libmikarun.so --self-test` on Android and explicitly report seccomp/PTY availability.
3. Use the Rust rootfs installer helper to stage and validate Debian, retaining rollback until runtime health checks pass.
4. Implement the Mika-style process argument/environment contract: `mikarun --net ... --timeout ... -- libproot.so ...`, `PROOT_LOADER`, private `PROOT_TMP_DIR`, restricted device binds, `/proc` and `/sys`.
5. Run the existing authenticated Node Bridge inside Debian as a transitional compatibility stage, preserving current home/workspace/session paths. Do not remove Node until Python JSONL bridge parity is proven.
6. Move the long-lived control bridge to JSONL over managed process stdin/stdout; keep callback operations on a separate per-run abstract Unix socket with peer-UID and one-time-token validation.
7. Verify process-group cleanup, timeout, cancellation, output/file/process limits, network-off seccomp, DNS/TLS when network is allowed, storage confinement, app restart and recovery on Android 13 ARM64.
8. Only after runtime and product acceptance, switch setup to Debian+Mika and consider an APK build.

## Current evidence

- Legacy Termux PRoot package [run #52832215185](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52832215185): PASS for its own AArch64/linker/dependency/RUNPATH checks; **not the approved target**.
- Mika-based CS native build [#52863070388](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52863070388) **PASSED** on commit `2b658a5ea33e9a1c94190909ed41ca531410e4e1`. Artifact ID `18287228323`, size 1,019,724 bytes, ZIP SHA-256 `68892e588709ee64b9d36bf65a2fb35adff1731c5c699323e9fd37f7384bc4b0`. The artifact contains the three binaries, manifest, full SHA256SUMS and source-compliance archive. AArch64, 16 KB LOAD alignment, platform dependency, source checksum and artifact checksum checks all passed. Android device self-test remains NOT VERIFIED.
- Debian rootfs [run #52833706559](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52833706559): PASS for native ARM64 package and Bridge smoke checks; redistribution not cleared.
- CS Android source/JVM validation [#52865260113](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52865260113) **PASSED** on exact commit `3c78a43514eec5943fd118c2adf390a138bf67a5`, covering the Mika launcher, secure path staging, Debian Bridge adapter, first-run Debian download/install, health check and rollback/finalization. The Debian v2 release remains unpublished pending redistribution review. Device execution, process recovery, JSONL bridge parity and full app acceptance remain NOT VERIFIED.

No final APK build is authorized by this status.
