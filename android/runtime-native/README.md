# Mika-based Android native sandbox

The selected CS runtime uses the pinned Mika Android sandbox components:

- `libmikarun.so`: process-group supervision, timeout, process/file limits, PTY and default-off seccomp network isolation.
- `libproot.so`: PRoot 5.4.0 with the four Android patches in `tools/sandbox/patches/`.
- `libproot_loader.so`: PRoot's loader, passed through `PROOT_LOADER`.

Build with:

```sh
ANDROID_NDK_HOME="$ANDROID_HOME/ndk/28.2.13676358" bash tools/sandbox/build-native.sh
```

The builder verifies locked upstream source checksums, applies the pinned patches, and writes native libraries into `../app/src/main/jniLibs/arm64-v8a`. It also creates a corresponding source-compliance archive under `android/build/sandbox-native/out/`.

The native workflow validates AArch64 ELF and 16 KB LOAD alignment. It does not execute Android binaries on the Linux runner; `libmikarun.so --self-test`, seccomp availability and process behavior still require an Android device run.

The old Termux PRoot package workflow and its standalone launcher were removed. Do not reintroduce them as the selected runtime.
