# CS-NEXT-GEN — Clean Rebuild Map

**Repository:** vinzhy80/CS-NEXT-GEN · **Branch:** main · **Final APK:** NOT READY

## Direction

Rebuild the product around a fresh Android-first experience and a newly selected engine stack. **The original CS APK v2 is not the foundation.** The old CS-NEXT-GEN UI is retired as a design target. Existing code is audited for reusable data contracts and domain behavior only; no old engine is grandfathered in.

All engine replacements are tracked in [ENGINE_REPLACEMENT_DECISION.md](architecture/ENGINE_REPLACEMENT_DECISION.md). Do not delete a working path until its replacement passes contract parity, target ARM64 runtime checks, and data migration/recovery checks.

## Product contracts

- Workspace owns Core DNA and Creative DNA. Core DNA changes require explicit approval; Creative DNA remains flexible.
- Conversation is the primary AI collaboration surface inside its Workspace. Research and Content Learning are backend capabilities.
- Studio is the contextual visual production surface bound to the same Workspace Conversation and its assets.
- The AI chooses only the stages required by the requested deliverable. No forced script, narration, subtitles, presenter, music or fixed scene count.
- The old CS UI and all current engine implementations are migration inputs only, not approved dependencies.
- Free-first provider routing; paid use requires explicit selection and disclosure. No silent paid fallback.
- Mobile-first Android experience; no desktop, root, ADB or separate Termux installation requirement.

## Replacement work packages

| # | Work package | Status | Exit evidence |
|---:|---|---|---|
| 1 | Lock replacement architecture and licences | IN PROGRESS | Source review committed; pin exact releases and transitive licences before integration. |
| 2 | Replace agent runtime with ADK Kotlin 2.x | NOT STARTED | Android ARM64 Conversation → graph workflow → tool approval → Room persistence/restart recovery; real provider request and cancellation. |
| 3 | Replace MCP transport | NOT STARTED | Official Kotlin MCP SDK / ADK MCP toolset; real remote tool discovery and approved invocation; security and size limits. |
| 4 | Replace provider execution layer | NOT STARTED | CS-owned model adapters, capability verification, current free-tier evidence, explicit paid policy, streaming and failure classification. |
| 5 | Replace media acquisition monolith | NOT STARTED | CS source registry with yt-dlp video/audio adapter, gallery-dl image adapter, Streamlink live adapter and safe direct-URL importer; provenance/rights checks. |
| 6 | Replace editing/rendering engine | NOT STARTED | FilmCraft native engine POC vs Media3/FFmpeg primitives; real Android ARM64 import/edit/preview/export; target-device RAM, thermal and APK-size evidence. |
| 7 | Replace research and multimodal analysis utilities | NOT STARTED | Trafilatura web extraction, PySceneDetect shot segmentation, media metadata/frame/audio evidence and multimodal provider evaluation. |
| 8 | Connect all paths to Workspace/Conversation | NOT STARTED | One durable workflow with observable progress, cancellation, retry, approval and restart recovery. |
| 9 | Retire old engines and verify final product | BLOCKED | Remove old paths only after parity; run exact-commit Python/Kotlin/native/device acceptance and then reconsider APK packaging. |

## Migration safety

- Preserve Workspace, Conversation, DNA, asset, reference, evidence, render and provenance data.
- Keep current paths only as temporary migration compatibility; they are not approved target engines.
- No fake model, fake editor, placeholder export, silent provider fallback or automatic paid request.
- Keep the existing Debian/PRoot runtime decision separate from agent/media/editor engine selection. Do not call Termux-derived rootfs Debian.
- Do not claim integration from source presence or compilation. Record exact commit, test command, target ABI/device and observed output.
- APK packaging remains blocked until docs/audit/PRODUCT_ACCEPTANCE_GATE.md is accepted with exact-commit evidence.
