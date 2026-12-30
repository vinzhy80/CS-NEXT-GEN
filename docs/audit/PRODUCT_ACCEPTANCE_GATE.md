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
- [ ] Studio provides the approved professional editing capabilities required by the product, with real backend parity; composition preview is not misrepresented as a live editor canvas.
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

Current state: BLOCKED.

- Python validation [run #52817660683](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52817660683) passed on exact code commit `edd032a74f04755cc2ae472e0cc1c7583048bc26`: 693 tests, 1 skipped. This verifies Python unit/contract tests only.
- Android source/JVM validation [run #52820880552](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52820880552) passed on exact code commit `4a2a4098d6c2b094ede6bf44f7e5466520c10683` (`BUILD SUCCESSFUL` in 2m 3s). This compiles Kotlin and runs JVM tests; it does not assemble or install an APK.
- Initial Debian Trixie ARM64 rootfs build [run #52816085575](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52816085575) passed, but it omitted Debian package copyright notices and is **not for redistribution**. Copyright-complete rootfs build [run #52827448589](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52827448589) passed, but it lacks Node and is superseded. The current Node-enabled rootfs build [run #52830318259](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52830318259) passed on `825139a40de391aac3328b31484d0faf10480e7c`: 283,473,391-byte archive, 804,961,083-byte unpacked rootfs, SHA-256 `708aed7391e1abfb0fffc62e6210ae8936d73ce3effce6bbfe112a664d08be4d`, package and copyright inventories, and Node CommonJS smoke test. Manual release is gated on explicit redistribution-review confirmation; no release has been published.
- Android ARM64 PRoot package workflow [run #52819051861](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52819051861) passed on `b6744a5c3c4958488596debbbd1660451a2c4255`. Artifact `cs-proot-android-arm64` (ID `18270556570`) passed AArch64 ELF, Android linker, dependency and embedded-loader checks. Device execution and app integration are still NOT VERIFIED.
- The active app runtime remains Termux-based. Debian+PRoot installation, migration/rollback, Bridge operation inside the guest and target-device acceptance are NOT VERIFIED.
- The legacy `android/scripts/build-apk-local.sh` still packages Termux bootstrap and is not an approved candidate build path. Do not dispatch an APK build until this gate is accepted.

- Rust rootfs helper [workflow #52826104163](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52826104163) passed on exact commit `acee2dce123baa8df7e6713233d6874cde58ecf5`: all 12 host unit/security tests passed, including archive traversal/limits, symlink-backup rejection, executable mode preservation, interrupted-activation recovery, rollback and finalize. Android ARM64 `cargo check` and NDK-linked release build passed. Artifact `cs-runtime-helper-android-arm64` (ID `18272272239`, ZIP SHA-256 `f10d504fe26dd6d19177ef72eb6f80efa401456b1532cedb5e055e13da9d341e`); its 604,392-byte executable SHA-256 is `2e38d68b15aec01582686ba3dff845c7d97bd1e9998369dec5fd018accb4eb07` contains the Android ARM64 helper and Cargo.lock. This does not prove execution on Android, app integration, PRoot launch, Bridge operation or device migration acceptance.

- The helper Cargo.lock is now committed and the current CI workflow requires `--locked` for tests, target checks and release builds. The NDK-linked helper binary is a build artifact only; it has not been installed or executed by the Android app.

- Android source/JVM validation [run #52826513607](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52826513607) passed on exact commit `36dd2976264f6610c657d967287962c6769c196a` (`BUILD SUCCESSFUL` in 1m 50s), compiling the app-private Debian installer adapter and running JVM tests. This is not APK assembly or device/runtime acceptance.

- The Kotlin adapter contains a pinned HTTPS rootfs downloader with expected byte-count/SHA-256 checks, app-private staging, free-space preflight and cancellation handling. It points to the planned release tag but is not wired into first-run setup; no release has been published and no runtime switch has occurred.

- The app downloader now pins the corrected rootfs artifact's exact byte count and SHA-256 in the signed app source. The release URL is not live until the gated release workflow is run; setup remains disconnected from the downloader.

- Beranda now keeps the active Conversation in an integrated Chat surface with a visible return control. Android source/JVM validation [run #52827897721](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52827897721) passed on `a238e242fc`; it did not assemble an APK. The subsequent corrected rootfs hash/size pin is under validation [run #52828429846](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52828429846).

- Corrected Debian checksum/size pin Android source validation [run #52828429846](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52828429846) passed on exact commit `262d8c43e2fc15e52b4eb2c6da9d79b1b529d428`. This verifies Kotlin source/JVM tests only; no APK assembly or rootfs download/device test occurred.

- **PRoot packaging correction required:** independent inspection of the first artifact found `DT_RUNPATH=/data/data/com.termux/files/usr/lib`. Do not ship or execute that artifact as the app-managed runtime. The packaging script now patches RUNPATH to `$ORIGIN/../lib` and verifies the exact value; corrected PRoot build [run #52829922307](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52829922307) is IN PROGRESS. App acceptance remains blocked until the corrected artifact passes and is later executed on device.

- The downloader is now pinned to the Node-enabled rootfs run #52830318259. The previous rootfs artifact is not the final Bridge runtime and must not be published as the app runtime.


## 2026-12-31 runtime evidence correction

- The latest Node-enabled Debian rootfs supersedes run #52830318259: [run #52833706559](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52833706559) passed on commit `f7f68f91c978805f472967178057d3ee4d81ff4f`. Archive: 283,435,999 bytes; unpacked: 804,753,935 bytes; SHA-256: `f94971a71feb4d9e3def7823005a26eebb24f228d06817029602969bb22f770a`. Native ARM64 smoke tests passed for Python, pip, Git, Node built-ins, authenticated Bridge and Python Agent Hub CLI. Package and copyright inventories were uploaded. This artifact remains **NOT CLEARED FOR REDISTRIBUTION** and no release has been published.
- Corrected Android/Bionic PRoot package supersedes the earlier Termux-RUNPATH artifact: [run #52832215185](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52832215185) passed on commit `7f2d5cccc5462a172cb9de4e5987c17a1e0f059a`. Artifact ID `18276100731`, ZIP SHA-256 `618ae616e83db413ade2020b03ffe8d25a665ed5a5bb36ee20f7273a9b7069f8`; AArch64 ELF, Android linker, bundled dependencies and exact `$ORIGIN/../lib` RUNPATH checks passed. The archive includes checksum-pinned upstream source/compliance material. This is a CI packaging result, not device execution or production legal clearance.
- App-private PRoot launcher source now verifies packaged assets/checksums, propagates Android active-network DNS, restricts bind sources to app-private directories, isolates guest environment from host PRoot library paths and launches a guest command. It remains disconnected from setup and the active Bridge. Android source validation after repairing malformed test imports is [run #52860891138](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52860891138) on commit `6e76d4af5ddef77c4bbd3939439ea4dbb121a0e1`; it must finish successfully before this change can be marked PASS. No APK build or device acceptance is claimed.
- **Current gate remains BLOCKED.** In particular, the app runtime is still Termux-based; Debian installation, PRoot launch, Bridge migration, process lifecycle/recovery, data-preserving rollback and target-device acceptance remain unverified.
