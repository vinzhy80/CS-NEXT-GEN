# Studio UI and editing-surface gap review

**Reviewed:** 2026-12-31  
**Target:** `CS-NEXT-GEN/main`  
**Source inspected:** `android/app/src/main/java/com/contentstudio/app/ui/screens/studio/StudioScreen.kt` (1,283 lines)  
**Status:** NOT ACCEPTED as the final editing experience.

## Current implementation evidence

The current screen is a functional Compose shell around CS-owned Studio APIs, but it is not yet a professional mobile editing surface:

1. It binds a Studio session to the active Workspace/Conversation using `bindStudioToConversation`; this ownership behavior is correct and must be preserved.
2. It has three in-screen panes: Editor, Conversation and Media. The Conversation pane reuses the standard `ChatScreen` and same Workspace/Conversation IDs; do not replace this with a separate Studio chat.
3. The editor preview stage displays either a selected media asset or a rendered preview asset. The Preview action calls `renderStudioComposition(... preview=true, previewDurationMs=8000)`, then opens the resulting asset. This is a rendered preview workflow, not a continuously updating live canvas. Keep that distinction visible.
4. The timeline is a vertical list of tracks. Each track draws a static proportional strip of clip blocks and then a list of clip names, timing and text buttons. Clip edits are performed through buttons for ±1 second trim, move left/right, split, remove and settings. Direct horizontal clip dragging was added in commit `b57687c49ca62db7424cbe28a0cf36ea013f2945`, but it is only a functional slice on the legacy surface. Playhead scrub, timeline zoom, clip waveform, synchronized playback cursor and multi-track preview remain absent.
5. Tracks are added through a row of text buttons (video/audio/image/text/graphics). Assets are inserted through text buttons in each track; the timeline itself does not show rich per-clip thumbnails/waveforms or a compact track-header toolset.
6. Track mute/lock, clip settings, text overlays, media import, preview, render and media playback have backend calls, but the current visual hierarchy is a long vertically scrolling settings/action list. It exposes implementation actions instead of a focused editor workflow.
7. The screen has refresh and status/error text, but no persistent transport controls, render queue surface, background-job recovery affordance or clear preview-vs-final-render state in the main editor hierarchy.

## Keep from the existing implementation

- Workspace/Conversation binding and the `bindStudioToConversation` contract.
- CS-owned composition, asset and render API contracts until a new adapter has verified parity.
- Asset provenance and rights state; unknown rights remain unknown.
- Reuse of the standard ChatScreen/ChatController for the same Conversation if the user opens the Conversation pane.
- Current clip/track actions as functional capabilities while the editing surface is replaced.

## Replace / redesign

Do not keep adding cosmetic cards or buttons to the current long-scroll layout. Replace the editor presentation as one coherent surface:

- A compact contextual toolbar: Back, Conversation title, save/sync state, undo/redo and export/render state.
- A substantial preview canvas with explicit selected-frame/asset state; never label a static asset as a live composite.
- Persistent transport controls and a real playhead/time ruler.
- Horizontal, touch-friendly timeline with track headers, clip thumbnails/waveforms, selected-clip handles and direct drag/trim/move interactions.
- Contextual inspector for the selected clip/track; hide irrelevant settings until selection.
- A compact add-media/action rail with media, text, audio, graphics and effects appropriate to the current deliverable.
- Clear preview render vs final render, progress, cancellation, failure, retry and completed-output states.
- Preserve one-thumb interaction and keep the drawer closed while editing; provide an explicit way back to the owning Conversation.

## Engine decision

Concat's upstream source and CS ARM64 native spike both build successfully, but the untrimmed native payload is about 100 MB and the AGPL/Free Licence conditions need clearance; it is not accepted as the lightweight base engine. Media3 1.11.2 is now the preferred bounded Android-native candidate, with known CompositionPlayer multi-video preview and crossfade limitations documented in `MEDIA3_ENGINE_ADOPTION_REVIEW.md`. The next spike must prove real media import, preview, timeline mapping, export, lifecycle and target-device performance before replacing the current editor path.

Do not copy Concat's app shell, project picker or branding. Its internal `project.*` API must map to a private folder owned by the CS Workspace/Conversation, not become a user-facing Project concept. Do not accept FakeEngineBridge as an editor.

## Acceptance gates

- [x] Exact CS Concat engine spike builds for Android ARM64 and passes ELF/16 KB checks ([run #52868580801](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52868580801)); **lightweight payload acceptance remains open** because the full native payload is ~100 MiB.
- [ ] Native bridge loads on Android and reports `isFake == false`.
- [ ] Workspace/Conversation to engine-project mapping is stable and private.
- [ ] Real preview, playback, seek, trim, split, move, transitions/effects and export work with imported media.
- [ ] Timeline supports direct touch editing and lifecycle-safe preview Surface attach/detach.
- [ ] Render jobs support progress, cancel, restart recovery and no duplicate side effects.
- [ ] Peak RAM, frame drops, thermal behavior, storage and startup are measured on the target Snapdragon 870 class device.
- [ ] The final UI is reviewed on device; source compilation alone is insufficient.

**Current conclusion:** retain the current Studio APIs and data contracts as a temporary backend bridge, but replace the current long-scroll editor UI after the Concat spike and adapter gates. Do not package the APK yet.

## Follow-up implementation — absolute timeline placement (2026-12-31)

A first real timeline interaction slice is now implemented in source:
- The editing backend accepts optional `position_ms` for `move_edit_clip`, validates the absolute timeline position and preserves all neighbouring clip positions. Existing index-based `position` behavior remains backward compatible.
- Both `editing.clip.move` and `studio.clip.move` bridge dispatches forward `position_ms`.
- Studio's timeline clip blocks now have a horizontal drag gesture. Drag end maps pixel displacement to an absolute timeline position and submits the existing authenticated Studio action; locked tracks and busy editor state are respected.
- Backend unit/bridge tests cover absolute positioning and reject boolean values masquerading as integer milliseconds.

**Validation status:** source implementation only at this checkpoint. Python CI for the exact backend/test commit and Android Kotlin/JVM CI for the drag UI commit must pass before this slice is marked verified. Device-level touch accuracy, timeline scaling, overlap rendering, and gesture usability are still NOT VERIFIED. This does not close the professional-editor gate: playhead/seek, transport, zoom, clip thumbnails/waveforms, contextual inspector, transitions/effects and actual Concat/native preview/export integration remain open.

## Latest direct timeline interaction evidence (2026-12-31)

- Python backend/bridge behavior: [run #52871718935](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52871718935) passed on exact commit `d47a795494fe79960aec34f402e3160cd003d2cb`; 699 tests passed, 1 skipped. This includes absolute clip positioning, preservation of neighbour timing and bridge dispatch coverage.
- Android Compose timeline drag UI: [run #52871761019](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52871761019) passed on exact UI commit `c715f5dc01f071b1122f563501629ab3a66b3a66`; Kotlin compilation and JVM unit tests passed. No APK was assembled.
- Timeline now has absolute-position drag dispatch, a proportional time scale with trailing runway, and original-position handling when clips overlap. This is a first functional slice, not a finished editor: touch precision and usability on the target phone are NOT VERIFIED; horizontal zoom/scroll, playhead/seek, transport, rich thumbnails/waveforms, live composition preview and final render parity remain open.

## Android-native Media3 adapter status (2026-12-31)

A bounded Media3 1.11.2 adapter now exists in source: `Media3TimelineMapper` maps a simple CS track plan to Media3 sequences, and `Media3CompositionRuntime` owns main-thread CompositionPlayer/Transformer lifecycle. It rejects overlapping clips, crossfades and text/graphics overlays; the preview path rejects multiple video/audio sequences. A trim-duration calculation was corrected to use the clip duration rather than source-out time. Android source/JVM validation for that correction is pending in [run #52872483814](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52872483814).

This does not yet connect Studio's persisted composition/assets to Media3, resolve authenticated media URIs, present a live composition surface, or dispatch durable export jobs. It is therefore a candidate lightweight Android fallback, not an accepted replacement for Concat or a completed professional timeline. The Concat full mobile crate remains unapproved for lightweight integration pending the stripped-payload measurement and a narrower engine design.

### Media3 compatibility correction — 2026-12-31

The initial Media3 1.11.2 dependency failed AAR metadata validation because it requires compileSdk 36, while CS is pinned to compileSdk 34 / AGP 8.5.1. The dependency is now pinned to Media3 1.5.1, which supports compileSdk 34; the adapter uses the 1.5.1 sequence builder and `androidx.media3.common.util.Size`, and explicitly rejects video gaps because `EditedMediaItemSequence.addGap` only supports audio sequences in this API. The corrected source is under Android validation in [run #52873050804](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52873050804). No compile PASS is claimed until that run completes.

### Media3 version correction — 2026-12-31

The previous 1.5.1 compatibility note was incorrect: Android CI proved that Media3 1.5.1 also requires compileSdk 35, beyond CS's current AGP 8.5.1 / compileSdk 34 baseline. The adapter is now pinned to **Media3 1.4.1**, whose AAR metadata requires compileSdk 34 and which contains CompositionPlayer. The adapter was adjusted to the 1.4.1 API (list-based `EditedMediaItemSequence`, no sequence gap builder); any timeline gap now routes to the CS backend renderer rather than being represented incorrectly. Validation is running on exact commit `43f4268584066fada7f1f8665727a0f48639494f` in [run #52873630520](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52873630520). No PASS claimed yet.
