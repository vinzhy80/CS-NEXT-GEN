# Legacy Termux PRoot build record — superseded target

Status: **REFERENCE/FALLBACK ONLY. Do not use this as the selected CS runtime.** The target decision changed to the pinned Mika PRoot 5.4.0 sandbox described in [ANDROID_SANDBOX_ADOPTION.md](ANDROID_SANDBOX_ADOPTION.md). The Termux-based artifact remains historical fallback evidence; its build success does not authorize app integration or runtime switching.

## Pinned build inputs

The Android ARM64 PRoot build is isolated from the CS app runtime and uses the Termux package build system only as a reproducible Android/Bionic toolchain.

- Termux package build-system commit: `a5f0d8f4f72ce2941cb6888acafc8cf74f954542`.
- PRoot: `5.1.107.106`, source archive SHA-256: `e2c0731f03a8b8812217dd51a08e3cb88586ce96d461d1fd2789050509403cda`.
- talloc: `2.6.0`, source archive SHA-256: `26e4cfaaf37ef924b453079fcc08ef5deb612caf6579b11fe29ebedd6f60d93d`.
- libandroid-shmem: `0.7`, source archive SHA-256: `1e5ff8459bc0a8c229dd8a94b27d119987e09ef3414331c2b5ebfff20b98e867`.

The build removes Termux's separately installed loader path and embeds the PRoot loader in the executable. The output is expected to use Android's `/system/bin/linker64`; only the PRoot binary and its two non-platform shared libraries are packaged. No Termux app, Termux prefix or Termux runtime is required at execution time.

## Historical reproducible workflow (not the selected target)

Workflow: `.github/workflows/proot-android-runtime.yml`.

The workflow:
1. Checks out the exact pinned Termux package-builder revision.
2. Builds its Android package-builder container from the pinned Dockerfile.
3. Builds `libandroid-shmem`, `libtalloc` and `proot` for AArch64.
4. Extracts the Android executable and shared libraries from the packages.
5. Checks ELF architecture, Android dynamic linker, non-platform dependencies and the absence of the Termux-only external loader path.
6. Produces SHA-256 checksums, a manifest and the matching source-compliance bundle, then uploads `cs-proot-android-arm64`.

The packaging script is `android/scripts/package-proot-runtime.sh`. It fails closed if any expected package, library, ELF property or pinned source checksum is missing.

## Source and licence obligations

The output includes checksum-pinned PRoot, talloc and libandroid-shmem source archives, the package recipes and the relevant Termux package-builder scripts.

- PRoot package metadata: GPL-2.0.
- talloc: GPL-3.0.
- libandroid-shmem: BSD 3-Clause.

The source bundle improves reproducibility and source availability. It does not replace a separate distribution/licensing review before shipping the binary in a production APK. Preserve notices and provide corresponding source and build scripts with any redistributed binary.

## Acceptance gates — still required

A successful package build is not proof that PRoot works on Android devices. Before switching the app runtime:

- Verify the PRoot binary actually starts on the target Android API level and device ABI.
- Import the Debian Trixie ARM64 rootfs into an app-private staging directory; reject traversal, symlink escapes, truncated archives and checksum mismatch.
- Launch a Debian shell through PRoot and verify Python, pip, Git, FFmpeg and FFprobe from inside the guest.
- Verify DNS, TLS, `/dev`, `/proc`, `/sys`, app-private storage and explicitly granted media binds without exposing unrestricted host paths.
- Verify the authenticated local Bridge, provider calls, cancellation, process cleanup, app restart and runtime recovery.
- Keep the existing Termux-based runtime intact as rollback until the new runtime passes device acceptance. Do not migrate or delete user data during the initial installation.
- Only then make Debian+PRoot the active runtime and consider APK packaging.

**Current product state:** the Debian rootfs has an exact-commit CI build artifact. The Android PRoot workflow passed on exact code commit `b6744a5c3c4958488596debbbd1660451a2c4255`; artifact `cs-proot-android-arm64` (ID `18270556570`, ZIP SHA-256 `240b9240d8fe51eafb91d0029174f1a623598eead3e644fb31a2fb4aa0c5c840`) contains the PRoot executable, runtime libraries, manifest, checksums and source-compliance bundle. PRoot installation, secure extraction, runtime command adapter, migration/rollback and physical-device acceptance remain incomplete. No APK build is authorized by this document.

---

## Status update — 2026-12-31

The Termux-based PRoot ARM64 build completed successfully in workflow run `52819051861` and produced artifact `cs-proot-android-arm64` (1,838,867 bytes). The Debian ARM64 rootfs build completed successfully in workflow run `52816085575` and produced artifact `cs-debian-trixie-arm64-rootfs` (246,742,399 bytes). Both artifacts were temporary GitHub Actions artifacts and neither is integrated into the Android app.

**Target decision changed:** use the selected Mika PRoot 5.4.0 Android sandbox approach documented in [ANDROID_SANDBOX_ADOPTION.md](ANDROID_SANDBOX_ADOPTION.md), not the Termux PRoot package builder. Keep the Debian rootfs workflow. The existing Termux build is retained only as a fallback/reference until the replacement passes its own build and smoke gates.

License note: PRoot source is GPL-2.0-or-later; talloc source headers identify LGPL-3.0-or-later. Do not infer the talloc license solely from the Termux package metadata; include the upstream source license and record the packaging metadata discrepancy. Mika's `mikarun.c` is Apache-2.0 according to its source header/NOTICE, despite an outdated MIT comment in the reference build script.

Still **not done**: native runtime integrated into CS APK; Debian rootfs downloaded/verified/installed by app; process runner and JSONL bridge integrated; Android device tests executed; Python/Node bridge parity; product acceptance. No final APK build is authorized by this status.
