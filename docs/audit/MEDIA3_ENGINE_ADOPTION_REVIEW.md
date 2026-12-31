> **SUPERSEDED AS FINAL-EDITOR DECISION (2026-12-31):** Media3 1.4.1 is not accepted as the final NLE/editor engine. Its Transformer APIs may still be evaluated as Android-native codec/export primitives, but do not treat this spike as the target editor. See [ENGINE_REPLACEMENT_DECISION.md](../architecture/ENGINE_REPLACEMENT_DECISION.md).

# Media3 Editing Engine Adoption Review

**Reviewed:** 2026-12-31  
**Candidate:** AndroidX Media3 1.4.1 (Transformer + CompositionPlayer compatibility path)  
**Decision:** BOUNDED ANDROID SPIKE APPROVED; NOT YET THE FINAL EDITOR ENGINE.

## Why this candidate

Media3 is an Android-native media pipeline maintained in AndroidX. Transformer is compatible with API 23+, uses Android MediaCodec for hardware video decode/encode and OpenGL for graphical modifications. The app's minSdk is 26, so the platform floor is compatible.

The current app uses compileSdk 34 and Android Gradle Plugin 8.5.1. The initial 1.11.2 dependency attempt failed AAR metadata validation because its artifacts require compileSdk 36. We will not upgrade the app build toolchain solely to adopt the experimental CompositionPlayer. The spike is being narrowed to Media3 1.4.1 Transformer/Composition export plus its @UnstableApi CompositionPlayer, while preserving backend-rendered fallback for unsupported compositions. The 1.4.1 release is documented in the official AndroidX release notes. The Media3 repository's LICENSE is Apache 2.0. This avoids Concat's AGPL/Free Licence attribution/revenue conditions and its roughly 100 MB uncompressed native payload from the full mobile crate.

Official sources:
- Transformer overview: https://developer.android.com/media/media3/transformer
- Composition API: https://developer.android.com/media/media3/transformer/composition
- Transformations/effects: https://developer.android.com/media/media3/transformer/transformations
- CompositionPlayer preview: https://developer.android.com/media/media3/transformer/compositionplayer
- Media3 1.4.1 release notes: https://developer.android.com/jetpack/androidx/releases/media3
- Apache 2.0 license: https://github.com/androidx/media/blob/release/LICENSE

## Capabilities relevant to CS

- A Composition is built from multiple EditedMediaItemSequence objects. Each sequence acts like a track/layer; sequences can overlap.
- Supports sequential video/image/audio items, picture-in-picture/overlays, background audio, composition-wide effects, per-clip effects, image durations, trimming, rotation, scaling, custom OpenGL video effects and audio processors.
- The same Composition model can be passed to CompositionPlayer for preview and Transformer for export. In Media3 1.4.1, CompositionPlayer is @UnstableApi; the reviewed implementation uses one video sequence as the visual primary and secondary sequences as audio-only.
- Transformer exports asynchronously and exposes progress, cancellation and completion/error callbacks.
- Media3 can transmux when input codecs/container already match the requested output, avoiding unnecessary re-encoding.
- No bundled local AI model is required.

## Hard limitations — do not hide these

1. CompositionPlayer is @UnstableApi and supports only one visual video sequence in the selected 1.4.1 path; secondary sequences are audio-only. The CS adapter therefore rejects multiple video tracks for live preview and routes them to backend-rendered preview.
2. Transformer Composition export does not support audio/video crossfades yet.
3. Transformer output is limited to at most one video track and one audio track; other track types are ignored.
4. Every media item in a Composition needs an explicit duration. Track gaps and start offsets must be represented deliberately in the generated sequences.
5. In the selected API, sequence gaps are supported only for audio sequences. The current CS adapter rejects gaps in both audio and video tracks and routes them to backend render to keep timeline timing deterministic. If audio-gap support is enabled later, an initial gap may require Composition.Builder.experimentalSetForceAudioTrack(true).
5. Transformer and CompositionPlayer are annotated UnstableApi and are single-application-thread objects. Export is asynchronous, but callbacks and API calls must respect the configured Looper.
6. Transformer resume is limited to a single sequence with continuous audio/video tracks, MP4 output and no speed-changing effects. CS still needs its own durable job record and safe retry semantics for more complex compositions.

These limitations mean Media3 is not a drop-in replacement for a complete multi-track NLE. It is a lightweight media pipeline, not a finished editor UI.

## CS mapping boundary

The existing CS composition model remains authoritative:
- CS Workspace and Conversation IDs own the composition and all media asset IDs.
- CS continues to own rights/provenance, source paths, edit history, clip/track IDs and job recovery.
- The adapter maps CS tracks/clips (including start_ms, duration_ms, asset_id and properties) into Media3 Composition/EditedMediaItemSequence objects.
- Never expose Media3/engine project objects as a user-facing Project. Do not introduce a second project/session picker.
- The timeline UI remains CS-owned Compose UI; Media3 provides preview/export primitives only.

The first adapter slice should support:
- One video sequence with sequential trimmed clips.
- One optional audio sequence with gain/fade and loop behavior.
- Static image clips with explicit durations.
- Common scale/rotation/crop/presentation effects.
- Export to MP4 with progress, cancel, failure and verified output.
- CompositionPlayer preview for the supported one-video-plus-one-audio case.

For compositions with multiple simultaneous video layers, unsupported transitions or text/graphics overlays not covered by the tested API, route to the existing CS backend render path and label the preview as a rendered preview. Do not show an inaccurate live preview.

## Required spike and acceptance

- [x] Add pinned Media3 dependencies and a typed CS timeline mapper. The initial 1.11.2 attempt failed because its AARs require compileSdk 36 while CS is on compileSdk 34/AGP 8.5.1. The current source is pinned to 1.4.1 and is undergoing exact-code Android validation.
- [x] Re-pin the app to Media3 1.4.1 and retain the CompositionPlayer/Transformer wrapper; exact Android compile/JVM validation is pending.
- [x] The mapper rejects unsupported crossfades, text/graphics overlays, invalid timing and overlapping clips rather than silently producing an inaccurate preview.
- [ ] Connect the typed mapper to the existing CS JSON composition schema and asset download URLs.
- [ ] Build a real CompositionPlayer preview for one video sequence plus optional audio.
- [ ] Export a sample MP4 using Transformer and verify audio/video sync, orientation, duration and metadata.
- [ ] Test image sequence, clipping, rotation, scale, audio gain/fade, background audio and failure/cancellation.
- [ ] Verify multi-sequence preview limitations and ensure unsupported compositions route to backend render rather than a false live preview.
- [ ] Measure added AAR/native/DEX size and cold-start/RAM.
- [ ] Run emulator API 33/API 35 media smoke tests and test on the target Snapdragon 870 device.
- [ ] Validate thermal behavior, decoder/encoder fallback, 1080p/4K inputs, variable frame rate and storage cleanup.

## Comparison with Concat

Concat's pinned upstream source and CS ARM64 native spike both build successfully, but its full native payload is about 100 MB uncompressed and its mobile dependency graph includes whisper-rs, ONNX Runtime and a full GPU render host. It also carries AGPL/Free Licence conditions (attribution, revenue threshold and other terms). The full Concat engine is therefore **not accepted as the base runtime** without a trimmed build and explicit licence clearance.

Media3 is smaller and Apache-licensed, but has weaker real-time multi-video preview and no built-in crossfades. The spike must measure the actual trade-off; do not declare Media3 a complete editor replacement merely because the dependency compiles.

**Current conclusion:** evaluate Media3 as the preferred lightweight Android-native pipeline for the common editing path. Initial 1.11.2 dependencies failed AAR metadata validation [#52872483814](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872483814) because compileSdk 36 is required. The source is now pinned to 1.4.1 with CompositionPlayer and Transformer. Its AAR metadata resolved with compileSdk 34; run [#52873630520](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52873630520) failed later because an unrelated Compose compiler dependency was set to nonexistent 1.4.14. Restored the previously passing 1.5.14 in commit `7251a2461cfa54994b8c9b8da7d3cdd19cd05ebd`; exact-code rerun is queued. Keep the CS backend render fallback for complex multi-layer compositions until a complete preview engine is proven. The adapter is not yet wired into Studio or device-tested. Do not build the final APK yet.
