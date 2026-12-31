# CS-NEXT-GEN — Clean Rebuild Map

**Single execution map** · Repository: `vinzhy80/CS-NEXT-GEN` · Branch: `main` · Final APK: NOT READY.

## Direction
Build a new product implementation, not an incremental redesign. The previous CS-NEXT-GEN UI and navigation are retired from the active app entry point. Keep Git history recoverable; old implementation is not a dependency or design reference. Reuse proven upstream components behind CS-owned adapters.

The target Android shell is native Kotlin + Jetpack Compose, informed by the original CS APK v2 foundation. Product ownership stays with CS.

## Product contracts
- Workspace owns Core DNA and Creative DNA. Core DNA changes require explicit approval; Creative DNA remains flexible.
- Conversation is the primary AI surface. Research and Content Learning are backend services, never standalone destinations.
- Studio is the visual production surface. Concat is the required timeline/compositor/import/export engine.
- No forced script, narration, subtitles, presenter, music, or scene structure.
- One CS-owned agent orchestrator owns providers, MCP/tools, permissions, budgets, jobs, cancellation, retry, persistence, recovery and audit. Cybara is removed; no silent paid fallback.
- Mobile-first, restrained native UI; no orange branding, dashboard clutter, or old UI reuse.

## Execution map

| # | Work package | Status | Evidence / next exit condition |
|---:|---|---|---|
| 1 | Retire old UI entry point and establish fresh Compose shell | IN PROGRESS | New `FreshStudioApp` is the active entry point; Workspace / Conversation / Studio navigation added. Needs CI compile and UX refinement. |
| 2 | Base product foundation from CS APK v2 | NOT DONE | Verify and selectively port stable Android shell, settings, import/export and lifecycle behavior from CS APK v2. |
| 3 | Concat native engine integration | IN PROGRESS | Upstream pinned at `09ec953ff2f3f3659065399c3db1dceb04acd150`; ARM64 build workflow wired. Must produce app-loadable `concat-mobile` bindings and device smoke test. |
| 4 | CS-owned Rust agent orchestrator | NOT DONE | One execution state machine; provider adapters, rmcp, policy gate, spend guard, durable jobs/events, cancel/retry/recovery/audit. Remove Cybara and split legacy execution paths. |
| 5 | Backend Research + multimodal Content Learning | NOT DONE | Video/frame/audio analysis, reference comparison, source provenance/rights, caching and Conversation context. |
| 6 | Connect Conversation ↔ orchestrator ↔ backend ↔ Concat | NOT DONE | Real AI response and editable Concat document; explicit errors when dependencies unavailable. |
| 7 | Production QC and Android device acceptance | NOT DONE | Import/edit/preview/render/export, restart recovery, codec/file verification, ARM64 device acceptance. |
| 8 | Final APK | BLOCKED | Only after packages 1–7 pass. No premature release build. |

## Non-negotiable implementation rules
- Replace active implementation; do not patch the retired UI.
- Keep one canonical map and update it in place with commit/CI/device evidence.
- No fake AI, fake editor, silent provider fallback, or hidden paid usage.
- Pin upstream revisions; review license and Android ARM64 compatibility before shipping.
- Preserve source notices and comply with the applicable Concat license.
- Intermediate compile/native CI is allowed; final APK is not allowed before end-to-end acceptance.
