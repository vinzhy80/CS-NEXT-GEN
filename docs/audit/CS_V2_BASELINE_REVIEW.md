# CS v2 source baseline review for CS-NEXT-GEN

**Destination repository:** `vinzhy80/CS-NEXT-GEN`, branch `main`  
**Source repository:** `vinzhy80/CS`  
**Reviewed source snapshot:** tag `debug-apk-20261218`, commit `4da59187b9b73ba9abe92865107f99c6fda8e35e`  
**Purpose:** establish the source-level CS v2 baseline and explicitly separate reusable CS systems from superseded UI decisions.

## Evidence qualification

The source tag is named “Content Studio debug APK (ARM64) - 2026-12-18”, but the GitHub release has **zero attached assets**. All five Actions runs associated with the exact tag commit failed: APK build, engine tests, Android emulator acceptance, Android ARM64 emulator acceptance and Android ARM64 host acceptance. Therefore this review can verify the **source snapshot**, not the existence, installability or device acceptance of a downloadable APK binary. Do not report the tag itself as a successful APK build.

- Tag: https://github.com/vinzhy80/CS/releases/tag/debug-apk-20261218
- Exact commit: https://github.com/vinzhy80/CS/commit/4da59187b9b73ba9abe92865107f99c6fda8e35e
- Exact-commit Actions query: https://github.com/vinzhy80/CS/actions

## Source comparison with current CS-NEXT-GEN

The current CS-NEXT-GEN source already carries selected CS v2 files, but the user-facing Home and Chat surfaces have been changed and must not be treated as accepted merely because they compile.

| Component | CS v2 source blob | CS-NEXT-GEN main blob | Decision |
|---|---|---|---|
| `StudioPalette.kt` | `0498ef5c02d79f5a75ecd6d45ee51f0220577ed9` | same blob SHA | KEEP as shared palette baseline; validate current screens against approved contrast/accent rules. |
| `StudioDesignSystem.kt` | `553dc5e13c721bce99e10ac07357a9136cc2eca6` | same blob SHA | KEEP token foundation; it is not a complete screen design. |
| `ChatScreen.kt` | `27a75354d76b5c550c9a645ab4cc1f92d37b9414` (125,471 chars) | `89223d2eb89bbe99668759cf3e88e5d07c203866` (112,793 chars) | KEEP core chat behavior, audit the full diff and preserve Conversation binding, streaming, attachments, model controls, actions, cancellation and restart-safe history. Do not overwrite with the source copy. |
| `StudioMediaComponents.kt` | `b9fb7ca5c81d8ab6c958e260c87effb5463998f5` (12,731 chars) | `4d2416c380c848f8452be13c0eec52f70e0e408a` (15,302 chars) | KEEP/REVIEW the evolved implementation; test actual media type handling, loading, playback, errors and lifecycle. |
| `HomeScreen.kt` | `ui/screens/home/HomeScreen.kt` | `ui/screens/HomeScreen.kt` | REPLACE THE CURRENT HOME PRESENTATION as a fresh design task. Reuse only proven prompt/composer and brand-mark interaction patterns after adapting them to Workspace/Conversation context. |

## Reuse decisions

### KEEP / ADAPT from CS v2
- The existing Android-native Kotlin/Jetpack Compose foundation and its lifecycle patterns.
- The shared palette and design tokens above; do not reintroduce the old orange or unrelated branding.
- The mature ChatScreen interaction set: streaming conversation, readable history, attachments, model selection, message actions, rich text/media presentation and error/cancellation states. Keep CS-NEXT-GEN's Workspace/Conversation identity and agent/backend contracts.
- Media preview/player components after a focused source diff and lifecycle test.
- The compact prompt composer pattern and abstract Studio mark as inspiration for a new Beranda, not as a mandate to restore the old screen.

### DO NOT PORT AS-IS
- The source AppShell's bottom-navigation hierarchy. The approved CS-NEXT-GEN direction uses one collapsible left navigation drawer with Beranda, Workspace, contextual Studio, Galeri and Pengaturan.
- The old CS v2 Workspace/Project/Board route hierarchy. The target uses Workspace-owned Conversation; no duplicate Project/Board product concept.
- A user-facing Research mode/sheet or Research destination. Research and Content Learning remain backend capabilities surfaced through the relevant Conversation.
- Any setup flow that drops users into a log-only or empty first screen. Setup must finish before entering the main product and must lead to a useful, substantive Beranda.
- A generic centered logo + empty prompt screen as the whole Home experience. Beranda must show active Workspace/Conversation context, useful continuation state, readable assistant interaction and meaningful content/asset previews without becoming a dashboard of decorative cards.
- Any old screen copied wholesale just because it exists in CS v2.



## Verified behavioral diffs in retained CS components

The current target does not simply contain the CS v2 Chat and media files unchanged:

- `ChatScreen.kt` changed from 2,818 source lines / blob `27a75354d76b5c550c9a645ab4cc1f92d37b9414` to 2,522 lines / blob `89223d2eb89bbe99668759cf3e88e5d07c203866`. The target adds Workspace/Conversation binding, labels, scoped session filtering, settings/back callbacks and attachment error state. It removes the legacy Project selector, Project memories and Board callback. This is directionally correct for the Workspace/Conversation product model; do not restore the removed legacy concepts. However, the target now sets the mention/context item list to empty in the CS-next path; verify whether this unintentionally removed useful `@script`/scene/DNA context actions before accepting Chat parity.
- `StudioMediaComponents.kt` changed from 329 lines / blob `b9fb7ca5c81d8ab6c958e260c87effb5463998f5` to 377 lines / blob `4d2416c380c848f8452be13c0eec52f70e0e408a`. The target adds thumbnail URL preference, video playback controls/error feedback and more explicit audio preparation/playback/error states. Preserve these improvements and cover their lifecycle behavior with tests.
- `StudioPalette.kt` and `StudioDesignSystem.kt` remain identical blobs to the reviewed CS v2 source. Keep this stable foundation while redesigning the layout and screen hierarchy.

These are source-level diffs, not proof that all interactions work on device. A parity review must test Chat streaming/history, Conversation isolation, attachments, model selection, tool actions, cancellation, mention/context insertion, media preview and player lifecycle.

## Required new UI direction

Build a new, coherent mobile-first creative workspace rather than incrementally decorating the current HomeScreen or restoring the old CS v2 shell.

1. Beranda is the useful starting point: current Workspace/Conversation identity, recent/continuable work, meaningful visual/artifact preview and an immediately usable integrated AI composer.
2. Chat is the user's readable collaboration surface, embedded in the active Workspace context. It is not a competing top-level navigation destination.
3. Studio is a contextual full-screen editing surface with its own clear Back control; it binds to the same Conversation and must not expose a separate session picker or second Chat.
4. Navigation is a single collapsible drawer. Back first dismisses transient UI, then moves through the in-app route stack, and exits only from the true root.
5. Use CS v2's stable palette and proven interaction components selectively; replace the current layout hierarchy where it conflicts with the approved product constitution.
6. Research, reference analysis, Content Learning, creator analysis and orchestration are backend capabilities, not frontend destinations or manually filled wizard pages.
7. Do not mark the UI accepted from source inspection alone. Require a device review of the exact integrated screens and navigation on the target Android class.

## Current disposition

- The CS v2 **source snapshot** is a useful implementation baseline, not proof of a successful downloadable APK.
- The current CS-NEXT-GEN palette/design token files are byte-for-byte the same Git blobs as the reviewed CS source. Preserve them unless a specific contrast/accessibility test justifies a change.
- Current CS-NEXT-GEN HomeScreen is not accepted as final visual design. Do not continue making cosmetic patches to it; implement the approved fresh Beranda/Studio shell as a coherent replacement.
- Keep the current Workspace/Conversation domain and runtime work. UI replacement must bind to those existing contracts rather than recreating a second data model.
