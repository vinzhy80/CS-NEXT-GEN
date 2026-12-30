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

CS continues to build its own Debian Trixie ARM64 rootfs; Mika's Alpine rootfs is not used. The latest native ARM64 rootfs/Bridge smoke build is [run #52833706559](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52833706559), exact source commit `f7f68f91c978805f472967178057d3ee4d81ff4f`. It verified Python, pip, Git, Node built-ins, authenticated Node Bridge and Python Agent Hub CLI. Archive SHA-256: `f94971a71feb4d9e3def7823005a26eebb24f228d06817029602969bb22f770a`. Package/copyright inventories are included.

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
- Mika-based CS native build [run #52862233991](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52862233991) **PASS** on exact commit `733db52f28ef1e946378d58630ae2c959577c262`. Artifact `cs-mika-sandbox-android-arm64` ID `18285748746`, ZIP size 1,019,835 bytes, SHA-256 `61f101d4e03a54563535e16256bcd070388b6fbbb9c660387d99651e0fb3f530`. Component SHA-256: `libproot.so` `3184f54e363b560f128ce888c69d434fa6bfe80293c9fff47108456e79e48fe2`; `libproot_loader.so` `a73384d2f78b535936401ddee33909ae91966812e56437a16486934e0faa588c`; `libmikarun.so` `3daa38a1543aed7c93e605f6df585c3e2d169d56f00c556d8726a93eadab477a`. AArch64 ELF, 16 KB LOAD alignment, Android platform-only dependencies and source-compliance bundle checksum passed. This artifact expires 2027-01-13 and is not a durable production download endpoint. The app-side launcher now has a supervised Bridge adapter and host-only PRoot environment cleanup, but Android source/JVM validation is still running at [#52862919518](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52862919518). Device self-test, runtime installation and app acceptance remain NOT VERIFIED.
- Debian rootfs [run #52833706559](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52833706559): PASS for native ARM64 package and Bridge smoke checks; redistribution not cleared.
- CS device execution, native self-test, runtime installation, process-supervisor integration, JSONL bridge parity and full app acceptance: **NOT VERIFIED**.

No final APK build is authorized by this status.
