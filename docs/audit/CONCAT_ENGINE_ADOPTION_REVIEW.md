> **SUPERSEDED (2026-12-31):** Concat is rejected as the CS-NEXT-GEN editing-engine target. Do not add, update or package the Concat submodule/native engine. The replacement candidate and acceptance gates are documented in [ENGINE_REPLACEMENT_DECISION.md](../architecture/ENGINE_REPLACEMENT_DECISION.md).

# Concat editing-engine adoption review

**Status: PROMISING ENGINE CANDIDATE; NOT YET APPROVED FOR INTEGRATION OR REDISTRIBUTION.**  
**Reviewed:** 2026-12-31  
**Upstream:** https://github.com/jub0t/Concat  
**Reviewed upstream commit:** `09ec953ff2f3f3659065399c3db1dceb04acd150`  
**Workspace version:** `0.2.15`  
**CS decision:** adopt selectively behind a CS-owned adapter only after the gates below pass. Do not replace CS Workspace, Conversation, Research/Content Learning, agent orchestration or product navigation with Concat's app.

## Executive decision

Concat is a materially stronger editing-engine candidate than building a complete non-linear editor from scratch. The upstream repository contains a native Android Kotlin/Jetpack Compose shell and a Rust engine exposed through UniFFI. Its mobile engine uses the existing timeline/document, media, render, speech and export crates, and implements an Android Surface preview path with wgpu plus CPU fallback.

However, the upstream mobile crate describes itself as a **spike**, not a production-stability guarantee. The repository also contains an in-memory FakeEngineBridge. A debug build can silently use that fake if native bindings are absent or the native library fails to load; its preview is a placeholder and its export copies the first video. A release build refuses to fall back, but CS must still explicitly assert and test `isFake == false` before accepting any editor result. Source presence or a successful Kotlin build is not proof of real editing.

The best route is to reuse the Rust engine/API and selected mobile integration patterns, not Concat's app shell or branding. CS remains the product owner and keeps its own Android UI, Workspace/Conversation data model, agent and research systems, media provenance and production orchestration.

## Verified upstream architecture

- `src/crates/concat-mobile/Cargo.toml` is a Rust `cdylib` named `concat-mobile`; its description explicitly says “Spike: the engine behind a native phone shell”.
- The mobile crate composes `concat-api`, `concat-core`, `concat-host`, `concat-doc`, `concat-export`, `concat-media`, `concat-render` and `concat-speech`; it exports `EditorApi`, `Preview` and events through UniFFI.
- Android preview obtains an `ANativeWindow` from a Surface and renders through a dedicated Rust thread. The documented fallback ladder is Vulkan → OpenGL ES → CPU. The code exposes frame, playback, seek and renderer statistics, including late frames, scrub latency and fallback count.
- Android media decoding enables hardware decode through Android MediaCodec. Audio integration uses Android NDK/AAudio context.
- `android-native/app` is a Kotlin/Jetpack Compose phone shell. `NativeEngineBridge` wraps UniFFI; `EngineBridge` is a JSON request/reply boundary with events and per-project preview.
- `android-native/build-rust.sh` builds the ARM64 native library with Cargo NDK, copies required shared libraries and generates Kotlin bindings. The app uses JNA for UniFFI calls.
- The upstream Android app declares minSdk 26, compileSdk 35 and NDK 28.2.13676358. The Rust workspace requires Rust 1.95.
- The upstream app package ID is `app.concat.editor`; CS must not reuse it.

Useful source locations:
- [Mobile crate manifest](https://github.com/jub0t/Concat/blob/09ec953ff2f3f3659065399c3db1dceb04acd150/src/crates/concat-mobile/Cargo.toml)
- [Mobile engine API](https://github.com/jub0t/Concat/tree/09ec953ff2f3f3659065399c3db1dceb04acd150/src/crates/concat-mobile)
- [Android native bridge](https://github.com/jub0t/Concat/blob/09ec953ff2f3f3659065399c3db1dceb04acd150/android-native/app/src/native/java/app/concat/editor/engine/NativeEngineBridge.kt)
- [Android engine bridge contract](https://github.com/jub0t/Concat/blob/09ec953ff2f3f3659065399c3db1dceb04acd150/android-native/app/src/main/java/app/concat/editor/engine/EngineBridge.kt)
- [Android build script](https://github.com/jub0t/Concat/blob/09ec953ff2f3f3659065399c3db1dceb04acd150/android-native/build-rust.sh)

## Upstream CI evidence on the reviewed source commit

The exact reviewed commit is not merely source-present. Upstream workflow [#52724326290](https://github.com/jub0t/Concat/actions/runs/52724326290) completed **SUCCESS** on commit `09ec953ff2f3f3659065399c3db1dceb04acd150`:

- Android ARM64 and x86_64 APK build jobs passed.
- The ARM64 job's 16 KB native-library alignment check passed.
- Android emulator smoke on API 30 and API 35 passed, including app launch and a real export.
- The workflow used the upstream Rust/NDK toolchain and the native Android engine, not a source-only Kotlin compile.

This is strong upstream evidence that the standalone Concat Android app and its native engine build and run in those emulator environments. It does **not** prove performance, stability, storage/thermal behavior or GPU compatibility on the target Poco F3/Snapdragon 870 device, and it does not prove CS adapter, Workspace/Conversation or provenance integration. CS must repeat its own exact-commit acceptance.

## Licensing and redistribution blockers

The upstream repository's default declared licence is AGPL-3.0-or-later. It also publishes a separate **Concat Free Licence 1.0** offer for Concat's own code. That offer is not a blanket licence for third-party components.

The Free Licence text states, among other conditions:
- Closed-source shipping and real-work use are permitted only while the licensee's defined annual Revenue is below US$100,000.
- The product must show readable “Powered By Concat” credit in the product and on its official website (if any), linking Concat's name to concatapp.com.
- Concat branding must be removed; CS must use its own name, icon and visual identity.
- The code may not be offered independently as an engine, library, SDK, development kit, hosted API or other toolkit. CS must not expose a reusable Concat engine service to third parties as a product.
- Third-party notices must be retained and passed on; updates, downloads and usage reporting must use CS-owned servers.
- If the defined Revenue reaches US$100,000, the licence gives a 90-day window to obtain a commercial licence, move to AGPL compliance or stop shipping/using the code.
- Media-format patent rights such as H.264, HEVC and AAC are expressly not granted.

The Commercial Licence page says it is not a grant by itself: a signed order and first-year payment are required. The AGPL route has its own source and network-use obligations and is not interchangeable with the Free Licence conditions.

Third-party review is mandatory. Upstream `THIRD_PARTY_NOTICES.md` identifies, among other items:
- Android FFmpeg is described as a source-built LGPL-2.1-or-later build, statically linked, using platform codecs. The Free Licence separately says LGPL users must be able to replace the shipped FFmpeg copy; the exact Android relinking/source delivery mechanism needs a technical and legal review.
- The time-stretching code in `concat-stretch` is MPL-2.0 and its covered source files must remain available.
- The downloadable person/background-removal model is GPL-3.0 and the Free Licence says to leave it out of a closed-source product.
- Slint's GPL-3.0-only licence applies to the upstream desktop window. CS should not import the Slint desktop shell; confirm the Android engine dependency graph does not pull desktop-only components into the shipped binary.
- Model weights, fonts, bundled media and every native dependency retain their own notices and terms.
- H.264/HEVC/AAC codec and patent exposure is separate from source-code licensing.

Do not mark the licence cleared merely because the Free Licence file exists. The chosen route, revenue condition, attribution acceptance, third-party source/notices, FFmpeg replacement mechanism and codec/patent position require an explicit owner/legal review before distribution.

Primary upstream licence references:
- [AGPL-3.0-or-later](https://github.com/jub0t/Concat/blob/09ec953ff2f3f3659065399c3db1dceb04acd150/LICENSE)
- [Concat Free Licence 1.0](https://github.com/jub0t/Concat/blob/09ec953ff2f3f3659065399c3db1dceb04acd150/LICENSE-FREE.md)
- [Commercial licence terms](https://github.com/jub0t/Concat/blob/09ec953ff2f3f3659065399c3db1dceb04acd150/LICENSE-COMMERCIAL.md)
- [Third-party notices](https://github.com/jub0t/Concat/blob/09ec953ff2f3f3659065399c3db1dceb04acd150/THIRD_PARTY_NOTICES.md)

## CS integration boundary

If the gates pass, implement a CS-owned adapter around the engine API. The adapter must:
1. Map each CS Workspace + Conversation to a stable, private Concat document/project location; never use Concat's separate project picker as the CS product's primary navigation.
2. Preserve CS asset IDs, source provenance, rights metadata and conversation context when media is imported, replaced, rendered or exported.
3. Keep editing commands and timeline state in the engine; keep AI planning, reference learning, research, asset acquisition and production orchestration in CS-owned backend services.
4. Expose actual editing controls and preview in CS Studio. Chat can invoke actions but must not replace the visible timeline, layers, audio controls or review surface.
5. Use the native bridge only. Fail closed if the native engine is missing; never show FakeEngineBridge output as real editing or export.
6. Bound render jobs, cancellation, memory, temp storage and background execution; persist jobs and recover them after process/app restart.
7. Keep all engine/MCP/API endpoints private to the app. Do not expose a third-party hosted engine API.
8. Avoid bundling optional local AI models unless their runtime, memory, licence and device cost have been independently accepted. The engine should remain usable for ordinary editing without a local LLM.



## CS native ARM64 spike result

CS's isolated native build [#52868580801](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52868580801) **PASSED** on upstream source commit `09ec953ff2f3f3659065399c3db1dceb04acd150` (CS workflow commit `fe2314276015ee4be89c9ae4a8afce9ceca05ac2`).

- Artifact `cs-concat-engine-arm64-spike`, ID `18291120669`, ZIP size 44,456,501 bytes, ZIP SHA-256 `dcc1bd2b3a1e7ec404fddbbad9dabb353555e3daae2542aae81a10ef9333ca31`.
- `libconcat_mobile.so`: 95,617,504 bytes (~91.2 MiB).
- `libc++_shared.so`: 9,236,352 bytes (~8.8 MiB).
- ELF AArch64 and 16 KB LOAD alignment checks passed for both libraries. SHA256SUMS verified. The only dynamic dependencies are Android platform libraries plus bundled `libc++_shared.so`; no Termux DT_NEEDED or RPATH/RUNPATH dependency.
- UniFFI bindings generated successfully. No APK was assembled and no device execution was performed.

This proves the upstream native engine can be built for CS's Android ARM64 target. It also exposes the lightweight-runtime concern: the two native libraries alone total about 100 MB uncompressed. Do not integrate this untrimmed build into the base APK before measuring stripped size and pruning optional speech/cutout modules or justifying their cost.

### Follow-up stripped-size measurement — CS run #52872367691

The second isolated ARM64 spike on the same pinned upstream source completed build, symbol stripping, ELF validation and checksum verification:

- `libconcat_mobile.so`: **95,617,408 → 79,593,600 bytes** after `llvm-strip --strip-unneeded` (about 16.8% reduction).
- `libc++_shared.so`: **9,236,352 bytes**.
- Native pair after stripping: **88,829,952 bytes** (about 84.7 MiB).
- Artifact ZIP: **41,680,986 bytes**, SHA-256 `3d9002a4d6b5e5e3e31ddc5e26d24dea6f20385dd99bff52aefaa88f6559ca13`.
- [CS ARM64 strip spike #52872367691](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872367691).

The reduction is useful but does not close the lightweight gate. The 79.6 MB engine is still too large to add blindly to the base APK. The measured dependency graph confirms two likely optional native-cost sources: whisper.cpp through `concat-speech`, and ONNX Runtime through `concat-vision/infer`. The next engineering experiment should produce a pinned CS-only feature-trimmed build and compare binary size, startup, memory and retained editor capabilities against this baseline. Do not claim pruning until the resulting ARM64 binary and real export smoke test pass.


## Lightweight-runtime risk found in the dependency graph

The upstream mobile crate is not a minimal timeline-only library. At the reviewed commit it unconditionally depends on concat-speech (which pulls whisper-rs/whisper.cpp), concat-host with gpu rendering, concat-vision inference (which pulls ONNX Runtime/ort), concat-render, concat-export, wgpu, and ONNX Runtime. Model weights may be downloaded separately/on demand, but native code and its transitive build/runtime dependencies are still part of the mobile engine.



Dependency detail: in the reviewed commit, concat-mobile and concat-api both depend on concat-speech (whisper-rs); concat-host enables gpu and depends on concat-vision with inference enabled, which pulls ort. There is no simple existing 'cutout' feature switch in this dependency graph. Pruning speech/vision requires coordinated feature-gating in both API/mobile crates and the host's vision modules, followed by new compile and behavior tests.

For CS, the essential first slice is timeline editing, preview, audio/video/image tracks, transitions/effects and export. On-device transcription and AI cutout are optional capabilities and must not be forced into the base editor runtime. Before adoption:
- Measure each generated ARM64 .so and the total APK/native payload from the CS spike.
- If speech/cutout modules materially inflate native size, startup, RAM or build time, create a pinned CS-specific trimmed adapter/fork that makes concat-speech and concat-vision/ort optional and gates their API call sites while retaining the GPU renderer.
- Keep narration, transcription, subtitle generation and visual segmentation optional and driven by the requested deliverable; do not download local models at first launch.
- Preserve the LGPL-only FFmpeg build and re-run the source/licence audit after any feature pruning.

This is a real trade-off against the user requirement for a lightweight Android runtime. A successful upstream build alone does not prove the full mobile crate is suitable for CS.

## API and data-model integration findings

The engine API is deliberately project-folder based internally. The mobile `EditorApi` exposes a JSON request/reply method and a separate preview handle; the API contract includes `project.create/open/get/save`, `media.import/probe`, `edit.apply/undo/redo`, preview-frame requests, export jobs and job status/cancellation. The wire contract carries typed timeline commands, track/clip IDs and timing in seconds.

This is compatible with CS only behind an adapter:
- Derive a stable private engine folder from the owning Workspace + Conversation IDs. Store the mapping in CS-owned metadata. The engine's internal `project.*` API names must never become a user-facing Project entity or navigation item.
- Keep CS media records and provenance authoritative. Import/copy only files whose source/rights state and storage policy allow it; map engine media paths back to CS asset IDs through a verified manifest.
- Convert CS compositions/edits to the Concat document model in one versioned adapter. Do not maintain two competing editable timelines. Decide which representation is canonical before migrating user compositions.
- The Rust `Api` is intentionally not thread-safe; transports serialize dispatch. The mobile wrapper serializes calls with a mutex, and requests block, so Kotlin must call it off the main thread with bounded execution/cancellation. Export runs asynchronously and reports events.
- A preview handle owns a GPU device and audio stream; upstream documents one preview at a time. CS must close/detach it before opening another, and must release it on route change, backgrounding and process teardown.
- The engine's API is also used by upstream CLI/MCP transports. CS should call the internal mobile API directly through its adapter, not expose Concat's general MCP/API as an externally reachable service.

Relevant source:
- [Concat API dispatcher](https://github.com/jub0t/Concat/blob/09ec953ff2f3f3659065399c3db1dceb04acd150/src/crates/concat-api/src/lib.rs)
- [Wire command contract](https://github.com/jub0t/Concat/blob/09ec953ff2f3f3659065399c3db1dceb04acd150/src/crates/concat-api/src/wire.rs)
- [Mobile API wrapper](https://github.com/jub0t/Concat/blob/09ec953ff2f3f3659065399c3db1dceb04acd150/src/crates/concat-mobile/src/api.rs)



## Decision after CS ARM64 build

The native build is now proven, but the **full Concat mobile crate is not accepted as CS's base editing runtime**. The CS artifact is about 100 MB uncompressed for the native libraries alone, and the mobile dependency graph includes whisper-rs plus ONNX/vision components that are not required for every content deliverable. The default AGPL-3.0-or-later terms and the separate Free Licence conditions (including attribution and revenue eligibility) also need explicit clearance before distribution. Do not silently accept those conditions or embed the full library into the base APK.

Keep Concat as a technical benchmark and possible trimmed-engine option. The lightweight Android-native alternative under evaluation is [MEDIA3_ENGINE_ADOPTION_REVIEW.md](MEDIA3_ENGINE_ADOPTION_REVIEW.md): Media3 is Apache-2.0 and hardware accelerated, but its CompositionPlayer preview and crossfade limitations mean it is not a complete NLE replacement. The next step is a bounded Media3 spike and an honest feature-parity comparison, not a premature engine switch.

## Required proof before adoption

- [ ] Pin an upstream commit and produce a complete dependency/licence/SBOM inventory for the exact Android ARM64 build.
- [ ] Build the Rust engine and generated UniFFI bindings reproducibly for Android ARM64 using the CS toolchain.
- [ ] Verify the binary actually loads on Android 13/API 33 ARM64 and reports `isFake == false`.
- [ ] Exercise project create/open/save, media import, trim/split/track operations, undo/redo, seek, playback, preview, render, cancel and export with real files.
- [ ] Verify Vulkan/GLES fallback behavior and memory/thermal performance on the target Snapdragon 870 class device; collect measured latency, dropped-frame and peak-RAM evidence.
- [ ] Verify MediaCodec decode, audio output, rotation/resizing and Surface detach/re-attach across background/foreground and process death.
- [ ] Test large source media, low-storage behavior, corrupt input, render interruption and restart recovery.
- [ ] Establish CS Workspace/Conversation adapter and provenance round-trip tests.
- [ ] Complete the selected licence route, third-party notices/source obligations and codec/patent review.
- [ ] Only then update the product acceptance gate with exact commit/device/test evidence.

## Current recommendation

**Proceed with a bounded technical spike, not a product integration or APK build.** Concat is worth testing as the editing engine because it already has a real Rust media/timeline/export stack and an Android native bridge path. It is not yet proven on the target phone, and the mobile crate is explicitly a spike. Keep CS's own UX and backend architecture; take only the engine/API and the minimum native bridge pieces that pass the above gates.

## CS ARM64 native spike measurement (2026-12-31)

The pinned CS workflow completed successfully on exact commit `fe2314276015ee4be89c9ae4a8afce9ceca05ac2`: [run #52868580801](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52868580801). It verified AArch64 ELF headers, 16 KB LOAD alignment, ELF dynamic dependencies/RPATH and checksums, and generated UniFFI Kotlin bindings. This is a native cross-build result only; it does not establish Android loading, real editing, target-device performance or redistribution clearance.

Measured ARM64 native payload from the successful job log:
- `libconcat_mobile.so`: **95,617,504 bytes** (about 91.2 MiB).
- `libc++_shared.so`: **9,236,352 bytes** (about 8.8 MiB).
- Combined native libraries: **104,853,856 bytes** (about 100.0 MiB), before Kotlin bindings, APK resources, runtime and other app code.
- Uploaded evidence artifact: 44,456,501 bytes compressed; artifact ID `18291120669`; SHA-256 `dcc1bd2b3a1e7ec404fddbbad9dabb353555e3daae2542aae81a10ef9333ca31`.

**Decision update:** the full upstream mobile crate is not yet acceptable as CS's lightweight base editor. Do not copy its native payload into the APK. First investigate a CS-specific minimal engine build that excludes on-device speech/transcription and cutout/model inference while retaining timeline, preview, media and export. Compare the resulting binary, startup/RAM and functionality against the full build. If the source/API cannot be safely trimmed without maintaining a fragile fork, keep Concat as a non-shipping research candidate and implement a smaller CS-owned adapter around the necessary editing crates instead. This size measurement strengthens, rather than closes, the dependency-weight gate above.

## Dependency-level trimming analysis (2026-12-31)

The pinned upstream manifests show that simply disabling a top-level feature is insufficient:
- `concat-mobile` unconditionally depends on `concat-api`, `concat-host` with `gpu`, `concat-doc`, `concat-export`, `concat-media`, `concat-render`, and `concat-speech`.
- `concat-api` also depends unconditionally on `concat-speech` for transcription endpoints.
- `concat-host` unconditionally enables `concat-vision/infer` for cutout/model execution.
- `concat-export` also depends unconditionally on `concat-vision` for mask/cutout processing.
- `concat-speech` pulls in `whisper-rs` unconditionally; ONNX-backed speech features are additional optional dependencies.

A lightweight CS build therefore needs more than omitting the speech API at the UniFFI layer. The viable options are (A) maintain a narrow upstream patch that feature-gates speech and vision across API/host/export, or (B) create a CS-owned UniFFI facade over the lower-level timeline/document/media/render/effects crates and omit host/API/speech/vision. Option B reduces fork surface but requires implementing and testing CS's preview, render, job, media and lifecycle adapter. No size reduction is claimed until a second ARM64 build and dependency/feature inventory prove it. Do not integrate the current ~100 MiB full mobile artifact.
