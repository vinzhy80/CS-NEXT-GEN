# CS-NEXT-GEN — Clean Rebuild Map

**Single source of execution status.** Repository: `vinzhy80/CS-NEXT-GEN` · branch: `main` · Product target: Android ARM64 · Final APK: NOT READY.

## Direction

Rebuild the product around a clean architecture and integrate proven upstream source code instead of extending the current CS-NEXT-GEN implementation. Do not preserve legacy implementation merely to avoid deleting it. Preserve Git history and a recoverable snapshot; replace the working tree in coherent slices so the repository never becomes an empty, unbuildable shell.

The original CS APK v2 is the foundation/reference for the native Android shell and useful proven behavior. The current CS-NEXT-GEN UI and Cybara path are not design or runtime foundations.

## Product ownership

CS owns: Workspace, Conversation, Core DNA + Creative DNA, user approvals, provider/budget policy, AI/Agent orchestration policy, Research and Content Learning services, provenance/rights, workflow state, and the Android product experience.

Research and Content Learning are backend capabilities invoked from Conversation. Conversation is the main user/AI surface. Studio is the visual production surface. No forced script, narration, subtitles, presenter, music, or scene structure.

## Source adoption decisions

| Subsystem | Source / approach | Decision | Integration boundary |
|---|---|---|---|
| Android shell and UX | CS repo APK v2 + fresh Compose architecture | ADOPT FOUNDATION; REPLACE CURRENT CS-NEXT-GEN UI | Keep useful native shell/runtime behavior; rebuild screens and navigation around Workspace → Conversation → Studio. |
| Editing engine | [jub0t/Concat](https://github.com/jub0t/Concat) | REQUIRED CORE; LICENSE GATE RECORDED | Upstream declares AGPL-3.0 and also publishes a separate Concat Free Licence v1.0: closed-source use/build is free below US$100,000 annual revenue (including investment money), requires “Powered By Concat” attribution, and allows private modifications. Validate the exact licence text/eligibility for this product before shipping; otherwise obtain the commercial licence or choose a permissively licensed engine. Integrate `concat-mobile`, Rust crates, UniFFI bridge and Editor API through CS adapters. Do not substitute `concat-lite` or build a second editor. |
| Editor interaction reference | [bearcraft-studios/capcraft-android](https://github.com/bearcraft-studios/capcraft-android) | REFERENCE / SELECTIVE PORT ONLY | Inspect UI and Kotlin/Rust integration patterns. AGPL-3.0 requires license review before copying code; do not copy blindly. |
| Agent runtime | CS-owned Rust orchestrator + official Rust MCP SDK (`rmcp`) | TARGET ARCHITECTURE; IMPLEMENT CLEANLY | One execution state machine owns provider routing, budgets, permission gate, MCP/tool calls, job persistence, cancellation, retry, recovery, event stream and audit. No Cybara dependency and no parallel legacy agent loop. |
| Agent runtime research | [Loop-Harness](https://github.com/soketlabs/loop) | STUDY / PORT ONLY AFTER ANDROID VALIDATION | Rust and Apache-2.0 are promising, but published benchmark evidence is for constrained Linux harness tasks, not Android/Termux device acceptance. Do not label it Android-ready. |
| Android/Termux runtime reference | [CyComAgent-MCP](https://github.com/Cytech-Team/CyComAgent-MCP) | EVALUATE COMPONENTS, NOT A PRODUCT DEPENDENCY | MIT and documents Android/Termux ARM64 development support, durable jobs, policy and MCP; Go runtime and Termux deployment are not automatically a fit for a native APK. |
| Media acquisition / research | Reuse proven upstream libraries and existing provider APIs behind CS service contracts | REBUILD ADAPTERS, NOT DUPLICATE PROVIDERS | Verify license, Android support, provenance, rights metadata, caching, cancellation and offline/error behavior. |
| Render/export | Concat engine | REQUIRED | Same timeline/document model must drive preview and export. No fake engine success or hidden Media3 editor fallback. |

## Execution order — one continuous rebuild

| # | Work package | Status | Completion evidence |
|---:|---|---|---|
| 1 | Freeze legacy direction; identify and retain only reusable CS APK v2 foundation, product contracts, data and provider credentials/config migration | IN PROGRESS | Git history preserved; target architecture excludes Cybara. Full keep/replace/delete inventory still outstanding. |
| 2 | Bring in pinned Concat upstream source and build its Android ARM64 Rust engine + UniFFI bindings | IN PROGRESS — SOURCE PINNED | `third_party/Concat` submodule points to `09ec953ff2f3f3659065399c3db1dceb04acd150`; ARM64 workflow now checks out the submodule and builds from it. Native bridge integration and device load are still NOT DONE. |
| 3 | Build the clean Android product shell and new Workspace / Conversation / Studio UX | NOT STARTED | Fresh-install navigation, readable chat, persistent Conversation, preview/editor surface; no old CS-NEXT-GEN screen reuse. |
| 4 | Implement one CS-owned Rust AI/Agent Orchestrator using provider adapters and rmcp | NOT STARTED | One route for chat and agent work; durable jobs/events; permissions; spend guard; cancel/retry/recovery; no silent paid fallback. |
| 5 | Rebuild backend Research + multimodal Content Learning as callable services | NOT STARTED | Video/frame/audio analysis, references, provenance/rights, caching, source verification and Conversation context. |
| 6 | Connect orchestrator ↔ Workspace/Conversation ↔ Research/Learning ↔ Concat editor API | NOT STARTED | User request produces an editable real Concat timeline; every tool/action is scoped, auditable and cancellable. |
| 7 | End-to-end production, QC and device acceptance | NOT STARTED | Real media import, edit, preview, render/export, file/codec checks, restart/recovery and Android ARM64 device verification. |
| 8 | Final APK | BLOCKED UNTIL 1–7 PASS | Clean build, install/upgrade checks, no fake engine, no critical errors and acceptance evidence. |

## Hard rules

- Replace the implementation, not merely its labels. Cybara is not to be retained as fallback or hidden dependency.
- Do not keep two competing agent paths. All user-facing model/tool work must enter the CS-owned orchestrator.
- Concat is the editor engine. Media3 may only serve a narrowly scoped platform playback function if required; it must not become a parallel timeline/export engine.
- Use upstream code where it materially reduces implementation time, but pin revisions, inspect licenses and notices, preserve attribution, and validate Android ARM64 before adoption.
- Do not copy AGPL/GPL code into the app without an explicit licensing decision. CapCraft is AGPL-3.0 and is reference-first.
- Never claim platform support from a README alone. Require a successful build and real-device smoke test.
- No silent paid provider fallback. No unapproved spend. No model/provider credentials in source or job records.
- Keep only this map. Update each row in place with commit, CI and device evidence. No parallel progress maps.
- No final APK build before package 7 passes. Intermediate native compile/CI is allowed to unblock integration, but is not a product release.

## Verified starting facts

- Current repo code contains a Python `engine/agent_orchestrator.py`, `engine/agent_service.py`, and `engine/llm_hub.py`. `llm_hub.py` still has both direct provider execution and a conditional durable-agent handoff; this is the split path to remove from the target architecture.
- Current repo contains `native/concat-lite` and JNA dependency work. A pinned upstream Concat source submodule is now present at `third_party/Concat`; the ARM64 engine workflow consumes that submodule. The app still does not load or use Concat's native engine.
- Concat upstream is pinned in the CS repository and its ARM64 engine workflow now builds from that exact submodule revision. Upstream documents Kotlin/Compose `concat-mobile`, UniFFI, FFmpeg mobile cross-build and JSON-RPC export jobs/events. Upstream declares AGPL-3.0 and also publishes a separate Concat Free Licence v1.0 with a revenue threshold and Powered By attribution conditions. Native bridge integration, exact licence eligibility and target-device acceptance remain outstanding.
- CapCraft Android repository declares AGPL-3.0. It is not a license-neutral code donor.
- Loop-Harness technical report describes a Rust/Apache-2.0 runtime and Linux sandboxing; the published benchmark does not establish Android runtime support.
- CyComAgent-MCP declares MIT and Android/Termux ARM64 development support, but it is Go + Termux-oriented and is not selected as CS's runtime.

## Current checkpoint

Clean-rebuild direction is committed. Concat source is pinned as a Git submodule and the ARM64 engine workflow now builds from that pinned submodule; this is source adoption and build-path wiring, not yet an app integration. The repository has not been wiped: Git history remains recoverable, and active legacy code is not yet replaced. Next: generate/load Concat UniFFI bindings in the CS app, port the native bridge behind a CS-owned adapter, fail closed when the real engine is unavailable, then replace the old UI/runtime in coherent slices.
