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
- Debian Trixie ARM64 rootfs build [run #52816085575](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52816085575) passed on `db696a11d4f51e41b73d1ae2cfdca0419b2de7c7` and uploaded a rootfs artifact. This does not verify PRoot or Android runtime integration.
- Android ARM64 PRoot package workflow [run #52819051861](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52819051861) passed on `b6744a5c3c4958488596debbbd1660451a2c4255`. Artifact `cs-proot-android-arm64` (ID `18270556570`) passed AArch64 ELF, Android linker, dependency and embedded-loader checks. Device execution and app integration are still NOT VERIFIED.
- The active app runtime remains Termux-based. Debian+PRoot installation, migration/rollback, Bridge operation inside the guest and target-device acceptance are NOT VERIFIED.
- The legacy `android/scripts/build-apk-local.sh` still packages Termux bootstrap and is not an approved candidate build path. Do not dispatch an APK build until this gate is accepted.

- Rust rootfs helper [workflow #52823233822](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52823233822) passed on exact commit `6928fcd98933075c94710550d48340501002ad91`: host unit tests and Android ARM64 `cargo check` passed. It verifies archive SHA-256, extracts into app-private staging, checks Debian rootfs markers, activates the new directory and retains the previous runtime for explicit rollback. This does not yet prove malicious archive rejection on the latest security regression test, an Android NDK-linked executable artifact, integration with the app, PRoot launch or device acceptance.
- Latest runtime helper workflow [run #52823383661](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52823383661) is validating the added malicious tar traversal test and NDK-linked Android ARM64 executable packaging; no result is claimed yet.
